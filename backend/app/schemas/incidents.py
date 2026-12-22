import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.incident import IncidentSeverity, IncidentStatus
from app.models.investigation import InvestigationStatus


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=20_000)
    severity: IncidentSeverity = IncidentSeverity.MEDIUM
    status: IncidentStatus = IncidentStatus.OPEN
    affected_service: str = Field(min_length=1, max_length=120)

    @field_validator("title", "description", "affected_service", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class IncidentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=20_000)
    severity: IncidentSeverity | None = None
    status: IncidentStatus | None = None
    affected_service: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("title", "description", "affected_service", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class IncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str
    severity: IncidentSeverity
    status: IncidentStatus
    affected_service: str
    created_at: datetime
    updated_at: datetime


class IncidentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    severity: IncidentSeverity
    status: IncidentStatus
    affected_service: str
    created_at: datetime
    updated_at: datetime


class InvestigationResponse(BaseModel):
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


class InvestigationListItem(InvestigationResponse):
    incident_title: str
    severity: IncidentSeverity
    affected_service: str


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    actor_id: uuid.UUID | None
    resource_type: str
    resource_id: str
    outcome: str
    details: dict[str, object]
    created_at: datetime


class IncidentDetailResponse(IncidentResponse):
    investigations: list[InvestigationResponse]
    audit_logs: list[AuditLogResponse]


class PaginatedIncidents(BaseModel):
    items: list[IncidentListItem]
    total: int
    page: int
    page_size: int
    pages: int


class PaginatedInvestigations(BaseModel):
    items: list[InvestigationListItem]
    total: int
    page: int
    page_size: int
    pages: int


class DashboardSummary(BaseModel):
    total_incidents: int
    open_incidents: int
    critical_incidents: int
    resolved_incidents: int
    severity_distribution: dict[IncidentSeverity, int]
    recent_incidents: list[IncidentListItem]


class DashboardActivityItem(BaseModel):
    id: uuid.UUID
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, object]
    created_at: datetime
    incident_title: str | None
    severity: IncidentSeverity | None


class DashboardActivity(BaseModel):
    items: list[DashboardActivityItem]
