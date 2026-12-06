"""設定管理。環境変数の読み込みはここに集約する。"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    # PostgreSQL
    database_url: str = "postgresql+psycopg://scene_pocket:change-me@postgres:5432/scene_pocket"

    # Redis（Celery broker / result backend）
    redis_url: str = "redis://redis:6379/0"

    # MinIO
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "scene-pocket"
    minio_secure: bool = False

    # Ollama（ホスト側サービス）
    ollama_url: str = "http://host.docker.internal:11434"

    # アップロード
    upload_max_mb: int = 1024

    # API
    cors_origins: str = "http://localhost:3000"
    log_level: str = "info"

    # 設定ファイルディレクトリ（config/ をマウントする）
    config_dir: str = "/config"

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
