from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.base import Base
from app.database.connection import get_engine, get_session
from app.main import create_app
from app.models import AuditLog, Incident, Investigation
from app.models.user import User, UserRole


@pytest.fixture
def database(tmp_path):
    database_path = tmp_path / "test.sqlite"
    engine = create_engine(
        f"sqlite+pysqlite:///{database_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture
def application(monkeypatch: pytest.MonkeyPatch, database):
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    get_settings.cache_clear()
    application = create_app()

    def override_session() -> Iterator[Session]:
        session = database()
        try:
            yield session
        finally:
            session.close()

    application.dependency_overrides[get_session] = override_session
    yield application
    application.dependency_overrides.clear()
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def anonymous_client(application) -> Iterator[TestClient]:
    with TestClient(
        application,
        headers={"Origin": "http://localhost:5173"},
    ) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client: TestClient) -> Iterator[TestClient]:
    response = anonymous_client.post(
        "/api/v1/auth/register",
        json={"email": "engineer@example.test", "password": "test-engineer-password-123"},
    )
    assert response.status_code == 201
    yield anonymous_client


@pytest.fixture
def admin_client(anonymous_client: TestClient, database) -> Iterator[TestClient]:
    response = anonymous_client.post(
        "/api/v1/auth/register",
        json={"email": "admin@example.test", "password": "test-admin-password-123"},
    )
    assert response.status_code == 201
    with database() as session:
        user = session.scalar(select(User).where(User.email == "admin@example.test"))
        assert user is not None
        user.role = UserRole.ADMIN
        session.commit()
    yield anonymous_client


@pytest.fixture
def db_session(database) -> Iterator[Session]:
    session = database()
    try:
        yield session
    finally:
        session.close()
