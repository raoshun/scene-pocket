"""設定ローダーのテスト。"""

from pathlib import Path

import pytest

from worker.config import load_worker_config


def test_同梱設定を読み込める(tmp_path: Path) -> None:
    # コンテナ内では /config にマウントされる（docs/development.md の実行手順）
    directory = Path("/config") if Path("/config/models.yaml").exists() else Path("config")
    config = load_worker_config(directory)
    assert config.vision.model
    assert config.pipeline.max_scene_seconds > 0


def test_openaiプロバイダ設定を読み込める(tmp_path: Path) -> None:
    (tmp_path / "models.yaml").write_text(
        """
models:
  vision:
    provider: openai
    base_url: http://192.168.11.45:8080/v1
    model: some-vision-model
""",
        encoding="utf-8",
    )
    config = load_worker_config(tmp_path)
    assert config.vision.provider == "openai"
    assert config.vision.base_url == "http://192.168.11.45:8080/v1"


def test_既定プロバイダはollama(tmp_path: Path) -> None:
    (tmp_path / "models.yaml").write_text(
        "models:\n  vision:\n    model: m\n", encoding="utf-8"
    )
    config = load_worker_config(tmp_path)
    assert config.vision.provider == "ollama"
    assert config.vision.base_url == ""


def test_yamlから個別設定(tmp_path: Path) -> None:
    (tmp_path / "models.yaml").write_text(
        """
models:
  vision:
    model: qwen3-vl:8b
    frames_per_scene: 4
    timeout_seconds: 90
  transcription:
    enabled: false
pipeline:
  max_scene_seconds: 20
""",
        encoding="utf-8",
    )
    config = load_worker_config(tmp_path)
    assert config.vision.model == "qwen3-vl:8b"
    assert config.vision.frames_per_scene == 4
    assert config.pipeline.max_scene_seconds == 20.0
    assert config.transcription.enabled is False


def test_transcription設定を読み込める(tmp_path: Path) -> None:
    (tmp_path / "models.yaml").write_text(
        """
models:
  vision:
    model: v
  transcription:
    enabled: true
    model: medium
    device: cuda
    compute_type: float16
    language: ja
    vad_filter: false
""",
        encoding="utf-8",
    )
    config = load_worker_config(tmp_path)
    assert config.transcription.enabled is True
    assert config.transcription.model == "medium"
    assert config.transcription.device == "cuda"
    assert config.transcription.compute_type == "float16"
    assert config.transcription.language == "ja"
    assert config.transcription.vad_filter is False


def test_planner設定を読み込める(tmp_path) -> None:
    (tmp_path / "models.yaml").write_text(
        """
models:
  vision:
    model: v
  planner:
    provider: openai
    base_url: http://llm.test/v1
    model: deepseek
    timeout_seconds: 60
    temperature: 0.4
    max_tokens: 2048
""",
        encoding="utf-8",
    )
    config = load_worker_config(tmp_path)
    assert config.planner.provider == "openai"
    assert config.planner.base_url == "http://llm.test/v1"
    assert config.planner.model == "deepseek"
    assert config.planner.timeout_seconds == 60
    assert config.planner.temperature == pytest.approx(0.4)
    assert config.planner.max_tokens == 2048


def test_planner既定値(tmp_path) -> None:
    (tmp_path / "models.yaml").write_text(
        "models:\n  vision:\n    model: v\n", encoding="utf-8"
    )
    config = load_worker_config(tmp_path)
    assert config.planner.provider == "ollama"
    assert config.planner.model == "gpt-oss:120b-cloud"
