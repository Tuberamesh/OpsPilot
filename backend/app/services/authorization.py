import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.incident import Incident
from app.models.user import User, UserRole
from app.services.audit import add_audit_event


def incident_scope(user: User):
    if user.role == UserRole.ADMIN:
        return True
    return Incident.created_by == user.id


def document_scope(user: User):
    if user.role == UserRole.ADMIN:
        return True
    return Document.uploaded_by == user.id


def get_visible_incident(
    session: Session,
    incident_id: uuid.UUID,
    user: User,
    request: Request,
) -> Incident:
    query = select(Incident).where(Incident.id == incident_id)
    if user.role != UserRole.ADMIN:
        query = query.where(Incident.created_by == user.id)
    incident = session.scalar(query)
    if incident is None:
        record_denied_resource_access(
            session,
            user=user,
            resource_type="incident",
            resource_id=str(incident_id),
            path=request.url.path,
        )
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found.")
    return incident


def get_visible_document(
    session: Session,
    document_id: uuid.UUID,
    user: User,
    request: Request,
) -> Document:
    query = select(Document).where(Document.id == document_id)
    if user.role != UserRole.ADMIN:
        query = query.where(Document.uploaded_by == user.id)
    document = session.scalar(query)
    if document is None:
        record_denied_resource_access(
            session,
            user=user,
            resource_type="knowledge_document",
            resource_id=str(document_id),
            path=request.url.path,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge document not found.",
        )
    return document


def record_denied_resource_access(
    session: Session,
    *,
    user: User,
    resource_type: str,
    resource_id: str,
    path: str,
) -> None:
    add_audit_event(
        session,
        actor_id=user.id,
        action="authorization.resource_access_denied",
        resource_type=resource_type,
        resource_id=resource_id,
        outcome="denied",
        details={"path": path},
    )
    session.commit()
