"""Ollama VLMクライアント。"""

import base64
import json
from dataclasses import dataclass

import requests

from worker.config import VisionConfig

SCENE_PROMPT = """この動画シーンから抽出した代表フレームを画像で渡します。動画全体ではなく、このシーンの内容を推測して次項目のJSONで出力してください。

- description: シーン内容の日本語の一文説明
- subjects: 映っている主な被写体の英語タグ配列
- actions: 被写体の行動の英語タグ配列
- emotions: 感じられる感情の英語タグ配列
- visual_quality: 画質の評価 1-10の整数
- event_value: このシーンの見どころ価値 1-10の整数
- confidence: 判定への確信度 0.0-1.0の実数

JSONのみを出力してください。"""


@dataclass
class SceneDescription:
    description: str
    subjects: list[str]
    actions: list[str]
    emotions: list[str]
    visual_quality: int
    event_value: int
    confidence: float


def _clamp_int(value: object, default: int = 5) -> int:
    try:
        return max(1, min(10, int(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def parse_scene_output(raw: str) -> SceneDescription:
    """VLM出力テキストを宽松にパースする。"""
    text = raw.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # 前後の説明文やコードフェンスが付く場合がある
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"VLM出力をJSONとして解釈できません: {raw[:200]}")
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("VLM出力がオブジェクトではありません")  # noqa: TRY004  # パース失敗は呼び出し側でValueErrorとして扱う
    return SceneDescription(
        description=str(data.get("description", "")),
        subjects=[str(s) for s in data.get("subjects", []) or []],
        actions=[str(a) for a in data.get("actions", []) or []],
        emotions=[str(e) for e in data.get("emotions", []) or []],
        visual_quality=_clamp_int(data.get("visual_quality")),
        event_value=_clamp_int(data.get("event_value")),
        confidence=max(0.0, min(1.0, float(data.get("confidence", 0.0)))),
    )


class OllamaVLM:
    def __init__(self, base_url: str, config: VisionConfig) -> None:
        self._base_url = base_url.rstrip("/")
        self._config = config

    def describe_scene(self, frames: list[bytes]) -> SceneDescription:
        """代表フレーム画像からシーン説明を生成する。"""
        response = requests.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._config.model,
                "messages": [
                    {
                        "role": "user",
                        "content": SCENE_PROMPT,
                        "images": [
                            base64.b64encode(frame).decode("ascii")
                            for frame in frames
                        ],
                    }
                ],
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.1},
            },
            timeout=self._config.timeout_seconds,
        )
        response.raise_for_status()
        content = response.json().get("message", {}).get("content", "")
        return parse_scene_output(content)
