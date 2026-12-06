"""OpenAI互換チャット補完APIのVLMクライアント。

llama.cpp / vLLM など、``/chat/completions`` を提供するサーバーへ
JPEGフレームの data URL を添えてリクエストする。
"""

import base64
from typing import Any

import requests

from worker.analyzers.ollama import SCENE_PROMPT, SceneDescription, parse_scene_output
from worker.config import VisionConfig


class OpenAICompatibleVLM:
    def __init__(self, base_url: str, config: VisionConfig) -> None:
        # "/v1" のようなベースURL（/chat/completions の手前まで）を指定する
        self._base_url = base_url.rstrip("/")
        self._config = config

    def describe_scene(self, frames: list[bytes]) -> SceneDescription:
        """代表フレーム画像からシーン説明を生成する。"""
        content: list[dict[str, Any]] = [{"type": "text", "text": SCENE_PROMPT}]
        for frame in frames:
            data_url = "data:image/jpeg;base64," + base64.b64encode(frame).decode(
                "ascii"
            )
            content.append({"type": "image_url", "image_url": {"url": data_url}})

        response = requests.post(
            f"{self._base_url}/chat/completions",
            json={
                "model": self._config.model,
                "messages": [{"role": "user", "content": content}],
                "temperature": 0.1,
                "stream": False,
            },
            timeout=self._config.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        message = payload["choices"][0]["message"]
        return parse_scene_output(message.get("content") or "")
