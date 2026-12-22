import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.agents.schemas import InvestigationReportOutput
from app.models.incident import IncidentSeverity
from app.models.investigation import InvestigationStatus


class InvestigationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    incident_id: uuid.UUID
    status: InvestigationStatus
    started_at: datetime
    completed_at: datetime | None
    summary: str | None
    current_stage: str | None
    stage_status: dict[str, str]
    error: str | None
    updated_at: datetime


class InvestigationListResponse(InvestigationRunResponse):
    incident_title: str
    severity: IncidentSeverity
    affected_service: str


class InvestigationDetailResponse(InvestigationListResponse):
    incident_description: str


class InvestigationStatusResponse(BaseModel):
    id: uuid.UUID
    status: InvestigationStatus
    current_stage: str | None
    stage_status: dict[str, str]
    error: str | None
    updated_at: datetime


class InvestigationReportResponse(BaseModel):
    id: uuid.UUID
    investigation_id: uuid.UUID
    schema_version: str
    created_at: datetime
    report: InvestigationReportOutput
