"""編集プラン生成パイプラインのテスト。"""

import pytest

from worker.analyzers.planner import SegmentCue
from worker.pipeline.edit_plan import (
    EditPlanPipeline,
    PlannerInput,
    SceneCue,
    build_prompt,
    clamp_segments,
)


def _scenes() -> list[SceneCue]:
    return [
        SceneCue(scene_id="s1", index=0, start_seconds=0.0, end_seconds=8.0, description="park", event_value=9),
        SceneCue(scene_id="s2", index=1, start_seconds=8.0, end_seconds=20.0, description="dinner", event_value=5),
        SceneCue(scene_id="s3", index=2, start_seconds=20.0, end_seconds=26.0, description="bath", event_value=3),
    ]


def _input(style: str = "auto") -> PlannerInput:
    return PlannerInput(scenes=_scenes(), target_duration=15.0, editing_style=style)


def test_プロンプトにシーンと目標尺が含まれる() -> None:
    prompt = build_prompt(_input())
    assert "15秒" in prompt
    assert '"id": "s1"' in prompt
    assert "park" in prompt
    assert "scene_id" in prompt


def test_スタイルごとの方針が切り替わる() -> None:
    assert "ハイライト" in build_prompt(_input("highlight"))
    assert "つながり" in build_prompt(_input("flow"))
    # 未知のスタイルは既定方針にフォールバック
    assert "自然なショートムービー" in build_prompt(_input("unknown"))


def test_クランプは合法なプランをそのまま通す() -> None:
    cues = [
        SegmentCue("s1", 1.0, 5.0, "走る子供"),
        SegmentCue("s2", 9.0, 19.0, "夕食"),
    ]
    plan = clamp_segments(cues, {s.scene_id: s for s in _scenes()}, 15.0)
    assert plan.target_duration == 15.0
    assert len(plan.segments) == 2
    assert plan.segments[0].source_start == pytest.approx(1.0)
    assert plan.segments[0].output_duration == pytest.approx(4.0)
    assert plan.segments[1].reason == "夕食"


def test_シーン範囲外へはみ出した値はクランプ() -> None:
    cues = [SegmentCue("s1", -3.0, 100.0, "wide")]
    plan = clamp_segments(cues, {s.scene_id: s for s in _scenes()}, 15.0)
    assert plan.segments[0].source_start == pytest.approx(0.0)
    assert plan.segments[0].source_end == pytest.approx(8.0)


def test_未知のシーンIDは破棄() -> None:
    cues = [
        SegmentCue("nope", 0.0, 5.0, ""),
        SegmentCue("s1", 0.0, 4.0, ""),
    ]
    plan = clamp_segments(cues, {s.scene_id: s for s in _scenes()}, 15.0)
    assert [s.scene_id for s in plan.segments] == ["s1"]


def test_目標尺を超える分は後のセグメントを切り捨て() -> None:
    cues = [
        SegmentCue("s1", 0.0, 8.0, ""),
        SegmentCue("s2", 8.0, 20.0, ""),
        SegmentCue("s3", 20.0, 26.0, ""),
    ]
    plan = clamp_segments(cues, {s.scene_id: s for s in _scenes()}, 10.0)
    total = sum(s.output_duration for s in plan.segments)
    assert total == pytest.approx(10.0)
    assert plan.segments[-1].scene_id == "s2"
    assert plan.segments[-1].source_end == pytest.approx(10.0)


def test_短すぎるセグメントは除外() -> None:
    cues = [
        SegmentCue("s1", 0.0, 0.3, ""),
        SegmentCue("s2", 8.0, 12.0, ""),
    ]
    plan = clamp_segments(cues, {s.scene_id: s for s in _scenes()}, 15.0)
    assert [s.scene_id for s in plan.segments] == ["s2"]


def test_有効なセグメントがゼロならValueError() -> None:
    cues = [SegmentCue("nope", 0.0, 5.0, "")]
    with pytest.raises(ValueError):
        clamp_segments(cues, {s.scene_id: s for s in _scenes()}, 15.0)


class FakePlanner:
    def __init__(self, raw: str) -> None:
        self._raw = raw
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self._raw


def test_パイプラインは生出力も返す() -> None:
    raw = '{"segments":[{"scene_id":"s1","start_seconds":2,"end_seconds":6,"reason":"ok"}]}'
    planner = FakePlanner(raw)
    pipeline = EditPlanPipeline(planner, model_name="test-model")
    plan, returned_raw = pipeline.generate(_input())
    assert returned_raw == raw
    assert plan.segments[0].scene_id == "s1"
    assert "15秒" in planner.prompts[0]


def test_文字起こしは含まれるシーンだけプロンプトに出る() -> None:
    from dataclasses import replace

    base = _scenes()
    scenes = [replace(base[0], transcript="ただいま"), base[1], base[2]]
    prompt = build_prompt(PlannerInput(scenes=scenes, target_duration=10.0))
    assert '"s": "ただいま"' in prompt
    assert prompt.count('"s":') == 1
    assert "大切なやりとり" in prompt


def test_文字起こしなしではsキーも注記も出ない() -> None:
    prompt = build_prompt(_input())
    assert '"s":' not in prompt
    assert "大切なやりとり" not in prompt
