"""動画解析タスク（API側の worker.analyze_video ディスパッチに対応）。"""

import logging
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.storage import MinioStorage
from app.models import Video, VideoStatus
from shared.constants import TASK_ANALYZE_VIDEO
from worker.analyzers.factory import build_vlm
from worker.analyzers.transcription import build_transcriber
from worker.celery_app import celery_app
from worker.config import load_worker_config
from worker.pipeline.analyze import AnalyzePipeline
from worker.progress import ProgressReporter

logger = logging.getLogger(__name__)


@celery_app.task(name=TASK_ANALYZE_VIDEO, bind=True)
def analyze_video(self, payload: dict) -> str:
    video_id = uuid.UUID(payload["video_id"])
    job_id = _parse_job_id(self.request.id)
    progress = ProgressReporter(job_id)
    progress.begin()

    engine = get_engine()
    try:
        config = load_worker_config()
        with Session(bind=engine, expire_on_commit=False) as session:
            pipeline = AnalyzePipeline(
                session=session,
                storage=MinioStorage(),
                vlm=build_vlm(config.vision, get_settings().ollama_url),
                config=config,
                transcriber=build_transcriber(config.transcription),
            )
            pipeline.run(video_id, progress)
        progress.succeed()
        return str(video_id)
    except Exception as exc:  # 失敗はJobへ記録して再raiseする
        logger.exception("解析タスク失敗: video=%s", video_id)
        _mark_video_failed(engine, video_id, str(exc))
        progress.fail(str(exc))
        raise


def _parse_job_id(task_id: str | None) -> uuid.UUID | None:
    if not task_id:
        return None
    try:
        return uuid.UUID(task_id)
    except ValueError:
        return None


def _mark_video_failed(engine, video_id: uuid.UUID, error: str) -> None:
    with Session(bind=engine, expire_on_commit=False) as session:
        video = session.get(Video, video_id)
        if video is not None:
            video.status = VideoStatus.FAILED
            video.error_message = error[:2000]
            session.commit()
