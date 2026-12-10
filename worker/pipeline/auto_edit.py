"""自動編集パイプライン：LLMで編集プランを生成し、FFmpegで動画をレンダリングする。"""

import logging
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.storage import Storage
from app.models import (
    AudioAnalysis,
    EditPlan,
    EditSegment,
    RenderOutput,
    RenderStatus,
    Scene,
    Video,
)
from shared.transcripts import transcript_for_range
from worker.pipeline import media
from worker.pipeline.edit_plan import EditPlanPipeline, PlannerInput, SceneCue
from worker.progress import ProgressReporter

logger = logging.getLogger(__name__)


class AutoEditPipeline:
    """EditPlan行を受け取り、プラン生成〜出力動画の保存までを行う。"""

    def __init__(
        self,
        session: Session,
        storage: Storage,
        planner,
        model_name: str,
    ) -> None:
        self._session = session
        self._storage = storage
        self._planner = planner
        self._model_name = model_name

    def run(
        self,
        edit_plan_id,
        progress: ProgressReporter,
        excluded_scene_ids: list[str] | None = None,
    ) -> RenderOutput:
        plan = self._session.get(EditPlan, edit_plan_id)
        if plan is None:
            raise ValueError(f"編集プランが見つかりません: {edit_plan_id}")
        video = self._session.get(Video, plan.video_id)
        if video is None:
            raise ValueError(f"動画が見つかりません: {plan.video_id}")

        progress.step(5, "編集プラン生成")
        plan_data, raw = EditPlanPipeline(self._planner, self._model_name).generate(
            self._build_request(plan, video, set(excluded_scene_ids or []))
        )
        self._save_segments(plan, plan_data, raw)
        progress.step(
            40, "編集プラン生成", f"{len(plan_data.segments)}区間を決定"
        )

        return self._render(video, plan, plan_data, progress)

    # --- プラン生成 -------------------------------------------------

    def _build_request(
        self, plan: EditPlan, video: Video, excluded_ids: set[str]
    ) -> PlannerInput:
        scenes = self._session.scalars(
            select(Scene)
            .where(Scene.video_id == video.id)
            .order_by(Scene.index)
        ).all()
        audio = self._session.scalars(
            select(AudioAnalysis).where(AudioAnalysis.video_id == video.id)
        ).first()
        audio_segments = list(audio.segments) if audio else []
        cues = [
            SceneCue(
                scene_id=str(scene.id),
                index=scene.index,
                start_seconds=scene.start_seconds,
                end_seconds=scene.end_seconds,
                description=scene.analysis.description if scene.analysis else "",
                event_value=scene.analysis.event_value if scene.analysis else None,
                transcript=transcript_for_range(
                    audio_segments, scene.start_seconds, scene.end_seconds
                ),
            )
            for scene in scenes
            if str(scene.id) not in excluded_ids
        ]
        if not cues:
            raise ValueError("解析済みシーンがありません")
        return PlannerInput(
            scenes=cues,
            target_duration=plan.target_duration,
            editing_style=plan.editing_style,
        )

    def _save_segments(self, plan: EditPlan, plan_data, raw: str) -> None:
        # 再生成に備えて既存の区間は置き換える
        self._session.execute(
            delete(EditSegment).where(EditSegment.edit_plan_id == plan.id)
        )
        for i, segment in enumerate(plan_data.segments):
            self._session.add(
                EditSegment(
                    edit_plan_id=plan.id,
                    order_index=i,
                    scene_id=uuid.UUID(segment.scene_id),
                    source_start=segment.source_start,
                    source_end=segment.source_end,
                    output_duration=segment.output_duration,
                    reason=segment.reason,
                )
            )
        plan.raw_output = {"raw": raw, "plan": plan_data.model_dump(mode="json")}
        plan.model_name = self._model_name
        self._session.commit()

    # --- レンダリング -----------------------------------------------

    def _render(self, video, plan, plan_data, progress) -> RenderOutput:
        output = RenderOutput(edit_plan_id=plan.id, status=RenderStatus.QUEUED)
        self._session.add(output)
        self._session.commit()
        output.status = RenderStatus.RENDERING
        self._session.commit()

        key = f"{video.project_id}/renders/{output.id}.mp4"
        try:
            progress.step(50, "動画生成", "元動画を取得中")
            with tempfile.TemporaryDirectory() as tmpdir:
                source = Path(tmpdir) / "source"
                source.write_bytes(self._storage.get_object(video.storage_key))

                segments = [
                    media.RenderSegment(
                        start_seconds=s.source_start, end_seconds=s.source_end
                    )
                    for s in plan_data.segments
                ]
                out_path = Path(tmpdir) / "output.mp4"
                progress.step(60, "動画生成", f"{len(segments)}区間を結合中")
                media.render_concat(source, segments, out_path)
                metadata = media.read_metadata(out_path)
                data = out_path.read_bytes()

            progress.step(90, "動画生成", "アップロード中")
            self._storage.put_object(key, data, "video/mp4")
        except Exception as exc:
            output.status = RenderStatus.FAILED
            output.error_message = str(exc)[:1000]
            self._session.commit()
            raise

        output.status = RenderStatus.COMPLETED
        output.storage_key = key
        output.duration_seconds = metadata.duration_seconds
        output.size_bytes = len(data)
        output.error_message = None
        self._session.commit()
        progress.step(95, "動画生成", "完了")
        return output
