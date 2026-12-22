from datetime import datetime
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

IncidentCategory = Literal[
    "payments",
    "database",
    "authentication",
    "performance",
    "background_job",
    "other",
]
ConfidenceLevel = Literal["high", "medium", "low", "none"]


class IncidentIntakeOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=10, max_length=500)
    category: IncidentCategory
    severity: Literal["low", "medium", "high", "critical"]
    affected_services: list[str] = Field(min_length=1, max_length=5)
    keywords: list[str] = Field(max_length=15)
    investigation_plan: list[str] = Field(min_length=1, max_length=8)


class EvidenceFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=5, max_length=500)
    evidence_ids: list[str] = Field(max_length=10)
    inference: str | None = Field(default=None, max_length=500)


class RootCauseOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    probable_root_cause: str | None = Field(default=None, max_length=1000)
    root_cause_evidence_ids: list[str] = Field(max_length=10)
    confidence: ConfidenceLevel
    confirmed_facts: list[EvidenceFinding] = Field(max_length=10)
    hypotheses: list[EvidenceFinding] = Field(max_length=5)
    missing_information: list[str] = Field(max_length=10)
    recommended_actions: list[str] = Field(max_length=10)


class InvestigationStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: str
    status: Literal["completed", "failed", "skipped"]
    details: str
    duration_ms: int | None = Field(default=None, ge=0)
    retry_count: int = Field(default=0, ge=0)
    error_category: str | None = None
    model_identifier: str | None = None
    evidence_count: int = Field(default=0, ge=0)
    retrieved_chunk_ids: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    completed_at: datetime | None = None


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    source_type: Literal["log", "document", "database"]
    source_name: str
    content: str
    page_number: int | None = None
    section: str | None = None
    score: float | None = None
    observed_at: str | None = None


class SupportingSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    source_type: Literal["log", "document", "database"]
    source_identifier: str
    excerpt: str


class ReportFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    description: str
    evidence_ids: list[str] = Field(default_factory=list)
    source_type: Literal["log", "document", "database", "mixed", "unknown"] = "unknown"
    source_types: list[Literal["log", "document", "database"]] = Field(default_factory=list)
    supporting_sources: list[SupportingSource] = Field(default_factory=list)
    classification: Literal[
        "confirmed",
        "supported_hypothesis",
        "unverified_hypothesis",
        "unknown",
    ]
    confidence: ConfidenceLevel
    verification_status: Literal["verified", "supported", "unverified", "unknown"]
    inference: str | None = None
    contradictory_evidence_ids: list[str] = Field(default_factory=list)
    rejection_reason: str | None = None

    @model_validator(mode="before")
    @classmethod
    def mark_legacy_finding_unverified(cls, value: object) -> object:
        if not isinstance(value, dict) or "finding_id" in value:
            return value
        description = str(value.get("description", "Legacy finding"))
        evidence_ids = value.get("evidence_ids", [])
        identifier = str(
            uuid5(
                NAMESPACE_URL,
                f"opspilot:legacy-finding:{description}:{evidence_ids}",
            )
        )
        return {
            **value,
            "finding_id": identifier,
            "source_type": "unknown",
            "source_types": [],
            "supporting_sources": [],
            "classification": "unverified_hypothesis",
            "confidence": "none",
            "verification_status": "unverified",
            "inference": None,
            "contradictory_evidence_ids": [],
            "rejection_reason": (
                "This legacy report predates deterministic evidence validation."
            ),
        }


class LogAnalysisFinding(ReportFinding):
    model_config = ConfigDict(extra="forbid")

    pattern_type: Literal[
        "repeated_error",
        "retry_budget_exhausted",
        "connection_pool_saturation",
        "authentication_rejection",
        "high_latency",
    ]


class InvestigationReportOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_summary: str
    incident_category: IncidentCategory | Literal["unclassified"]
    severity: Literal["low", "medium", "high", "critical"]
    affected_service: str
    investigation_steps: list[InvestigationStep]
    log_findings: list[LogAnalysisFinding]
    evidence_collected: list[EvidenceReference]
    confirmed_facts: list[ReportFinding]
    probable_root_cause: str | None
    root_cause_evidence_ids: list[str]
    root_cause_finding: ReportFinding | None = None
    hypotheses: list[ReportFinding]
    unverified_hypotheses: list[ReportFinding] = Field(default_factory=list)
    unknown_information: list[ReportFinding] = Field(default_factory=list)
    contradictory_evidence_ids: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel
    recommended_actions: list[str]
    unresolved_questions: list[str]
    final_status: Literal["completed", "partial"]

    @model_validator(mode="before")
    @classmethod
    def withhold_legacy_root_cause(cls, value: object) -> object:
        if not isinstance(value, dict) or "root_cause_finding" in value:
            return value
        probable_root_cause = value.get("probable_root_cause")
        if not probable_root_cause:
            return value
        legacy_finding = ReportFinding(
            finding_id=str(
                uuid5(
                    NAMESPACE_URL,
                    f"opspilot:legacy-root-cause:{probable_root_cause}",
                )
            ),
            description=str(probable_root_cause),
            evidence_ids=list(value.get("root_cause_evidence_ids", [])),
            source_type="unknown",
            classification="unverified_hypothesis",
            confidence="none",
            verification_status="unverified",
            rejection_reason=(
                "This legacy root cause has not passed deterministic evidence validation."
            ),
        ).model_dump(mode="json")
        return {
            **value,
            "probable_root_cause": None,
            "root_cause_evidence_ids": [],
            "root_cause_finding": None,
            "unverified_hypotheses": [
                *value.get("unverified_hypotheses", []),
                legacy_finding,
            ],
            "confidence": "none",
            "unknown_information": [
                *value.get("unknown_information", []),
                {
                    "description": (
                        "A legacy root-cause claim is withheld pending evidence revalidation."
                    ),
                    "classification": "unknown",
                    "confidence": "none",
                    "verification_status": "unknown",
                },
            ],
        }

    @model_validator(mode="after")
    def segregate_unverified_legacy_findings(self) -> "InvestigationReportOutput":
        legacy_findings = [
            item
            for item in [*self.confirmed_facts, *self.hypotheses]
            if item.classification == "unverified_hypothesis"
        ]
        if legacy_findings:
            self.confirmed_facts = [
                item for item in self.confirmed_facts
                if item.classification == "confirmed"
            ]
            self.hypotheses = [
                item for item in self.hypotheses
                if item.classification == "supported_hypothesis"
            ]
            known_ids = {item.finding_id for item in self.unverified_hypotheses}
            self.unverified_hypotheses.extend(
                item for item in legacy_findings if item.finding_id not in known_ids
            )
        return self
