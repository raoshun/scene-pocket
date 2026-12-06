"""設定された provider に応じてVLMクライアントを生成する。"""

from worker.analyzers.ollama import OllamaVLM
from worker.analyzers.openai_compatible import OpenAICompatibleVLM
from worker.config import VisionConfig


def build_vlm(vision: VisionConfig, ollama_url: str) -> OllamaVLM | OpenAICompatibleVLM:
    if vision.provider == "openai":
        if not vision.base_url:
            raise ValueError("provider=openai の場合は base_url の指定が必要です")
        return OpenAICompatibleVLM(vision.base_url, vision)
    if vision.provider != "ollama":
        raise ValueError(f"未対応の vision provider です: {vision.provider}")
    return OllamaVLM(ollama_url, vision)
