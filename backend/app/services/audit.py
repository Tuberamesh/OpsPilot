import uuid
from collections.abc import Mapping

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog


def add_audit_event(
    session: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str,
    incident_id: uuid.UUID | None = None,
    outcome: str = "success",
    details: Mapping[str, object] | None = None,
) -> AuditLog:
    safe_details = dict(details or {})
    safe_details["outcome"] = outcome
    event = AuditLog(
        actor_id=actor_id,
        incident_id=incident_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id[:36],
        outcome=outcome,
        details=safe_details,
    )
    session.add(event)
    return event
