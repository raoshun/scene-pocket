"""Ollama VLM クライアントのテスト。"""

import base64

import pytest

from worker.analyzers.ollama import OllamaVLM, parse_scene_output
from worker.config import VisionConfig


def test_正規JSONをパース() -> None:
    result = parse_scene_output(
        '{"description":"リビングで遊ぶ猫","subjects":["猫"],"actions":["走る"],'
        '"emotions":["穏やか"],"visual_quality":8,"event_value":7,"confidence":0.9}'
    )
    assert result.description == "リビングで遊ぶ猫"
    assert result.visual_quality == 8
    assert result.confidence == pytest.approx(0.9)


def test_コードフェンス付きJSON() -> None:
    text = '```json\n{"description":"テスト","confidence":0.5}\n```'
    assert parse_scene_output(text).description == "テスト"


def test_非JSONはValueError() -> None:
    with pytest.raises(ValueError):
        parse_scene_output("JSONではない応答")


def test_範囲外値はクランプ() -> None:
    result = parse_scene_output('{"description":"x","visual_quality":99,"confidence":2}')
    assert result.visual_quality == 10
    assert result.confidence == 1.0


def test_画像をbase64で送る(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {"message": {"content": '{"description":"ok"}'}}

    def fake_post(url: str, json: dict, timeout: float):
        captured["url"] = url
        captured["json"] = json
        return FakeResponse()

    monkeypatch.setattr("worker.analyzers.ollama.requests.post", fake_post)
    vlm = OllamaVLM("http://ollama.test:11434", VisionConfig(model="m", frames_per_scene=2))
    result = vlm.describe_scene([b"frame-bytes"])
    assert result.description == "ok"
    assert captured["url"] == "http://ollama.test:11434/api/chat"
    payload = captured["json"]
    assert payload["model"] == "m"
    assert payload["format"] == "json"
    images = payload["messages"][0]["images"]
    assert base64.b64decode(images[0]) == b"frame-bytes"
