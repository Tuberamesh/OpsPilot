from datetime import UTC, datetime, timedelta
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.dependencies import SESSION_COOKIE_NAME
from app.core.security import hash_session_token
from app.models.document import Document, DocumentStatus
from app.models.investigation import Investigation, InvestigationReport, InvestigationStatus
from app.models.user import AuthSession, User, UserRole


def _register(client: TestClient, email: str) -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "valid-test-password-123"},
    )
    assert response.status_code == 201
    return response.json()["user"]


def test_registration_hashes_password_and_sets_private_session_cookie(
    anonymous_client: TestClient,
    db_session,
) -> None:
    response = anonymous_client.post(
        "/api/v1/auth/register",
        json={"email": "Engineer@Example.test", "password": "valid-test-password-123"},
    )

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "engineer@example.test"
    assert response.json()["user"]["role"] == "engineer"
    assert "password_hash" not in response.json()["user"]
    assert "token" not in response.json()
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie
    user = db_session.scalar(select(User).where(User.email == "engineer@example.test"))
    assert user is not None
    assert user.password_hash != "valid-test-password-123"
    assert user.password_hash.startswith("$argon2")


def test_login_is_generic_and_logout_revokes_the_session(
    anonymous_client: TestClient,
) -> None:
    _register(anonymous_client, "login@example.test")
    anonymous_client.post("/api/v1/auth/logout")

    invalid_password = anonymous_client.post(
        "/api/v1/auth/login",
        json={"email": "login@example.test", "password": "incorrect-password"},
    )
    unknown_user = anonymous_client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@example.test", "password": "incorrect-password"},
    )
    assert invalid_password.status_code == 401
    assert unknown_user.status_code == 401
    assert invalid_password.json() == unknown_user.json()

    login = anonymous_client.post(
        "/api/v1/auth/login",
        json={"email": "LOGIN@example.test", "password": "valid-test-password-123"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "login@example.test"
    assert anonymous_client.get("/api/v1/auth/me").status_code == 200
    assert anonymous_client.post("/api/v1/auth/logout").status_code == 204
    assert anonymous_client.get("/api/v1/auth/me").status_code == 401


def test_expired_session_and_anonymous_private_access_are_rejected(
    anonymous_client: TestClient,
    db_session,
) -> None:
    assert anonymous_client.get("/api/v1/incidents").status_code == 401
    _register(anonymous_client, "expired@example.test")
    raw_token = anonymous_client.cookies.get(SESSION_COOKIE_NAME)
    assert raw_token
    auth_session = db_session.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_session_token(raw_token))
    )
    assert auth_session is not None
    auth_session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    assert anonymous_client.get("/api/v1/auth/me").status_code == 401


def test_role_escalation_is_rejected_and_admin_operations_are_role_gated(
    client: TestClient,
) -> None:
    escalation = client.post(
        "/api/v1/auth/register",
        json={
            "email": "escalation@example.test",
            "password": "valid-test-password-123",
            "role": "admin",
        },
    )
    assert escalation.status_code == 422
    assert client.get("/api/v1/admin/users").status_code == 403


