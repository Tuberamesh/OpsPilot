import uuid
from datetime import UTC, datetime, timedelta
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import AuthenticatedUser, EngineerOrAdmin
from app.agents.runner import InvestigationRunner
from app.core.config import get_settings
from app.database.connection import get_session
from app.models.audit_log import AuditLog
from app.models.incident import Incident, IncidentSeverity
from app.models.investigation import Investigation, InvestigationReport, InvestigationStatus
from app.models.user import User, UserRole
from app.schemas.incidents import PaginatedInvestigations
from app.schemas.investigation import (
    InvestigationDetailResponse,
    InvestigationListResponse,
    InvestigationReportResponse,
    InvestigationRunResponse,
    InvestigationStatusResponse,
)
from app.services.investigation_store import InvestigationStore
from app.services.audit import add_audit_event
from app.services.authorization import get_visible_incident, record_denied_resource_access

router = APIRouter(tags=["investigations"])


@router.get("/investigations", response_model=PaginatedInvestigations)
def list_investigations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: InvestigationStatus | None = Query(default=None, alias="status"),
    severity: IncidentSeverity | None = None,
    q: str | None = Query(default=None, min_length=1, max_length=200),
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> PaginatedInvestigations:
    filters = [] if user.role == UserRole.ADMIN else [Incident.created_by == user.id]
    if status_filter is not None:
        filters.append(Investigation.status == status_filter)
    if severity is not None:
        filters.append(Incident.severity == severity)
    if q is not None:
        filters.append(Incident.title.ilike(f"%{q.strip()}%"))

    query = select(Investigation, Incident).join(Incident).where(*filters)
    total = session.scalar(
        select(func.count()).select_from(Investigation).join(Incident).where(*filters)
    ) or 0
    rows = session.execute(
        query.order_by(Investigation.started_at.desc(), Investigation.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PaginatedInvestigations(
        items=[_list_response(investigation, incident) for investigation, incident in rows],
        total=total,
        page=page,
        page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.post(
    "/incidents/{incident_id}/investigations",
    response_model=InvestigationRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_investigation(
    incident_id: uuid.UUID,
    request: Request,
    user: User = Depends(EngineerOrAdmin),
    session: Session = Depends(get_session),
) -> InvestigationRunResponse:
    incident = get_visible_incident(session, incident_id, user, request)

    active = session.scalar(
        select(Investigation.id).where(
            Investigation.incident_id == incident_id,
            Investigation.status.in_([InvestigationStatus.QUEUED, InvestigationStatus.RUNNING]),
        )
    )
    if active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An investigation is already queued or running for this incident.",
        )

    investigation = Investigation(
        incident_id=incident_id,
        requested_by=user.id,
        status=InvestigationStatus.QUEUED,
        stage_status={},
    )
    session.add(investigation)
    try:
        session.flush()
        add_audit_event(
            session,
            actor_id=user.id,
            action="investigation.started",
            resource_type="investigation",
            resource_id=str(investigation.id),
            details={"mode": "read_only_local_worker"},
        )
        session.commit()
        session.refresh(investigation)
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An investigation is already queued or running for this incident.",
        ) from error

    runner: InvestigationRunner = request.app.state.investigation_runner
    if not runner.submit(investigation.id):
        investigation.status = InvestigationStatus.FAILED
        investigation.completed_at = datetime.now(UTC)
        investigation.updated_at = datetime.now(UTC)
        investigation.error = "worker_queue_full: local investigation capacity is exhausted."
        add_audit_event(
            session,
            actor_id=user.id,
            action="investigation.queue_rejected",
            resource_type="investigation",
            resource_id=str(investigation.id),
            outcome="failure",
            details={"reason": "capacity_exhausted"},
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The local investigation queue is full. Retry after an active run completes.",
        )
    session.refresh(investigation)
    return InvestigationRunResponse.model_validate(investigation)


@router.get(
    "/investigations/{investigation_id}/status",
    response_model=InvestigationStatusResponse,
)
def get_investigation_status(
    investigation_id: uuid.UUID,
    request: Request,
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> InvestigationStatusResponse:
    investigation = _get_investigation(session, investigation_id, user, request)
    _fail_if_orphaned(investigation, request)
    session.refresh(investigation)
    return InvestigationStatusResponse(
        id=investigation.id,
        status=investigation.status,
        current_stage=investigation.current_stage,
        stage_status=investigation.stage_status or {},
        error=investigation.error,
        updated_at=investigation.updated_at,
    )


@router.get(
    "/investigations/{investigation_id}/report",
    response_model=InvestigationReportResponse,
)
def get_investigation_report(
    investigation_id: uuid.UUID,
    request: Request,
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> InvestigationReportResponse:
    investigation = _get_investigation(session, investigation_id, user, request)
    _fail_if_orphaned(investigation, request)
    report = session.scalar(
        select(InvestigationReport).where(
            InvestigationReport.investigation_id == investigation_id
        )
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Investigation report is not available yet.",
        )
    return InvestigationReportResponse(
        id=report.id,
        investigation_id=report.investigation_id,
        schema_version=report.schema_version,
        created_at=report.created_at,
        report=report.report,
    )


@router.get(
    "/investigations/{investigation_id}",
    response_model=InvestigationDetailResponse,
)
def get_investigation(
    investigation_id: uuid.UUID,
    request: Request,
    user: User = Depends(AuthenticatedUser),
    session: Session = Depends(get_session),
) -> InvestigationDetailResponse:
    query = select(Investigation, Incident).join(Incident).where(
        Investigation.id == investigation_id
    )
    if user.role != UserRole.ADMIN:
        query = query.where(Incident.created_by == user.id)
    row = session.execute(query).first()
    if row is None:
        record_denied_resource_access(
            session,
            user=user,
            resource_type="investigation",
            resource_id=str(investigation_id),
            path=request.url.path,
        )
        raise HTTPException(status_code=404, detail="Investigation not found.")
    investigation, incident = row
    _fail_if_orphaned(investigation, request)
    session.refresh(investigation)
    return InvestigationDetailResponse(
        **_list_response(investigation, incident).model_dump(),
        incident_description=incident.description,
    )


def _list_response(
    investigation: Investigation,
    incident: Incident,
) -> InvestigationListResponse:
    return InvestigationListResponse(
        id=investigation.id,
        incident_id=investigation.incident_id,
        status=investigation.status,
        started_at=investigation.started_at,
        completed_at=investigation.completed_at,
        summary=investigation.summary,
        current_stage=investigation.current_stage,
        stage_status=investigation.stage_status or {},
        error=investigation.error,
        updated_at=investigation.updated_at,
        incident_title=incident.title,
        severity=incident.severity,
        affected_service=incident.affected_service,
    )


def _get_investigation(
    session: Session,
    investigation_id: uuid.UUID,
    user: User,
    request: Request,
) -> Investigation:
    query = select(Investigation).join(Incident).where(Investigation.id == investigation_id)
    if user.role != UserRole.ADMIN:
        query = query.where(Incident.created_by == user.id)
    investigation = session.scalar(query)
    if investigation is None:
        record_denied_resource_access(
            session,
            user=user,
            resource_type="investigation",
            resource_id=str(investigation_id),
            path=request.url.path,
        )
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return investigation


def _fail_if_orphaned(investigation: Investigation, request: Request) -> None:
    if investigation.status not in {InvestigationStatus.QUEUED, InvestigationStatus.RUNNING}:
        return
    runner: InvestigationRunner = request.app.state.investigation_runner
    if runner.is_active(investigation.id):
        return
    updated_at = investigation.updated_at
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    if datetime.now(UTC) - updated_at < timedelta(seconds=30):
        return
    runner.fail_orphaned(investigation.id)
