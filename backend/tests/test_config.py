import pytest

from app.core.config import Settings


def test_settings_load_environment_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "OpsPilot Test")
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    monkeypatch.setenv("CORS_ORIGINS", '["https://ui.example.test"]')

    settings = Settings(_env_file=None)

    assert settings.app_name == "OpsPilot Test"
    assert settings.database_url == "sqlite+pysqlite:///:memory:"
    assert settings.cors_origins == ["https://ui.example.test"]


def test_settings_reject_chunk_overlap_larger_than_chunk_size() -> None:
    with pytest.raises(ValueError, match="smaller than RAG_CHUNK_SIZE"):
        Settings(
            _env_file=None,
            rag_chunk_size=100,
            rag_chunk_overlap=100,
        )


def test_production_settings_require_explicit_secure_auth_configuration() -> None:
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
        cors_origins=["https://ui.example.test"],
        auth_registration_enabled=False,
    )
    assert settings.secure_session_cookie is True
