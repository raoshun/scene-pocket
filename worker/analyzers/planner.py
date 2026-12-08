"""編集プラン生成 LLM クライアント（テキストのみ・画像なし）。

Ollama と OpenAI互換 /chat/completions の両プロバイダに対応する。
出力は JSON 1オブジェクト ({segments: [...]}) で返ることを想定し、
前後の説明文やコードフェンスが付いても宽松にパースする。
"""

import json
from dataclasses import dataclass
from typing import Any

import requests

from worker.config import PlannerConfig


@dataclass
class SegmentCue:
    """LLMが返した1切り出し（クランプ前の生値）。"""

    scene_id: str
    start_seconds: float
    end_seconds: float
    reason: str


def parse_plan_output(raw: str) -> list[SegmentCue]:
    """LLM出力テキストを宽松にパースしてセグメント指示列を返す。"""
    data = _extract_json_object(raw)
    raw_segments = data.get("segments")
    if not isinstance(raw_segments, list):
        raise ValueError("編集プラン出力に segments 配列がありません")

    cues: list[SegmentCue] = []
    for item in raw_segments:
        if not isinstance(item, dict):
            continue
        try:
            scene_id = str(item.get("scene_id", "")).strip()
            start = float(item.get("start_seconds", -1))
            end = float(item.get("end_seconds", -1))
        except (TypeError, ValueError):
            continue
        if not scene_id or start < 0 or end <= start:
            continue
        cues.append(
            SegmentCue(
                scene_id=scene_id,
                start_seconds=start,
                end_seconds=end,
                reason=str(item.get("reason", "")),
            )
        )
    if not cues:
        raise ValueError(f"編集プランから見読みのセグメントを取得できません: {raw[:200]}")
    return cues


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # 前後の説明文やコードフェンスが付く場合がある
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError(f"LLM出力をJSONとして解釈できません: {raw[:200]}")
        data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("LLM出力がオブジェクトではありません")
    return data


class OllamaPlanner:
    def __init__(self, base_url: str, config: PlannerConfig) -> None:
        self._base_url = base_url.rstrip("/")
        self._config = config

    def generate(self, prompt: str) -> str:
        """プロンプトを送り、応答テキストを返す。"""
        response = requests.post(
            f"{self._base_url}/api/chat",
            json={
                "model": self._config.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "format": "json",
                "options": {
                    "temperature": self._config.temperature,
                    "num_predict": self._config.max_tokens,
                },
            },
            timeout=self._config.timeout_seconds,
        )
        response.raise_for_status()
        return str(response.json().get("message", {}).get("content", ""))


class OpenAICompatiblePlanner:
    def __init__(self, base_url: str, config: PlannerConfig) -> None:
        # "/v1" のようなベースURL（/chat/completions の手前まで）を指定する
        self._base_url = base_url.rstrip("/")
        self._config = config

    def generate(self, prompt: str) -> str:
        """プロンプトを送り、応答テキストを返す。"""
        response = requests.post(
            f"{self._base_url}/chat/completions",
            json={
                "model": self._config.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": self._config.temperature,
                "max_tokens": self._config.max_tokens,
                "stream": False,
            },
            timeout=self._config.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        message = payload["choices"][0]["message"]
        # reasoning系のモデルは content が空で reasoning に入る場合がある
        content = message.get("content") or message.get("reasoning") or ""
        return str(content)


def build_planner(planner: PlannerConfig, ollama_url: str) -> OllamaPlanner | OpenAICompatiblePlanner:
    if planner.provider == "openai":
        if not planner.base_url:
            raise ValueError("provider=openai の場合は base_url の指定が必要です")
        return OpenAICompatiblePlanner(planner.base_url, planner)
    if planner.provider != "ollama":
        raise ValueError(f"未対応の planner provider です: {planner.provider}")
    return OllamaPlanner(ollama_url, planner)
