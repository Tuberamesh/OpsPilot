from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedUser
from app.database.connection import get_session
from app.models.audit_log import AuditLog
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.schemas.incidents import (
    DashboardActivity,
    DashboardActivityItem,
    DashboardSummary,
    IncidentListItem,
)
from app.models.user import User, UserRole

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def get_summary(
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> DashboardSummary:
    scope = [] if user.role == UserRole.ADMIN else [Incident.created_by == user.id]
    counts = dict(
        session.execute(
            select(Incident.severity, func.count(Incident.id))
            .where(*scope)
            .group_by(Incident.severity)
        ).all()
    )
    total = sum(counts.values())
    status_counts = dict(
        session.execute(
            select(Incident.status, func.count(Incident.id)).where(*scope).group_by(Incident.status)
        ).all()
    )
    recent = session.scalars(
        select(Incident)
        .where(*scope)
        .order_by(Incident.created_at.desc(), Incident.id)
        .limit(5)
    ).all()
    return DashboardSummary(
        total_incidents=total,
        open_incidents=status_counts.get(IncidentStatus.OPEN, 0)
        + status_counts.get(IncidentStatus.INVESTIGATING, 0),
        critical_incidents=counts.get(IncidentSeverity.CRITICAL, 0),
        resolved_incidents=status_counts.get(IncidentStatus.RESOLVED, 0),
        severity_distribution={severity: counts.get(severity, 0) for severity in IncidentSeverity},
        recent_incidents=[IncidentListItem.model_validate(item) for item in recent],
    )


@router.get("/activity", response_model=DashboardActivity)
def get_activity(
    limit: int = Query(default=10, ge=1, le=50),
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> DashboardActivity:
    query = (
        select(AuditLog, Incident.title, Incident.severity)
        .outerjoin(Incident, AuditLog.incident_id == Incident.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
    )
    if user.role != UserRole.ADMIN:
        query = (
            select(AuditLog, Incident.title, Incident.severity)
            .join(Incident, AuditLog.incident_id == Incident.id)
            .where(Incident.created_by == user.id)
            .order_by(AuditLog.created_at.desc(), AuditLog.id)
        )
    records = session.execute(query.limit(limit)).all()
    return DashboardActivity(
        items=[
            DashboardActivityItem(
                id=log.id,
                action=log.action,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                details=log.details,
                created_at=log.created_at,
                incident_title=title,
                severity=severity,
            )
            for log, title, severity in records
        ]
    )
