"""Application settings, loaded from environment variables (12-factor)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Workbook AI Orchestrator"
    version: str = "0.2.0"
    environment: Literal["development", "production", "test"] = "production"
    log_level: str = "INFO"
    log_json: bool = True
    enable_api_docs: bool = False

    # --- secrets (required) ---
    secret_key: str = Field(min_length=32, description="Signs access tokens")
    encryption_key: str = Field(min_length=32, description="Encrypts provider API keys at rest")

    # --- infrastructure ---
    database_url: str = "postgresql+asyncpg://workbook:workbook@db:5432/workbook"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    redis_url: str | None = "redis://redis:6379/0"

    # --- auth ---
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14
    cookie_secure: Literal["auto", "true", "false"] = "auto"
    password_min_length: int = 10

    # --- rate limits (requests per window) ---
    login_rate_limit: int = 10  # per 15 minutes per IP+email
    public_api_rate_limit: int = 120  # per minute per API key
    console_rate_limit: int = 600  # per minute per user

    # --- public API (/v1) ---
    # Comma-separated browser origins allowed to call /v1 directly (CORS), e.g.
    # "https://portal.example.com,https://intranet.example.com". "*" allows any origin.
    # Empty (default) disables CORS: call the API from your backend so keys stay server-side.
    public_api_cors_origins: str = ""

    # --- files ---
    storage_dir: str = "/data/uploads"
    max_upload_mb: int = 50

    # --- document intelligence ---
    document_max_pages: int = 50  # per file
    document_max_megapixels: int = 60  # per page image; guards against decompression bombs
    ocr_timeout_seconds: float = 300  # per page; local reading models on a CPU are slow
    document_result_ttl_hours: int = 24  # analysed files and results are deleted after this
    document_review_ttl_days: int = 30  # ... except results still waiting for a person

    # --- bundled local models (registered on first start) ---
    ollama_base_url: str | None = "http://ollama:11434/v1"
    local_chat_model: str | None = "qwen2.5:1.5b"
    local_embedding_model: str | None = "qwen3-embedding:0.6b"
    # Bundled reading model for document projects (the `ocr` service). Blank = not used.
    local_ocr_url: str | None = None
    local_ocr_model: str = "rapidocr-ppocrv5-arabic"

    # --- worker ---
    worker_concurrency: int = 2
    worker_poll_seconds: float = 1.5
    job_max_attempts: int = 3
    embed_batch_size: int = 16

    @field_validator("redis_url", "ollama_base_url", "local_ocr_url")
    @classmethod
    def _blank_is_off(cls, value: str | None) -> str | None:
        """Blank switches the service off. Windows cannot hold an empty variable, so a space counts too."""
        return (value or "").strip() or None

    @field_validator("secret_key", "encryption_key")
    @classmethod
    def _not_placeholder(cls, value: str) -> str:
        if value.lower().startswith(("change", "secret", "xxx")):
            raise ValueError("replace the placeholder with a random value (openssl rand -hex 32)")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.public_api_cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
