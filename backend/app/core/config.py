from functools import lru_cache
from pathlib import Path
import uuid

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "OpsPilot API"
    app_version: str = "0.1.0"
    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://localhost:54329/opspilot"
    migration_database_url: str | None = None
    investigation_database_url: str | None = None
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:3b"
    ollama_timeout_seconds: int = Field(default=120, ge=1, le=900)
    ollama_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)
    ollama_num_ctx: int = Field(default=4096, ge=512, le=32768)
    ollama_keep_alive: str = "2m"
    ollama_max_prompt_chars: int = Field(default=16_000, ge=1000, le=100_000)
    investigation_log_directory: Path = Path("./data/sample_logs")
    investigation_log_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)
    investigation_slow_latency_threshold_ms: int = Field(default=1000, ge=100, le=60_000)
    investigation_sql_timeout_seconds: int = Field(default=5, ge=1, le=60)
    investigation_sql_max_rows: int = Field(default=50, ge=1, le=500)
    investigation_max_pending: int = Field(default=3, ge=1, le=20)
    investigation_node_timeout_seconds: int = Field(default=180, ge=1, le=900)
    investigation_llm_max_retries: int = Field(default=1, ge=0, le=3)
    upload_directory: Path = Path("./data/uploads")
    chroma_persist_directory: Path = Path("./data/chroma")
    chroma_collection_name: str = "opspilot_knowledge"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = Field(default=384, gt=0)
    embedding_batch_size: int = Field(default=16, ge=1, le=128)
    max_upload_size_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    max_request_body_size_bytes: int = Field(default=12 * 1024 * 1024, gt=0)
    auth_session_ttl_seconds: int = Field(default=8 * 60 * 60, ge=900, le=7 * 24 * 60 * 60)
    auth_login_requests_per_minute: int = Field(default=5, ge=1, le=60)
    auth_registration_enabled: bool = True
    session_cookie_secure: bool | None = None
    mcp_user_id: uuid.UUID | None = None
    rag_chunk_size: int = Field(default=1200, ge=100, le=10_000)
    rag_chunk_overlap: int = Field(default=150, ge=0, le=2000)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def validate_chunk_overlap(self) -> "Settings":
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError("RAG_CHUNK_OVERLAP must be smaller than RAG_CHUNK_SIZE.")
        if self.max_request_body_size_bytes < self.max_upload_size_bytes:
            raise ValueError("MAX_REQUEST_BODY_SIZE_BYTES must cover MAX_UPLOAD_SIZE_BYTES.")
        if self.is_production:
            if "database_url" not in self.model_fields_set:
                raise ValueError("DATABASE_URL must be explicitly configured in production.")
            if not self.database_url.startswith("postgresql"):
                raise ValueError("Production DATABASE_URL must use PostgreSQL.")
            if (
                "investigation_database_url" not in self.model_fields_set
                or not self.investigation_database_url
            ):
                raise ValueError(
                    "INVESTIGATION_DATABASE_URL must be explicitly configured in production."
                )
            if not self.investigation_database_url.startswith("postgresql"):
                raise ValueError("Production INVESTIGATION_DATABASE_URL must use PostgreSQL.")
            try:
                application_url = make_url(self.database_url)
                investigation_url = make_url(self.investigation_database_url)
            except (ArgumentError, ValueError):
                raise ValueError(
                    "Production database URLs must be valid PostgreSQL URLs."
                ) from None
            if application_url.database != investigation_url.database:
                raise ValueError(
                    "Production database connections must target the same PostgreSQL database."
                )
            if self.migration_database_url:
                try:
                    migration_url = make_url(self.migration_database_url)
                except (ArgumentError, ValueError):
                    raise ValueError(
                        "MIGRATION_DATABASE_URL must be a valid PostgreSQL URL."
                    ) from None
                if (
                    not migration_url.drivername.startswith("postgresql")
                    or not migration_url.username
                ):
                    raise ValueError(
                        "MIGRATION_DATABASE_URL must be a valid PostgreSQL URL."
                    )
                if migration_url.database != application_url.database:
                    raise ValueError(
                        "Production migrations must target the same PostgreSQL database."
                    )
                if migration_url.username in {
                    application_url.username,
                    investigation_url.username,
                }:
                    raise ValueError(
                        "Production migrations must use a separate PostgreSQL role."
                    )
            if (
                not application_url.username
                or not investigation_url.username
                or application_url.username == investigation_url.username
            ):
                raise ValueError(
                    "Production investigation and application connections must use a different "
                    "PostgreSQL role."
                )
            if not self.cors_origins or any(
                origin == "*" or not origin.startswith("https://")
                for origin in self.cors_origins
            ):
                raise ValueError(
                    "Production CORS_ORIGINS must contain only explicit HTTPS origins."
                )
            if self.auth_registration_enabled:
                raise ValueError("AUTH_REGISTRATION_ENABLED must be false in production.")
            if self.session_cookie_secure is False:
                raise ValueError("SESSION_COOKIE_SECURE cannot be disabled in production.")
            if self.log_level.strip().upper() == "DEBUG":
                raise ValueError("LOG_LEVEL cannot be DEBUG in production.")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment.casefold() in {"prod", "production"}

    @property
    def secure_session_cookie(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.is_production

    def resolve_path(self, path: Path) -> Path:
        return path if path.is_absolute() else PROJECT_ROOT / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
