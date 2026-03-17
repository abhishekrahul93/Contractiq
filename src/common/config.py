"""ContractIQ application configuration."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── App ────────────────────────────────────────────────
    app_name: str = "ContractIQ"
    app_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"
    debug: bool = False

    # ── Database ───────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://contractiq:contractiq_dev@localhost:5432/contractiq"
    database_url_sync: str = "postgresql://contractiq:contractiq_dev@localhost:5432/contractiq"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # ── Redis ──────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"

    # ── Object Storage (S3 / MinIO) ────────────────────────
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "contractiq"
    s3_secret_key: str = "contractiq_dev"
    s3_bucket: str = "contracts"

    # ── Anthropic LLM ─────────────────────────────────────
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-4-20250514"
    llm_max_tokens: int = 1024
    llm_cache_ttl_hours: int = 168  # 7 days

    # ── API Security ───────────────────────────────────────
    api_secret_key: str = "change-this-to-a-random-secret"
    jwt_algorithm: str = "HS256"
    jwt_expiration_hours: int = 24
    rate_limit_per_minute: int = 60

    # ── ML Models ──────────────────────────────────────────
    ner_model_path: str = "models/clause-extractor"
    similarity_model: str = "all-MiniLM-L6-v2"
    anomaly_contamination: float = 0.05
    confidence_threshold: float = 0.75

    # ── Processing ─────────────────────────────────────────
    max_upload_size_mb: int = 50
    ocr_confidence_threshold: float = 0.60
    batch_size: int = 32


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
