import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.database.connection import get_session_factory
from app.models.investigation_demo_record import InvestigationDemoRecord

DEMO_NAMESPACE = uuid.UUID("8030132d-05d4-44cb-8645-03f09307a2bd")
SEED_DATA = [
    {
        "scenario_key": "payment-api-failure",
        "service": "payments-api",
        "record_type": "gateway_health",
        "details": {
            "gateway_status": 503,
            "retry_attempts": 4,
            "idempotency_key_reused": True,
            "correlation_id": "SYNTH-PAY-001",
            "synthetic": True,
        },
    },
    {
        "scenario_key": "database-connection-exhaustion",
        "service": "orders-api",
        "record_type": "connection_pool",
        "details": {
            "active_connections": 20,
            "idle_connections": 0,
            "waiting_requests": 18,
            "pool_limit": 20,
            "synthetic": True,
        },
    },
    {
        "scenario_key": "authentication-failure",
        "service": "auth-service",
        "record_type": "token_validation",
        "details": {
            "error_codes": ["invalid_audience", "invalid_issuer"],
            "configuration_version": "demo-3",
            "synthetic": True,
        },
    },
    {
        "scenario_key": "slow-api-response",
        "service": "catalog-api",
        "record_type": "latency_metrics",
        "details": {
            "p95_ms": 2780,
            "cpu_percent": 42,
            "pool_wait_ms": 970,
            "synthetic": True,
        },
    },
    {
        "scenario_key": "failed-background-job",
        "service": "notification-worker",
        "record_type": "job_retry_state",
        "details": {
            "job_type": "email-notification",
            "attempt": 5,
            "max_attempts": 5,
            "dead_lettered": True,
            "synthetic": True,
        },
    },
]


def main() -> None:
    session = get_session_factory()()
    try:
        for item in SEED_DATA:
            record = session.scalar(
                select(InvestigationDemoRecord).where(
                    InvestigationDemoRecord.scenario_key == item["scenario_key"],
                    InvestigationDemoRecord.service == item["service"],
                    InvestigationDemoRecord.record_type == item["record_type"],
                )
            )
            values = {
                **item,
                "observed_at": datetime(2026, 12, 14, 11, 0, tzinfo=UTC),
            }
            if record is None:
                session.add(
                    InvestigationDemoRecord(
                        id=uuid.uuid5(
                            DEMO_NAMESPACE,
                            f"{item['scenario_key']}:{item['service']}:{item['record_type']}",
                        ),
                        **values,
                    )
                )
            else:
                record.details = item["details"]
                record.observed_at = values["observed_at"]
        session.commit()
        print(f"Seeded {len(SEED_DATA)} synthetic investigation records.")
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
