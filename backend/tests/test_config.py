import pytest

from app.core.config import Settings


def test_settings_load_environment_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "OpsPilot Test")
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("MIGRATION_DATABASE_URL", "sqlite+pysqlite:///migration.db")
    monkeypatch.setenv("CORS_ORIGINS", '["https://ui.example.test"]')

    settings = Settings(_env_file=None)

    assert settings.app_name == "OpsPilot Test"
    assert settings.database_url == "sqlite+pysqlite:///:memory:"
    assert settings.migration_database_url == "sqlite+pysqlite:///migration.db"
    assert settings.cors_origins == ["https://ui.example.test"]


def test_settings_reject_chunk_overlap_larger_than_chunk_size() -> None:
    with pytest.raises(ValueError, match="smaller than RAG_CHUNK_SIZE"):
        Settings(
            _env_file=None,
            rag_chunk_size=100,
            rag_chunk_overlap=100,
        )


def test_production_settings_require_explicit_database_configuration() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL must be explicitly configured"):
        Settings(
            _env_file=None,
            environment="production",
            cors_origins=["https://ui.example.test"],
            auth_registration_enabled=False,
        )

    settings = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+psycopg://user:password@db.example.test/opspilot",
        investigation_database_url=(
            "postgresql+psycopg://investigator:password@db.example.test/opspilot"
        ),
        cors_origins=["https://ui.example.test"],
        auth_registration_enabled=False,
    )
    assert settings.secure_session_cookie is True


def test_production_requires_distinct_investigation_database_role() -> None:
    with pytest.raises(
        ValueError,
        match="INVESTIGATION_DATABASE_URL must be explicitly configured",
    ):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://app:password@db.example.test/opspilot",
            cors_origins=["https://ui.example.test"],
            auth_registration_enabled=False,
        )

    with pytest.raises(ValueError, match="different PostgreSQL role"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://app:password@db.example.test/opspilot",
            investigation_database_url=(
                "postgresql+psycopg://app:other-password@db.example.test/opspilot"
            ),
            cors_origins=["https://ui.example.test"],
            auth_registration_enabled=False,
        )

    with pytest.raises(ValueError, match="same PostgreSQL database"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://app:password@db.example.test/opspilot",
            investigation_database_url=(
                "postgresql+psycopg://investigator:password@db.example.test/other"
            ),
            cors_origins=["https://ui.example.test"],
            auth_registration_enabled=False,
        )


def test_production_rejects_debug_logging() -> None:
    with pytest.raises(ValueError, match="LOG_LEVEL cannot be DEBUG"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://app:password@db.example.test/opspilot",
            investigation_database_url=(
                "postgresql+psycopg://investigator:password@db.example.test/opspilot"
            ),
            cors_origins=["https://ui.example.test"],
            auth_registration_enabled=False,
            log_level="debug",
        )


def test_production_still_rejects_public_registration_and_insecure_cookies() -> None:
    production_database = {
        "environment": "production",
        "database_url": "postgresql+psycopg://app:password@db.example.test/opspilot",
        "investigation_database_url": (
            "postgresql+psycopg://investigator:password@db.example.test/opspilot"
        ),
        "cors_origins": ["https://ui.example.test"],
    }

    with pytest.raises(ValueError, match="AUTH_REGISTRATION_ENABLED must be false"):
        Settings(
            _env_file=None,
            **production_database,
            auth_registration_enabled=True,
        )

    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE cannot be disabled"):
        Settings(
            _env_file=None,
            **production_database,
            auth_registration_enabled=False,
            session_cookie_secure=False,
        )


def test_production_rejects_migration_url_using_runtime_role() -> None:
    with pytest.raises(ValueError, match="separate PostgreSQL role"):
        Settings(
            _env_file=None,
            environment="production",
            database_url="postgresql+psycopg://app:password@db.example.test/opspilot",
            migration_database_url=(
                "postgresql+psycopg://app:password@db.example.test/opspilot"
            ),
            investigation_database_url=(
                "postgresql+psycopg://investigator:password@db.example.test/opspilot"
            ),
            cors_origins=["https://ui.example.test"],
            auth_registration_enabled=False,
        )


def test_production_migration_connection_is_separate_and_targets_same_database() -> None:
    base = {
        "environment": "production",
        "database_url": "postgresql+psycopg://app:password@db.example.test/opspilot",
        "investigation_database_url": (
            "postgresql+psycopg://investigator:password@db.example.test/opspilot"
        ),
        "cors_origins": ["https://ui.example.test"],
        "auth_registration_enabled": False,
    }

    with pytest.raises(ValueError, match="separate PostgreSQL role"):
        Settings(
            _env_file=None,
            **base,
            migration_database_url=(
                "postgresql+psycopg://investigator:password@db.example.test/opspilot"
            ),
        )

    with pytest.raises(ValueError, match="same PostgreSQL database"):
        Settings(
            _env_file=None,
            **base,
            migration_database_url=(
                "postgresql+psycopg://migrator:password@db.example.test/other"
            ),
        )
