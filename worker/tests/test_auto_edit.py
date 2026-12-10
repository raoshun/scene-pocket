"""AutoEditPipeline の単体テスト（LLM・FFmpeg・MinIOはフェイク）。"""

import json

import pytest
from sqlalchemy import select

from app.models import (
    AudioAnalysis,
    EditPlan,
    EditSegment,
    RenderOutput,
    RenderStatus,
    Scene,
    SceneAnalysis,
)
from worker.pipeline import media
from worker.pipeline.auto_edit import AutoEditPipeline


class FakePlanner:
    def __init__(self, raw: str) -> None:
        self.raw = raw
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.raw


@pytest.fixture()
def scenes(session, video):
    rows = []
    for i, (start, end) in enumerate([(0.0, 10.0), (10.0, 20.0)]):
        scene = Scene(
            video_id=video.id, index=i, start_seconds=start, end_seconds=end
        )
        session.add(scene)
        session.flush()
        session.add(
            SceneAnalysis(
                scene_id=scene.id, description=f"シーン{i}", event_value=5
            )
        )
        rows.append(scene)
    session.commit()
    return rows


@pytest.fixture()
def plan(session, video):
    p = EditPlan(video_id=video.id, target_duration=10.0)
    session.add(p)
    session.commit()
    return p


def _plan_raw(scenes) -> str:
    return json.dumps(
        {
            "segments": [
                {
                    "scene_id": str(scenes[0].id),
                    "start_seconds": 2.0,
                    "end_seconds": 6.0,
                    "reason": "冒頭",
                },
                {
                    "scene_id": str(scenes[1].id),
                    "start_seconds": 12.0,
                    "end_seconds": 17.0,
                    "reason": "クライマックス",
                },
            ]
        }
    )


@pytest.fixture()
def fake_media(monkeypatch):
    def fake_render_concat(source, segments, out_path):
        out_path.write_bytes(b"rendered-video")
        return out_path

    monkeypatch.setattr(media, "render_concat", fake_render_concat)
    monkeypatch.setattr(
        media,
        "read_metadata",
        lambda p: media.MediaMetadata(
            duration_seconds=9.0, width=1280, height=720, fps=30.0
        ),
    )


def test_プラン生成からレンダリング完了まで(session, storage, progress, video, scenes, plan, fake_media):
    planner = FakePlanner(_plan_raw(scenes))
    pipeline = AutoEditPipeline(
        session=session, storage=storage, planner=planner, model_name="fake-model"
    )

    output = pipeline.run(plan.id, progress)

    # EditSegmentがプラン順で保存される
    segments = session.scalars(
        select(EditSegment)
        .where(EditSegment.edit_plan_id == plan.id)
        .order_by(EditSegment.order_index)
    ).all()
    assert [(s.source_start, s.source_end) for s in segments] == [
        (2.0, 6.0),
        (12.0, 17.0),
    ]
    assert segments[0].scene_id == scenes[0].id
    # プランの生出力とモデル名が残る
    assert plan.model_name == "fake-model"
    assert "クライマックス" in json.dumps(plan.raw_output, ensure_ascii=False)
    # 出力動画が保存され、RenderOutputが完了する
    assert output.status == RenderStatus.COMPLETED
    assert output.storage_key in storage.objects
    assert storage.objects[output.storage_key] == b"rendered-video"
    assert output.duration_seconds == 9.0
    assert output.size_bytes == len(b"rendered-video")
    steps = [e[2] for e in progress.events if e[0] == "step"]
    assert "編集プラン生成" in steps and "動画生成" in steps


def test_プロンプトにシーン説明と再生成時間が含まれる(session, storage, progress, video, scenes, plan, fake_media):
    planner = FakePlanner(_plan_raw(scenes))
    AutoEditPipeline(
        session=session, storage=storage, planner=planner, model_name="fake-model"
    ).run(plan.id, progress)
    prompt = planner.prompts[0]
    assert "シーン0" in prompt
    assert "10秒" in prompt


def test_レンダリング失敗時はRenderOutputを失敗にする(
    session, storage, progress, video, scenes, plan, monkeypatch
):
    def boom(source, segments, out_path):
        raise RuntimeError("ffmpegが失敗した")

    monkeypatch.setattr(media, "render_concat", boom)
    planner = FakePlanner(_plan_raw(scenes))
    pipeline = AutoEditPipeline(
        session=session, storage=storage, planner=planner, model_name="fake-model"
    )

    with pytest.raises(RuntimeError):
        pipeline.run(plan.id, progress)

    output = session.scalars(
        select(RenderOutput).where(RenderOutput.edit_plan_id == plan.id)
    ).one()
    assert output.status == RenderStatus.FAILED
    assert "ffmpeg" in output.error_message


def test_シーンがなければエラー(session, storage, progress, video, plan, fake_media):
    pipeline = AutoEditPipeline(
        session=session,
        storage=storage,
        planner=FakePlanner("{}"),
        model_name="fake-model",
    )
    with pytest.raises(ValueError):
        pipeline.run(plan.id, progress)


def test_除外したシーンはプラン生成に使わない(
    session, storage, progress, video, scenes, plan, fake_media
):
    raw = json.dumps(
        {
            "segments": [
                {
                    "scene_id": str(scenes[0].id),
                    "start_seconds": 1.0,
                    "end_seconds": 5.0,
                    "reason": "冒頭",
                }
            ]
        }
    )
    planner = FakePlanner(raw)
    pipeline = AutoEditPipeline(
        session=session, storage=storage, planner=planner, model_name="fake-model"
    )

    output = pipeline.run(
        plan.id, progress, excluded_scene_ids=[str(scenes[1].id)]
    )

    assert output.status == RenderStatus.COMPLETED
    assert "シーン0" in planner.prompts[0]
    assert "シーン1" not in planner.prompts[0]


def test_音声文字起こしがLLMプロンプトへ載る(
    session, storage, progress, video, scenes, plan, fake_media
):
    session.add(
        AudioAnalysis(
            video_id=video.id,
            language="ja",
            segments=[
                {"start": 1.0, "end": 4.0, "text": "きょうはたのしかったね"},
                {"start": 11.0, "end": 14.0, "text": "おむかえきたよ"},
            ],
        )
    )
    session.commit()

    planner = FakePlanner(_plan_raw(scenes))
    pipeline = AutoEditPipeline(
        session=session, storage=storage, planner=planner, model_name="fake-model"
    )
    pipeline.run(plan.id, progress)

    prompt = planner.prompts[0]
    assert "きょうはたのしかったね" in prompt
    assert "おむかえきたよ" in prompt
    assert "文字起こし" in prompt


def test_文字起こしなしのプロンプトにはsキーを含めない(
    session, storage, progress, video, scenes, plan, fake_media
):
    planner = FakePlanner(_plan_raw(scenes))
    pipeline = AutoEditPipeline(
        session=session, storage=storage, planner=planner, model_name="fake-model"
    )
    pipeline.run(plan.id, progress)

    assert '"s":' not in planner.prompts[0]
