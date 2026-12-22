import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.agents.runner import InvestigationRunner
from app.database.base import Base
from app.database.connection import get_session
from app.core.security import create_session_token, hash_password, hash_session_token
from app.api.dependencies import SESSION_COOKIE_NAME
from app.main import create_app
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.investigation import (
    Investigation,
    InvestigationReport,
    InvestigationStatus,
)
from app.models.user import AuthSession, User, UserRole


def _saved_report() -> dict[str, object]:
    return {
        "incident_summary": "Synthetic report summary.",
        "incident_category": "payments",
        "severity": "high",
        "affected_service": "payments-api",
        "investigation_steps": [],
        "log_findings": [],
        "evidence_collected": [],
        "confirmed_facts": [],
        "probable_root_cause": None,
        "root_cause_evidence_ids": [],
        "hypotheses": [],
        "confidence": "none",
        "recommended_actions": [],
        "unresolved_questions": ["No evidence was available."],
        "final_status": "partial",
    }


@pytest.fixture
def api_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'investigation-api.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = factory()
    incident = Incident(
        title="Synthetic payment API failure",
        description="Synthetic incident used for investigation API tests.",
        severity=IncidentSeverity.HIGH,
        status=IncidentStatus.OPEN,
        affected_service="payments-api",
    )
    session.add(incident)
    session.commit()
    incident_id = incident.id
    session.close()
    monkeypatch.setenv("DATABASE_URL", f"sqlite+pysqlite:///{tmp_path / 'api-default.sqlite'}")

    def create_client(worker=None):
        test_session = factory()
        user = User(
            email=f"api-{uuid.uuid4()}@example.test",
            password_hash=hash_password("test-engineer-password-123"),
            role=UserRole.ENGINEER,
        )
        test_session.add(user)
        test_session.flush()
        incident_row = test_session.get(Incident, incident_id)
        assert incident_row is not None
        incident_row.created_by = user.id
        token = create_session_token()
        test_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=hash_session_token(token),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        test_session.commit()
        test_session.close()
        application = create_app(
            session_factory=factory,
            investigation_worker=worker,
        )

        def override_session() -> Iterator[Session]:
            connection = factory()
            try:
                yield connection
            finally:
                connection.close()

        application.dependency_overrides[get_session] = override_session
        test_client = TestClient(
            application,
            headers={"Origin": "http://localhost:5173"},
        )
        test_client.cookies.set(SESSION_COOKIE_NAME, token)
        return test_client

    yield create_client, incident_id, factory
    engine.dispose()


def _complete_worker(factory: sessionmaker[Session]):
    def worker(investigation_id: uuid.UUID) -> None:
        session = factory()
        try:
            investigation = session.get(Investigation, investigation_id)
            assert investigation is not None
            investigation.status = InvestigationStatus.PARTIAL
            investigation.completed_at = datetime.now(UTC)
            investigation.current_stage = None
            investigation.stage_status = {"incident_intake": "completed"}
            session.add(
                InvestigationReport(
                    investigation_id=investigation_id,
                    schema_version="1",
                    report=_saved_report(),
                )
            )
            session.commit()
        finally:
            session.close()

    return worker


def test_investigation_execution_status_and_report_api(api_fixture) -> None:
    create_client, incident_id, factory = api_fixture
    with create_client(_complete_worker(factory)) as client:
        started = client.post(f"/api/v1/incidents/{incident_id}/investigations")
        assert started.status_code == 202
        investigation_id = started.json()["id"]

        status_response = client.get(
            f"/api/v1/investigations/{investigation_id}/status"
        )
        assert status_response.status_code == 200
        assert status_response.json()["status"] in {"partial", "queued"}

        detail = client.get(f"/api/v1/investigations/{investigation_id}")
        assert detail.status_code == 200
        assert detail.json()["incident_title"] == "Synthetic payment API failure"
        assert detail.json()["incident_description"].startswith("Synthetic incident")

        report = client.get(
            f"/api/v1/investigations/{investigation_id}/report"
        )
        assert report.status_code == 200
        assert report.json()["report"]["final_status"] == "partial"


def test_invalid_incident_and_duplicate_active_run_are_rejected(api_fixture) -> None:
    create_client, incident_id, factory = api_fixture
    entered_worker = threading.Event()
    release_worker = threading.Event()

    def blocked_worker(_investigation_id: uuid.UUID) -> None:
        entered_worker.set()
        release_worker.wait(timeout=5)

    with create_client(blocked_worker) as client:
        missing = client.post(f"/api/v1/incidents/{uuid.uuid4()}/investigations")
        assert missing.status_code == 404

        started = client.post(f"/api/v1/incidents/{incident_id}/investigations")
        assert started.status_code == 202
        assert entered_worker.wait(timeout=2)

        duplicate = client.post(f"/api/v1/incidents/{incident_id}/investigations")
        assert duplicate.status_code == 409
        assert "already queued or running" in duplicate.json()["error"]["message"]
        release_worker.set()


def test_investigation_detail_and_report_return_not_found(api_fixture) -> None:
    create_client, _incident_id, _factory = api_fixture
    with create_client() as client:
        unknown_id = uuid.uuid4()
        assert client.get(f"/api/v1/investigations/{unknown_id}").status_code == 404
        assert client.get(f"/api/v1/investigations/{unknown_id}/status").status_code == 404
        assert client.get(f"/api/v1/investigations/{unknown_id}/report").status_code == 404


def test_stale_running_investigation_is_recovered_as_failed(api_fixture) -> None:
    create_client, incident_id, factory = api_fixture
    stale = datetime.now(UTC) - timedelta(minutes=2)
    session = factory()
    investigation = Investigation(
        incident_id=incident_id,
        status=InvestigationStatus.RUNNING,
        current_stage="log_analysis",
        stage_status={"log_analysis": "running"},
        started_at=stale,
        updated_at=stale,
    )
    session.add(investigation)
    session.commit()
    investigation_id = investigation.id
    session.close()

    with create_client() as client:
        response = client.get(
            f"/api/v1/investigations/{investigation_id}/status"
        )

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert response.json()["current_stage"] is None
    assert response.json()["stage_status"]["log_analysis"] == "failed"
    assert "worker_process_lost" in response.json()["error"]
