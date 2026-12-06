"""10テーブルのORMマッピングと関連の動作検証。"""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.db import Base
from app.models import (
    AppSetting,
    AudioAnalysis,
    EditPlan,
    EditSegment,
    Job,
    JobStatus,
    Project,
    RenderOutput,
    RenderStatus,
    Scene,
    SceneAnalysis,
    Video,
    VideoStatus,
)


def _make_project_with_video(session) -> Video:
    project = Project(name="家族旅行")
    video = Video(
        project=project,
        original_filename="IMG_0001.mov",
        storage_key="source/original.mov",
    )
    session.add_all([project, video])
    session.commit()
    return video


def test_all_tables_created(engine) -> None:
    expected = {
        "projects",
        "videos",
        "scenes",
        "scene_analyses",
        "audio_analyses",
        "edit_plans",
        "edit_segments",
        "render_outputs",
        "jobs",
        "app_settings",
    }
    assert expected.issubset(set(Base.metadata.tables))



def test_full_object_graph(session) -> None:
    video = _make_project_with_video(session)

    scene = Scene(
        video_id=video.id, index=0, start_seconds=0.0, end_seconds=9.5
    )
    session.add(scene)
    session.flush()

    scene.analysis = SceneAnalysis(
        description="子どもが公園の遊具で遊んでいる",
        subjects=["child"],
        actions=["playing"],
        emotions=["happy"],
        visual_quality=8,
        event_value=9,
        confidence=0.92,
        model_name="gemma3:4b",
    )
    session.add(
        AudioAnalysis(video_id=video.id, segments=[{"start": 0, "end": 2, "text": "あー"}])
    )

    plan = EditPlan(video_id=video.id, target_duration=30.0, editing_style="highlight")
    plan.segments = [
        EditSegment(
            order_index=0,
            scene_id=scene.id,
            source_start=0.0,
            source_end=9.5,
            output_duration=9.5,
            reason="見どころ",
        )
    ]
    session.add(plan)
    session.flush()  # plan.id を確定させる
    session.add(
        RenderOutput(edit_plan_id=plan.id, status=RenderStatus.QUEUED)
    )
    session.add(
        Job(
            task_name="worker.analyze_video",
            status=JobStatus.QUEUED,
            resource_type="video",
            resource_id=str(video.id),
        )
    )
    session.add(AppSetting(key="default_profile", value={"id": "30s"}))
    session.commit()

    loaded = session.get(Video, video.id)
    assert loaded.status == VideoStatus.PENDING
    assert loaded.project.name == "家族旅行"
    plan_loaded = session.scalar(select(EditPlan))
    assert plan_loaded.segments[0].reason == "見どころ"
    assert plan_loaded.render_outputs[0].status == RenderStatus.QUEUED


def test_scene_analysis_unique(session) -> None:
    video = _make_project_with_video(session)
    scene = Scene(video_id=video.id, index=0, start_seconds=0.0, end_seconds=1.0)
    session.add(scene)
    session.flush()
    session.add(SceneAnalysis(scene_id=scene.id, description="a"))
    session.add(SceneAnalysis(scene_id=scene.id, description="b"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_video_uuid_generated(session) -> None:
    video = _make_project_with_video(session)
    assert isinstance(video.id, uuid.UUID)
