"""解析パイプライン本体（docs/pipeline.md の Step 2〜7）。"""

import logging
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.storage import Storage
from app.models import Scene, SceneAnalysis, Video, VideoStatus
from worker.analyzers.ollama import OllamaVLM
from worker.config import WorkerConfig
from worker.pipeline import media, scenes
from worker.progress import ProgressReporter

logger = logging.getLogger(__name__)


class AnalyzePipeline:
    def __init__(
        self,
        session: Session,
        storage: Storage,
        vlm: OllamaVLM,
        config: WorkerConfig,
    ) -> None:
        self._session = session
        self._storage = storage
        self._vlm = vlm
        self._config = config

    def run(self, video_id, progress: ProgressReporter) -> None:
        video = self._session.get(Video, video_id)
        if video is None:
            raise ValueError(f"動画が見つかりません: {video_id}")

        with tempfile.TemporaryDirectory() as tmpdir:
            local_path = Path(tmpdir) / "source"
            local_path.write_bytes(self._storage.get_object(video.storage_key))

            progress.step(5, "メタデータ取得")
            metadata = media.read_metadata(local_path)
            video.duration_seconds = metadata.duration_seconds
            video.width = metadata.width
            video.height = metadata.height
            video.fps = metadata.fps
            self._session.commit()

            progress.step(15, "サムネイル生成")
            self._write_main_thumbnail(video, local_path)

            progress.step(25, "シーン検出")
            ranges = scenes.detect_scene_ranges(
                local_path, self._config.pipeline.scene_detect_threshold
            )
            ranges = scenes.split_long_scenes(
                ranges, self._config.pipeline.max_scene_seconds
            )
            if not ranges and metadata.duration_seconds > 0:
                # カットを検出できない場合は全編を1シーンとして扱う
                ranges = [(0.0, metadata.duration_seconds)]
            logger.info("シーン数: %s", len(ranges))

            total = len(ranges) or 1
            for i, (start, end) in enumerate(ranges):
                progress.step(
                    25 + int(65 * i / total),
                    "シーン解析",
                    f"{i + 1}/{total}",
                )
                self._analyze_scene(video, i, start, end, local_path)

            progress.step(95, "音声解析", "MVPでは無効")

            video.status = VideoStatus.ANALYZED
            video.error_message = None
            self._session.commit()

    def _write_main_thumbnail(self, video: Video, local_path: Path) -> None:
        jpeg = media.extract_jpeg_bytes(local_path, 0.0)
        key = f"{video.project_id}/thumbnails/{video.id}_main.jpg"
        self._storage.put_object(key, jpeg, "image/jpeg")

    def _analyze_scene(
        self,
        video: Video,
        index: int,
        start: float,
        end: float,
        local_path: Path,
    ) -> None:
        scene = Scene(
            video_id=video.id,
            index=index,
            start_seconds=start,
            end_seconds=end,
        )
        self._session.add(scene)
        self._session.flush()

        times = scenes.representative_times(
            start, end, self._config.vision.frames_per_scene
        )
        frames = [media.extract_jpeg_bytes(local_path, t) for t in times]

        mid = (start + end) / 2
        thumb_key = f"{video.project_id}/scenes/{scene.id}_thumb.jpg"
        self._storage.put_object(
            thumb_key, media.extract_jpeg_bytes(local_path, mid), "image/jpeg"
        )
        scene.thumbnail_key = thumb_key

        desc = self._vlm.describe_scene(frames)
        self._session.add(
            SceneAnalysis(
                scene_id=scene.id,
                description=desc.description,
                subjects=desc.subjects,
                actions=desc.actions,
                emotions=desc.emotions,
                visual_quality=desc.visual_quality,
                event_value=desc.event_value,
                confidence=desc.confidence,
                model_name=self._config.vision.model,
            )
        )
        self._session.commit()
