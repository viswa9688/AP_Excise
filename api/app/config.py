from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_JWT_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["dev", "production"] = "dev"
    database_url: str
    jwt_secret: str = DEV_JWT_SECRET
    jwt_expire_minutes: int = 480
    cors_origins: str = "http://localhost:3000"
    login_rate_limit_window_seconds: int = 900
    login_rate_limit_per_ip: int = 30
    login_rate_limit_per_email: int = 10
    storage_backend: str = "local"
    storage_local_path: str = "data/uploads"
    ocr_provider: str = ""
    llm_provider: str = ""
    # The law assistant only sends public Acts and the question. Empty means follow llm_provider.
    library_llm_provider: str = ""
    embedding_provider: str = "sarvam"
    speech_provider: str = "sarvam"
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_ocr_model: str = ""
    sarvam_ocr_language: str = ""
    sarvam_ocr_poll_seconds: float = 5
    sarvam_ocr_timeout_seconds: float = 180
    sarvam_llm_model: str = ""
    sarvam_llm_max_tokens: int = 4096
    sarvam_embedding_model: str = ""
    sarvam_speech_model: str = ""
    max_upload_bytes: int = 15 * 1024 * 1024
    mock_ocr_model: str = "mock-ocr"
    mock_llm_model: str = "mock-extract"
    mock_step_delay_seconds: float = 0.8
    resolution_include_unreviewed: bool = False
    resolution_autolink: bool = False
    resolution_auto_min: int = 85
    resolution_review_min: int = 45
    transliteration_provider: str = "offline"
    graph_node_cap: int = 40
    graph_node_step: int = 40
    graph_depth: int = 2
    graph_widely_shared: int = 5

    @field_validator("database_url")
    @classmethod
    def _use_psycopg_driver(cls, value: str) -> str:
        # Railway and similar hosts give postgres:// or postgresql://; use the psycopg driver.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def resolved_storage_path(self) -> Path:
        path = Path(self.storage_local_path)
        if not path.is_absolute():
            path = REPO_ROOT / path
        return path


def assert_production_safe(settings: Settings) -> None:
    if settings.app_env != "production":
        return
    if not settings.jwt_secret or settings.jwt_secret == DEV_JWT_SECRET:
        raise SystemExit("JWT_SECRET must be set to a unique value when APP_ENV=production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
