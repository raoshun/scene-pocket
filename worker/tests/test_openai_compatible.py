"""OpenAI互換 VLM クライアントとVLMファクトリのテスト。"""

import pytest
import requests

from worker.analyzers.factory import build_vlm
from worker.analyzers.ollama import OllamaVLM
from worker.analyzers.openai_compatible import OpenAICompatibleVLM
from worker.config import VisionConfig


def _fake_post(captured: dict, content: str, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeResponse:
        def raise_for_status(self) -> None:
            pass

        def json(self) -> dict:
            return {"choices": [{"message": {"content": content}}]}

    def fake_post(url: str, json: dict, timeout: float, **kwargs):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(requests, "post", fake_post)


def test_completionsへ画像をDataURLで送る(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}
    _fake_post(captured, '{"description":"ok","confidence":0.8}', monkeypatch)

    vlm = OpenAICompatibleVLM(
        "http://example.test/v1/", VisionConfig(model="test-model", timeout_seconds=30)
    )
    result = vlm.describe_scene([b"jpeg-bytes"])

    assert result.description == "ok"
    assert captured["url"] == "http://example.test/v1/chat/completions"
    body = captured["json"]
    assert body["model"] == "test-model"
    content = body["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert captured["timeout"] == 30


def test_openaiプロバイダならOpenAI互換クライアント(tmp_path=None) -> None:
    vision = VisionConfig(model="m", provider="openai", base_url="http://x/v1")
    assert isinstance(build_vlm(vision, "http://ollama:11434"), OpenAICompatibleVLM)


def test_openaiでbase_url未指定はValueError() -> None:
    vision = VisionConfig(model="m", provider="openai")
    with pytest.raises(ValueError):
        build_vlm(vision, "http://ollama:11434")


def test_ollamaプロバイダならOllamaクライアント() -> None:
    vision = VisionConfig(model="m")
    assert isinstance(build_vlm(vision, "http://ollama:11434"), OllamaVLM)


def test_未対応プロバイダはValueError() -> None:
    vision = VisionConfig(model="m", provider="unknown")
    with pytest.raises(ValueError):
        build_vlm(vision, "http://ollama:11434")
