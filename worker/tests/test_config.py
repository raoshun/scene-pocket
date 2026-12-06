"""設定ローダーのテスト。"""

from pathlib import Path

from worker.config import load_worker_config


def test_同梱設定を読み込める(tmp_path: Path) -> None:
    config = load_worker_config(Path("config"))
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
    assert config.transcription_enabled is False
