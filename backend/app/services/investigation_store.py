import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from threading import RLock

from sqlalchemy.orm import Session
from sqlalchemy.orm.session import sessionmaker

from app.agents.schemas import InvestigationReportOutput
from app.models.investigation import Investigation, InvestigationReport, InvestigationStatus


class InvestigationStore:
    def __init__(self, session_factory: Callable[[], Session] | sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._lock = RLock()

    def mark_running(self, investigation_id: uuid.UUID) -> None:
        with self._session() as session:
            investigation = self._get(session, investigation_id)
            if investigation.status != InvestigationStatus.QUEUED:
                raise ValueError("Investigation is no longer active.")
            investigation.status = InvestigationStatus.RUNNING
            investigation.error = None
            investigation.updated_at = datetime.now(UTC)
            session.commit()

    def update_stage(
        self,
        investigation_id: uuid.UUID,
        stage: str,
        stage_status: str,
        *,
        error: str | None = None,
    ) -> None:
        with self._lock, self._session() as session:
            investigation = self._get(session, investigation_id)
            if investigation.status not in {
                InvestigationStatus.QUEUED,
                InvestigationStatus.RUNNING,
            }:
                raise ValueError("Cannot update a terminal investigation.")
            statuses = dict(investigation.stage_status or {})
            previous = statuses.get(stage, "pending")
            if previous in {"completed", "failed", "skipped"} and previous != stage_status:
                raise ValueError("A terminal stage cannot transition to a different status.")
            statuses[stage] = stage_status
            investigation.stage_status = statuses
            investigation.updated_at = datetime.now(UTC)
            if stage_status == "running":
                investigation.status = InvestigationStatus.RUNNING
                investigation.current_stage = stage
            elif investigation.current_stage == stage:
                investigation.current_stage = None
            if error is not None:
                investigation.error = f"{stage}: {error}"
            session.commit()

    def persist_report(
        self,
        investigation_id: uuid.UUID,
        report: InvestigationReportOutput,
    ) -> None:
        with self._session() as session:
            investigation = self._get(session, investigation_id)
            saved = session.query(InvestigationReport).filter_by(
                investigation_id=investigation_id
            ).one_or_none()
            payload = report.model_dump(mode="json")
            if saved is None:
                session.add(
                    InvestigationReport(
                        investigation_id=investigation_id,
                        schema_version="2",
                        report=payload,
                    )
                )
            else:
                saved.report = payload
                saved.schema_version = "2"
            investigation.summary = report.incident_summary
            session.commit()

    def complete(
        self,
        investigation_id: uuid.UUID,
        status: InvestigationStatus,
        *,
        error: str | None = None,
    ) -> None:
        if status not in {
            InvestigationStatus.COMPLETED,
            InvestigationStatus.PARTIAL,
            InvestigationStatus.FAILED,
        }:
            raise ValueError("A terminal investigation status is required.")
        with self._session() as session:
            investigation = self._get(session, investigation_id)
            if investigation.status in {
                InvestigationStatus.COMPLETED,
                InvestigationStatus.PARTIAL,
                InvestigationStatus.FAILED,
            }:
                if investigation.status == status:
                    return
                raise ValueError("A terminal investigation cannot change status.")
            investigation.status = status
            investigation.current_stage = None
            investigation.completed_at = datetime.now(UTC)
            investigation.updated_at = datetime.now(UTC)
            investigation.error = error
            session.commit()

    def fail_orphaned(self, investigation_id: uuid.UUID) -> bool:
        with self._session() as session:
            investigation = self._get(session, investigation_id)
            if investigation.status not in {
                InvestigationStatus.QUEUED,
                InvestigationStatus.RUNNING,
            }:
                return False
            statuses = dict(investigation.stage_status or {})
            for stage, current in statuses.items():
                if current == "running":
                    statuses[stage] = "failed"
            investigation.stage_status = statuses
            investigation.status = InvestigationStatus.FAILED
            investigation.current_stage = None
            investigation.error = "worker_process_lost: execution did not survive the API process."
            investigation.completed_at = datetime.now(UTC)
            investigation.updated_at = datetime.now(UTC)
            session.commit()
            return True

    def _session(self) -> Session:
        return self._session_factory()

    @staticmethod
    def _get(session: Session, investigation_id: uuid.UUID) -> Investigation:
        investigation = session.get(Investigation, investigation_id)
        if investigation is None:
            raise LookupError("Investigation not found.")
        return investigation
