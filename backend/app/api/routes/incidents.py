import uuid
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import AuthenticatedUser, EngineerOrAdmin
from app.database.connection import get_session
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.user import User, UserRole
from app.schemas.incidents import (
    IncidentCreate,
    IncidentDetailResponse,
    IncidentListItem,
    IncidentResponse,
    IncidentUpdate,
    PaginatedIncidents,
)
from app.services.audit import add_audit_event
from app.services.authorization import get_visible_incident

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.post("", response_model=IncidentResponse, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    user: User = Depends(EngineerOrAdmin),
    session: Session = Depends(get_session),
) -> Incident:
    incident = Incident(**payload.model_dump(), created_by=user.id)
    session.add(incident)
    session.flush()
    add_audit_event(
        session,
        actor_id=user.id,
        action="incident.created",
        resource_type="incident",
        resource_id=str(incident.id),
        incident_id=incident.id,
        details={"fields": sorted(payload.model_fields_set)},
    )
    session.commit()
    session.refresh(incident)
    return incident


@router.get("", response_model=PaginatedIncidents)
def list_incidents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    severity: IncidentSeverity | None = None,
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None, min_length=1, max_length=200),
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> PaginatedIncidents:
    filters = [] if user.role == UserRole.ADMIN else [Incident.created_by == user.id]
    if severity is not None:
        filters.append(Incident.severity == severity)
    if status_filter is not None:
        filters.append(Incident.status == status_filter)
    if q is not None:
        term = f"%{q.strip()}%"
        filters.append(
            Incident.title.ilike(term)
            | Incident.description.ilike(term)
            | Incident.affected_service.ilike(term)
        )

    total = session.scalar(select(func.count()).select_from(Incident).where(*filters)) or 0
    incidents = session.scalars(
        select(Incident)
        .where(*filters)
        .order_by(Incident.created_at.desc(), Incident.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedIncidents(
        items=[IncidentListItem.model_validate(incident) for incident in incidents],
        total=total,
        page=page,
        page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.get("/{incident_id}", response_model=IncidentDetailResponse)
def get_incident(
    incident_id: uuid.UUID,
    request: Request,
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> Incident:
    incident = get_visible_incident(session, incident_id, user, request)
    incident = session.scalar(
        select(Incident)
        .options(selectinload(Incident.investigations), selectinload(Incident.audit_logs))
        .where(Incident.id == incident.id)
    )
    assert incident is not None
    incident.investigations.sort(key=lambda item: item.started_at, reverse=True)
    incident.audit_logs.sort(key=lambda item: item.created_at, reverse=True)
    return incident


@router.patch("/{incident_id}", response_model=IncidentResponse)
def update_incident(
    incident_id: uuid.UUID,
    payload: IncidentUpdate,
    request: Request,
    user: User = Depends(EngineerOrAdmin),
    session: Session = Depends(get_session),
) -> Incident:
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one field must be provided",
        )
    if any(value is None for value in changes.values()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Incident fields cannot be null",
        )
    incident = get_visible_incident(session, incident_id, user, request)

    for field, value in changes.items():
        setattr(incident, field, value)
    add_audit_event(
        session,
        actor_id=user.id,
        action="incident.updated",
        resource_type="incident",
        resource_id=str(incident.id),
        incident_id=incident.id,
        details={"fields": sorted(changes)},
    )
    session.commit()
    session.refresh(incident)
    return incident


@router.delete("/{incident_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_incident(
    incident_id: uuid.UUID,
    request: Request,
    user: User = Depends(EngineerOrAdmin),
    session: Session = Depends(get_session),
) -> Response:
    incident = get_visible_incident(session, incident_id, user, request)
    add_audit_event(
        session,
        actor_id=user.id,
        action="incident.deleted",
        resource_type="incident",
        resource_id=str(incident.id),
        incident_id=incident.id,
        details={"fields": []},
    )
    session.delete(incident)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
