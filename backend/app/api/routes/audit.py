import uuid
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import AdminUser
from app.database.connection import get_session
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.auth import AuditEventResponse, PaginatedAuditEvents

router = APIRouter(tags=["audit"])


@router.get("/audit-events", response_model=PaginatedAuditEvents)
def list_audit_events(
    _admin: User = Depends(AdminUser),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_session),
) -> PaginatedAuditEvents:
    total = session.scalar(select(func.count()).select_from(AuditLog)) or 0
    records = session.scalars(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedAuditEvents(
        items=[AuditEventResponse.model_validate(item) for item in records],
        total=total,
        page=page,
        page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.get("/audit-events/{event_id}", response_model=AuditEventResponse)
def get_audit_event(
    event_id: uuid.UUID,
    _admin: User = Depends(AdminUser),
    session: Session = Depends(get_session),
) -> AuditEventResponse:
    record = session.get(AuditLog, event_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit event not found.")
    return AuditEventResponse.model_validate(record)
