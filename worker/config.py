"""AIモデル・パイプライン設定（config/models.yaml）の読み込み。"""

from dataclasses import dataclass, field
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
    timeout_seconds: int = 120


@dataclass(frozen=True)
class PipelineConfig:
    max_scene_seconds: float = 10.0
    scene_detect_threshold: float = 27.0


@dataclass(frozen=True)
class TranscriptionConfig:
    """音声解析（faster-whisper）の設定（models.transcription セクション）。"""

    enabled: bool = False
    # CTranslate2 のモデル名（tiny / base / small / medium など）
    model: str = "small"
    # auto は GPU があれば CUDA、なければ CPU を使う
    device: str = "auto"
    # CPU では int8 が高速。品質重視なら float32
    compute_type: str = "int8"
    # 言語を固定すると精度と速度が安定する。None で自動検出
    language: str | None = None
    # 無音を飛ばして幻聴的な誤出力を減らす
    vad_filter: bool = True


@dataclass(frozen=True)
class PlannerConfig:
    """編集プラン生成 LLM の設定（models.planner セクション）。"""

    provider: str = "ollama"
    # provider=openai のときのベースURL（/chat/completions の手前まで）
    base_url: str = ""
    model: str = "gpt-oss:120b-cloud"
    timeout_seconds: int = 120
    temperature: float = 0.2
    max_tokens: int = 4096


@dataclass
class WorkerConfig:
    vision: VisionConfig
    pipeline: PipelineConfig
    transcription: TranscriptionConfig = field(default_factory=TranscriptionConfig)
    planner: PlannerConfig = field(default_factory=PlannerConfig)


def load_worker_config(config_dir: Path | None = None) -> WorkerConfig:
    directory = config_dir or Path(get_settings().config_dir)
    raw = yaml.safe_load((directory / "models.yaml").read_text()) or {}
    vision_raw = raw.get("models", {}).get("vision", {})
    pipeline_raw = raw.get("pipeline", {})
    whisper_raw = raw.get("models", {}).get("transcription", {})
    planner_raw = raw.get("models", {}).get("planner", {})
    return WorkerConfig(
        vision=VisionConfig(
            model=vision_raw.get("model", "gemma4:e4b"),
            provider=str(vision_raw.get("provider", "ollama")),
            base_url=str(vision_raw.get("base_url", "")),
            frames_per_scene=int(vision_raw.get("frames_per_scene", 4)),
            timeout_seconds=int(vision_raw.get("timeout_seconds", 120)),
        ),
        pipeline=PipelineConfig(
            max_scene_seconds=float(pipeline_raw.get("max_scene_seconds", 10)),
            scene_detect_threshold=float(
                pipeline_raw.get("scene_detect_threshold", 27.0)
            ),
        ),
        transcription=TranscriptionConfig(
            enabled=bool(whisper_raw.get("enabled", False)),
            model=str(whisper_raw.get("model", "small")),
            device=str(whisper_raw.get("device", "auto")),
            compute_type=str(whisper_raw.get("compute_type", "int8")),
            language=whisper_raw.get("language") or None,
            vad_filter=bool(whisper_raw.get("vad_filter", True)),
        ),
        planner=PlannerConfig(
            provider=str(planner_raw.get("provider", "ollama")),
            base_url=str(planner_raw.get("base_url", "")),
            model=str(planner_raw.get("model", "gpt-oss:120b-cloud")),
            timeout_seconds=int(planner_raw.get("timeout_seconds", 120)),
            temperature=float(planner_raw.get("temperature", 0.2)),
            max_tokens=int(planner_raw.get("max_tokens", 4096)),
        ),
    )
