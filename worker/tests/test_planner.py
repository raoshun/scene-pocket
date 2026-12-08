"""編集プラン生成 LLM クライアントのテスト。"""

import pytest

from worker.analyzers.planner import (
    OpenAICompatiblePlanner,
    OllamaPlanner,
    build_planner,
    parse_plan_output,
)
from worker.config import PlannerConfig


def test_正規JSONをパース() -> None:
    cues = parse_plan_output(
        '{"segments":[{"scene_id":"a","start_seconds":1.5,"end_seconds":4.0,'
        '"reason":"猫がジャンプ"},{"scene_id":"b","start_seconds":0,"end_seconds":3}]}'
    )
    assert len(cues) == 2
    assert cues[0].scene_id == "a"
    assert cues[0].start_seconds == pytest.approx(1.5)
    assert cues[0].reason == "猫がジャンプ"
    assert cues[1].reason == ""


def test_コードフェンス付きJSON() -> None:
    text = '```json\n{"segments":[{"scene_id":"x","start_seconds":0,"end_seconds":2}]}\n```'
    assert parse_plan_output(text)[0].scene_id == "x"


def test_前後の説明文があってもパース() -> None:
    text = '以下がプランです。\n{"segments":[{"scene_id":"x","start_seconds":0,"end_seconds":2}]}\n以上。'
    assert parse_plan_output(text)[0].scene_id == "x"


def test_不正なセグメントは除外() -> None:
    cues = parse_plan_output(
        '{"segments":['
        '{"scene_id":"","start_seconds":0,"end_seconds":2},'
        '{"scene_id":"a","start_seconds":-1,"end_seconds":2},'
        '{"scene_id":"b","start_seconds":5,"end_seconds":3},'
        '{"scene_id":"c","start_seconds":0,"end_seconds":9}'
        "]}"
    )
    assert [cue.scene_id for cue in cues] == ["c"]


def test_segmentsなしはValueError() -> None:
    with pytest.raises(ValueError):
        parse_plan_output('{"result":"ok"}')


def test_全セグメント不正ならValueError() -> None:
    with pytest.raises(ValueError):
        parse_plan_output('{"segments":[{"scene_id":"a"}]}')


def test_非JSONはValueError() -> None:
    with pytest.raises(ValueError):
        parse_plan_output("JSONではない応答")


def _fake_post(monkeypatch: pytest.MonkeyPatch, payload: object) -> dict:
    captured: dict = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return payload if isinstance(payload, dict) else {}

    def fake_post(url: str, json: dict, timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("worker.analyzers.planner.requests.post", fake_post)
    return captured


def test_ollamaプランナーのリクエスト(monkeypatch: pytest.MonkeyPatch) -> None:
    config = PlannerConfig(model="m", timeout_seconds=30, temperature=0.3, max_tokens=100)
    captured = _fake_post(monkeypatch, {"message": {"content": "ok"}})
    planner = OllamaPlanner("http://ollama.test:11434/", config)
    assert planner.generate("指令") == "ok"
    assert captured["url"] == "http://ollama.test:11434/api/chat"
    body = captured["json"]
    assert body["model"] == "m"
    assert body["format"] == "json"
    assert body["messages"][0]["content"] == "指令"
    assert body["options"]["temperature"] == 0.3
    assert body["options"]["num_predict"] == 100
    assert captured["timeout"] == 30


def test_openaiプランナーのリクエスト(monkeypatch: pytest.MonkeyPatch) -> None:
    config = PlannerConfig(
        provider="openai", base_url="http://llm.test/v1", model="m2", max_tokens=200
    )
    captured = _fake_post(monkeypatch, {"choices": [{"message": {"content": "hello"}}]})
    planner = OpenAICompatiblePlanner("http://llm.test/v1/", config)
    assert planner.generate("指令") == "hello"
    assert captured["url"] == "http://llm.test/v1/chat/completions"
    body = captured["json"]
    assert body["model"] == "m2"
    assert body["messages"][0] == {"role": "user", "content": "指令"}
    assert body["max_tokens"] == 200


def test_openaiプランナーはreasoningにフォールバック(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_post(
        monkeypatch, {"choices": [{"message": {"content": "", "reasoning": "考えた結果"}}]}
    )
    config = PlannerConfig(provider="openai", base_url="http://llm.test/v1")
    planner = OpenAICompatiblePlanner("http://llm.test/v1", config)
    assert planner.generate("指令") == "考えた結果"


def testビルダーは既定でollama() -> None:
    planner = build_planner(PlannerConfig(), "http://ollama.test:11434")
    assert isinstance(planner, OllamaPlanner)


def testビルダーはopenaiプロバイダ対応() -> None:
    config = PlannerConfig(provider="openai", base_url="http://llm.test/v1")
    assert isinstance(build_planner(config, ""), OpenAICompatiblePlanner)


def testビルダーはopenaiでbase_url必須() -> None:
    with pytest.raises(ValueError):
        build_planner(PlannerConfig(provider="openai"), "")


def testビルダーは未知プロバイダでエラー() -> None:
    with pytest.raises(ValueError):
        build_planner(PlannerConfig(provider="unknown"), "")
