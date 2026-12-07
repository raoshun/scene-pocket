"""AIモデル・パイプライン設定（config/models.yaml）の読み込み。"""

from dataclasses import dataclass
from pathlib import Path

import yaml

from app.core.config import get_settings


@dataclass(frozen=True)
class VisionConfig:
    model: str
    provider: str = "ollama"
    # provider=openai のときのベースURL（/chat/completions の手前まで）
    base_url: str = ""
    frames_per_scene: int = 4
    timeout_seconds: int = 600


@dataclass(frozen=True)
class PipelineConfig:
    max_scene_seconds: float = 10.0
    scene_detect_threshold: float = 27.0


@dataclass(frozen=True)
class WorkerConfig:
    vision: VisionConfig
    pipeline: PipelineConfig
    transcription_enabled: bool = False


def load_worker_config(config_dir: Path | None = None) -> WorkerConfig:
    directory = config_dir or Path(get_settings().config_dir)
    raw = yaml.safe_load((directory / "models.yaml").read_text()) or {}
    vision_raw = raw.get("models", {}).get("vision", {})
    pipeline_raw = raw.get("pipeline", {})
    whisper_raw = raw.get("models", {}).get("transcription", {})
    return WorkerConfig(
        vision=VisionConfig(
            model=vision_raw.get("model", "gemma4:e4b"),
            provider=str(vision_raw.get("provider", "ollama")),
            base_url=str(vision_raw.get("base_url", "")),
            frames_per_scene=int(vision_raw.get("frames_per_scene", 4)),
            timeout_seconds=int(vision_raw.get("timeout_seconds", 600)),
        ),
        pipeline=PipelineConfig(
            max_scene_seconds=float(pipeline_raw.get("max_scene_seconds", 10)),
            scene_detect_threshold=float(
                pipeline_raw.get("scene_detect_threshold", 27.0)
            ),
        ),
        transcription_enabled=bool(whisper_raw.get("enabled", False)),
    )
