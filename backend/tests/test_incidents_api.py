import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.investigation import Investigation, InvestigationStatus


def create_incident(client: TestClient, **overrides) -> dict:
    payload = {
        "title": "Payment requests timing out",
        "description": "Payment API requests are returning gateway timeouts.",
        "severity": "high",
        "affected_service": "payments-api",
    }
    payload.update(overrides)
    response = client.post("/api/v1/incidents", json=payload)
    assert response.status_code == 201
    return response.json()


def test_create_and_retrieve_incident_and_audit_history(client: TestClient) -> None:
    created = create_incident(client)

    response = client.get(f"/api/v1/incidents/{created['id']}")

    assert response.status_code == 200
    assert response.json()["title"] == "Payment requests timing out"
    assert response.json()["status"] == "open"
    assert response.json()["investigations"] == []
    assert [entry["action"] for entry in response.json()["audit_logs"]] == ["incident.created"]


def test_create_rejects_invalid_input(client: TestClient) -> None:
    response = client.post(
        "/api/v1/incidents",
        json={
            "title": "x",
            "description": "short",
            "severity": "urgent",
            "affected_service": "",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_create_trims_text_and_rejects_whitespace_only_fields(client: TestClient) -> None:
    created = create_incident(
        client,
        title="  Payment outage  ",
        description="  Payment gateway is timing out.  ",
        affected_service="  payments-api  ",
    )
    invalid = client.post(
        "/api/v1/incidents",
        json={
            "title": "   ",
            "description": "          ",
            "severity": "high",
            "affected_service": "  ",
        },
    )

    assert created["title"] == "Payment outage"
    assert created["description"] == "Payment gateway is timing out."
    assert created["affected_service"] == "payments-api"
    assert invalid.status_code == 422


def test_list_incidents_paginates_filters_and_searches(client: TestClient) -> None:
    create_incident(client, title="Payment is failing", severity="critical")
    create_incident(client, title="Search API is slow", severity="medium")
    create_incident(client, title="Payment recovery complete", severity="high", status="resolved")

    response = client.get(
        "/api/v1/incidents",
        params={"severity": "critical", "status": "open", "q": "payment", "page": 1, "page_size": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["page"] == 1
    assert body["pages"] == 1
    assert body["items"][0]["title"] == "Payment is failing"


def test_update_records_changed_field_names(client: TestClient) -> None:
    created = create_incident(client)

    response = client.patch(
        f"/api/v1/incidents/{created['id']}",
        json={"status": "investigating", "severity": "critical"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "investigating"
    assert response.json()["severity"] == "critical"
    detail = client.get(f"/api/v1/incidents/{created['id']}").json()
    assert detail["audit_logs"][0]["action"] == "incident.updated"
    assert detail["audit_logs"][0]["details"]["fields"] == ["severity", "status"]


def test_update_empty_or_null_payload_is_rejected(client: TestClient) -> None:
    created = create_incident(client)

    empty_response = client.patch(f"/api/v1/incidents/{created['id']}", json={})
    null_response = client.patch(f"/api/v1/incidents/{created['id']}", json={"title": None})

    assert empty_response.status_code == 422
    assert null_response.status_code == 422


def test_delete_removes_incident_and_preserves_audit_history(
    client: TestClient,
    db_session: Session,
) -> None:
    created = create_incident(client)
    incident_id = uuid.UUID(created["id"])
    db_session.add(
        Investigation(incident_id=incident_id, status=InvestigationStatus.QUEUED)
    )
    db_session.commit()

    response = client.delete(f"/api/v1/incidents/{incident_id}")

    assert response.status_code == 204
    assert client.get(f"/api/v1/incidents/{incident_id}").status_code == 404
    assert db_session.query(Investigation).filter_by(incident_id=incident_id).count() == 0
    delete_audit = db_session.query(AuditLog).filter_by(action="incident.deleted").one()
    assert delete_audit.resource_id == str(incident_id)
    assert delete_audit.incident_id is None


def test_dashboard_aggregates_real_incidents_and_activity(
    client: TestClient,
) -> None:
    create_incident(client, severity="critical")
    create_incident(client, severity="medium", status="resolved")

    summary = client.get("/api/v1/dashboard/summary")
    activity = client.get("/api/v1/dashboard/activity?limit=1")

    assert summary.status_code == 200
    assert summary.json()["total_incidents"] == 2
    assert summary.json()["open_incidents"] == 1
    assert summary.json()["critical_incidents"] == 1
    assert summary.json()["resolved_incidents"] == 1
    assert summary.json()["severity_distribution"] == {
        "low": 0,
        "medium": 1,
        "high": 0,
        "critical": 1,
    }
    assert len(activity.json()["items"]) == 1


def test_investigations_are_retrievable_with_incident_context(
    client: TestClient,
    db_session: Session,
) -> None:
    created = create_incident(client, title="Database pool saturated")
    investigation = Investigation(
        incident_id=uuid.UUID(created["id"]),
        status=InvestigationStatus.COMPLETED,
        summary="Connection pool reached its configured limit.",
    )
    db_session.add(investigation)
    db_session.commit()
    db_session.refresh(investigation)

    listing = client.get("/api/v1/investigations")
    detail = client.get(f"/api/v1/investigations/{investigation.id}")

    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["incident_title"] == "Database pool saturated"
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"


def test_unknown_incident_returns_not_found(client: TestClient) -> None:
    response = client.get(f"/api/v1/incidents/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"