def test_admin_can_manage_users_but_cannot_change_own_role(
    admin_client: TestClient,
) -> None:
    admin_users = admin_client.get("/api/v1/admin/users")
    assert admin_users.status_code == 200
    admin = admin_client.get("/api/v1/auth/me").json()
    self_role_change = admin_client.patch(
        f"/api/v1/admin/users/{admin['id']}",
        json={"role": "viewer"},
    )
    assert self_role_change.status_code == 409
    created = admin_client.post(
        "/api/v1/admin/users",
        json={
            "email": "viewer@example.test",
            "password": "valid-test-password-123",
            "role": "viewer",
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "viewer"
    assert "password_hash" not in created.json()


def test_admin_role_changes_revoke_existing_user_sessions(
    admin_client: TestClient,
    application,
) -> None:
    with TestClient(
        application,
        headers={"Origin": "http://localhost:5173"},
    ) as engineer_client:
        user = _register(engineer_client, "role-change@example.test")
        change = admin_client.patch(
            f"/api/v1/admin/users/{user['id']}",
            json={"role": "viewer"},
        )

        assert change.status_code == 200
        assert change.json()["role"] == "viewer"
        assert engineer_client.get("/api/v1/auth/me").status_code == 401


def test_viewer_can_read_own_incident_but_cannot_create(
    client: TestClient,
    db_session,
) -> None:
    created = client.post(
        "/api/v1/incidents",
        json={
            "title": "Owned incident",
            "description": "Owned by the test account.",
            "severity": "medium",
            "affected_service": "test-service",
        },
    )
    assert created.status_code == 201
    user = db_session.scalar(select(User).where(User.email == "engineer@example.test"))
    assert user is not None
    user.role = UserRole.VIEWER
    db_session.commit()

    assert client.get(f"/api/v1/incidents/{created.json()['id']}").status_code == 200
    assert client.post(
        "/api/v1/incidents",
        json={
            "title": "Denied incident",
            "description": "A viewer cannot create incidents.",
            "severity": "low",
            "affected_service": "test-service",
        },
    ).status_code == 403


def test_other_users_cannot_read_incidents_investigations_reports_or_documents(
    client: TestClient,
    application,
    database,
    db_session,
) -> None:
    incident_response = client.post(
        "/api/v1/incidents",
        json={
            "title": "Private incident",
            "description": "Private incident details.",
            "severity": "high",
            "affected_service": "payments-api",
        },
    )
    assert incident_response.status_code == 201
    incident_id = uuid.UUID(incident_response.json()["id"])
    owner = db_session.scalar(select(User).where(User.email == "engineer@example.test"))
    assert owner is not None
    investigation = Investigation(
        incident_id=incident_id,
        requested_by=owner.id,
        status=InvestigationStatus.COMPLETED,
        stage_status={},
    )
    document = Document(
        uploaded_by=owner.id,
        original_filename="private.md",
        media_type="text/markdown",
        file_extension=".md",
        checksum="b" * 64,
        size_bytes=10,
        status=DocumentStatus.INDEXED,
        storage_path="/not-read-by-this-test",
    )
    db_session.add_all([investigation, document])
    db_session.flush()
    db_session.add(
        InvestigationReport(
            investigation_id=investigation.id,
            report={"private": "report contents"},
        )
    )
    db_session.commit()
    investigation_id = investigation.id
    document_id = document.id

    with TestClient(
        application,
        headers={"Origin": "http://localhost:5173"},
    ) as other_client:
        _register(other_client, "other@example.test")
        assert other_client.get("/api/v1/incidents").json()["total"] == 0
        assert other_client.get(f"/api/v1/incidents/{incident_id}").status_code == 404
        assert other_client.get("/api/v1/investigations").json()["total"] == 0
        assert other_client.get(f"/api/v1/investigations/{investigation_id}").status_code == 404
        assert other_client.get(
            f"/api/v1/investigations/{investigation_id}/report"
        ).status_code == 404
        assert other_client.get("/api/v1/knowledge/documents").json()["total"] == 0
        assert other_client.get(
            f"/api/v1/knowledge/documents/{document_id}"
        ).status_code == 404


def test_login_rate_limit_rejects_excess_attempts(anonymous_client: TestClient) -> None:
    results = [
        anonymous_client.post(
            "/api/v1/auth/login",
            json={"email": "unknown@example.test", "password": "incorrect-password"},
        )
        for _ in range(6)
    ]

    assert [response.status_code for response in results[:5]] == [401] * 5
    assert results[5].status_code == 429


def test_security_headers_and_cross_origin_writes_are_rejected(
    client: TestClient,
) -> None:
    health = client.get("/api/v1/health/live")
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"

    response = client.post(
        "/api/v1/incidents",
        headers={"Origin": "https://untrusted.example.test"},
        json={
            "title": "Rejected origin",
            "description": "A cross-origin browser request should fail.",
            "severity": "low",
            "affected_service": "test-service",
        },
    )
    assert response.status_code == 403
    assert "stack" not in response.text.lower()


def test_declared_oversized_request_is_rejected(anonymous_client: TestClient) -> None:
    response = anonymous_client.post(
        "/api/v1/auth/register",
        headers={"Content-Length": "12582913"},
        content=b"",
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_rejected"
