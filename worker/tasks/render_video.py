"""自動編集タスク（API側の worker.render_video ディスパッチに対応）。

EditPlan行を読み、LLMで編集プランを生成してからFFmpegでレンダリングする。
"""

import logging
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_engine
from app.core.storage import MinioStorage
from app.models import EditPlan, RenderOutput, RenderStatus
from shared.constants import TASK_RENDER_VIDEO
from worker.analyzers.planner import build_planner
from worker.celery_app import celery_app
from worker.config import load_worker_config
from worker.pipeline.auto_edit import AutoEditPipeline
from worker.progress import ProgressReporter

logger = logging.getLogger(__name__)


@celery_app.task(name=TASK_RENDER_VIDEO, bind=True)
def render_video(self, payload: dict) -> str:
    edit_plan_id = uuid.UUID(payload["edit_plan_id"])
    excluded_scene_ids = [str(x) for x in payload.get("excluded_scene_ids", [])]
    job_id = _parse_job_id(self.request.id)
    progress = ProgressReporter(job_id)
    progress.begin()

    engine = get_engine()
    try:
        config = load_worker_config()
        planner = build_planner(config.planner, get_settings().ollama_url)
        with Session(bind=engine, expire_on_commit=False) as session:
            pipeline = AutoEditPipeline(
                session=session,
                storage=MinioStorage(),
                planner=planner,
                model_name=config.planner.model,
            )
            output = pipeline.run(
                edit_plan_id, progress, excluded_scene_ids=excluded_scene_ids
            )
        progress.succeed()
        return str(output.id)
    except Exception as exc:  # 失敗はJobへ記録して再raiseする
        logger.exception("自動編集タスク失敗: edit_plan=%s", edit_plan_id)
        _mark_render_failed(engine, edit_plan_id, job_id, str(exc))
        progress.fail(str(exc))
        raise


def _parse_job_id(task_id: str | None) -> uuid.UUID | None:
    if not task_id:
        return None
    try:
        return uuid.UUID(task_id)
    except ValueError:
        return None


def _mark_render_failed(
    engine, edit_plan_id: uuid.UUID, job_id: uuid.UUID | None, error: str
) -> None:
    """未完了の RenderOutput を失敗扱いにする。"""
    with Session(bind=engine, expire_on_commit=False) as session:
        plan = session.get(EditPlan, edit_plan_id)
        if plan is None:
            return
        for output in plan.render_outputs:
            if output.status in (RenderStatus.QUEUED, RenderStatus.RENDERING):
                output.status = RenderStatus.FAILED
                output.error_message = error[:1000]
        session.commit()
