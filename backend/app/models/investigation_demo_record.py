import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, JSON, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class InvestigationDemoRecord(Base):
    __tablename__ = "investigation_demo_records"
    __table_args__ = (
        UniqueConstraint(
            "scenario_key",
            "service",
            "record_type",
            name="uq_investigation_demo_scenario_service_type",
        ),
        Index("ix_investigation_demo_service_observed", "service", "observed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    scenario_key: Mapped[str] = mapped_column(String(80), nullable=False)
    service: Mapped[str] = mapped_column(String(120), nullable=False)
    record_type: Mapped[str] = mapped_column(String(80), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )
