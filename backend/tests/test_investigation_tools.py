import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.agents.schemas import IncidentIntakeOutput
from app.core.config import PROJECT_ROOT
from app.database.base import Base
from app.models.audit_log import AuditLog
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.investigation_demo_record import InvestigationDemoRecord
from app.models.investigation import InvestigationStatus
from app.rag.retrieval import retrieve_knowledge
from app.schemas.knowledge import KnowledgeSearchResult
from app.tools.database import QueryRejected, ReadOnlyDatabaseTool
from app.tools.log_search import LogSearchRequest, LogSourceError, search_application_logs


@pytest.fixture
def database(tmp_path: Path):
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'investigation-tools.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield engine, factory
    engine.dispose()


def _incident(title: str = "Synthetic payment incident") -> Incident:
    return Incident(
        title=title,
        description="Synthetic incident used by investigation tool tests.",
        severity=IncidentSeverity.HIGH,
        status=IncidentStatus.OPEN,
        affected_service="payments-api",
    )


def test_log_search_filters_and_preserves_source_metadata() -> None:
    result = search_application_logs(
        LogSearchRequest(
            service="payments-api",
            severity="error",
            query="503",
            limit=10,
        ),
        log_directory=PROJECT_ROOT / "data" / "sample_logs",
    )

    assert result.total_matches == 2
    assert result.entries[0].service == "payments-api"
    assert result.entries[0].source_file == "payment-api.jsonl"
    assert result.entries[0].line_number in {2, 3}
    assert result.entries[0].attributes["synthetic"] is True
    assert result.parse_issues == []
    assert result.repeated_errors[0].count == 2
    assert result.patterns[0].pattern_type == "repeated_error"
    assert any(pattern.pattern_type == "retry_budget_exhausted" for pattern in result.patterns)


def test_log_search_surfaces_malformed_records(tmp_path: Path) -> None:
    (tmp_path / "records.jsonl").write_text(
        '{"timestamp":"2026-12-14T10:00:00Z","severity":"error",'
        '"service":"payments-api","message":"synthetic failure"}\n'
        '{"timestamp":"not-a-time","severity":"error","service":"payments-api",'
        '"message":"unreadable"}\n'
        '{not-json}\n',
        encoding="utf-8",
    )

    result = search_application_logs(LogSearchRequest(), log_directory=tmp_path)

    assert len(result.entries) == 1
    assert [(issue.line, issue.error) for issue in result.parse_issues] == [
        (2, "ValidationError"),
        (3, "JSONDecodeError"),
    ]


def test_log_search_rejects_naive_time_and_missing_source(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="include a timezone"):
        LogSearchRequest(start_time="2026-12-14T10:00:00")
    with pytest.raises(LogSourceError, match="unavailable"):
        search_application_logs(LogSearchRequest(), log_directory=tmp_path / "missing")


def test_database_query_is_read_only_audited_and_row_limited(database) -> None:
    engine, factory = database
    session = factory()
    session.add_all(
        [
            InvestigationDemoRecord(
                scenario_key=f"synthetic-{index}",
                service="payments-api",
                record_type="synthetic_observation",
                observed_at=datetime.now(UTC),
                details={"index": index},
            )
            for index in range(3)
        ]
    )
    session.commit()
    tool = ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=2)

    result = tool.execute(
        "SELECT id, service FROM investigation_demo_records "
        "WHERE service = :service ORDER BY created_at",
        {"service": "payments-api"},
    )

    assert len(result["rows"]) == 2
    assert result["columns"] == ["id", "service"]
    audit = session.scalar(
        select(AuditLog).where(AuditLog.action == "database.read_only_query")
    )
    assert audit is not None
    assert audit.details["outcome"] == "success"
    assert audit.details["row_count"] == 2
    assert audit.details["tables"] == ["investigation_demo_records"]
    assert len(audit.details["query_hash"]) == 64
    assert "severity" not in str(audit.details)
    session.close()


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM investigation_demo_records",
        "UPDATE investigation_demo_records SET service = 'closed'",
        "DROP TABLE investigation_demo_records",
        "ALTER TABLE investigation_demo_records ADD COLUMN leaked TEXT",
        "INSERT INTO investigation_demo_records (scenario_key) VALUES ('bad')",
        "SELECT * FROM investigation_demo_records; DELETE FROM investigation_demo_records",
        "SELECT * FROM sqlite_master",
        "SELECT pg_sleep(10) FROM investigation_demo_records",
        "SELECT id FROM investigation_demo_records FOR UPDATE",
        "SELECT id INTO temp_records FROM investigation_demo_records",
        "SELECT id FROM incidents",
        "SELECT id FROM private.investigation_demo_records",
    ],
)
def test_database_tool_rejects_mutation_and_unlisted_access(database, query: str) -> None:
    engine, factory = database
    tool = ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=2)

    with pytest.raises(QueryRejected):
        tool.execute(query, {})

    session = factory()
    audit = session.scalar(
        select(AuditLog)
        .where(
            AuditLog.action == "database.read_only_query",
            AuditLog.resource_type == "investigation_database",
        )
        .order_by(AuditLog.created_at.desc())
    )
    assert audit is not None
    assert audit.details["outcome"] == "rejected"
    session.close()


def test_database_query_times_out_and_invalid_parameters_are_rejected(database) -> None:
    engine, factory = database
    session = factory()
    session.add_all(
        [
            InvestigationDemoRecord(
                scenario_key=f"timeout-{index}",
                service="payments-api",
                record_type="synthetic_observation",
                observed_at=datetime.now(UTC),
                details={"index": index},
            )
            for index in range(250)
        ]
    )
    session.commit()
    tool = ReadOnlyDatabaseTool(engine, factory, timeout_seconds=0.001, max_rows=2)

    with pytest.raises(RuntimeError, match="exceeded its time limit"):
        tool.execute(
            "SELECT COUNT(*) AS id FROM investigation_demo_records AS left_side "
            "CROSS JOIN investigation_demo_records AS middle_side "
            "CROSS JOIN investigation_demo_records AS right_side",
            {},
        )
    with pytest.raises(QueryRejected, match="simple scalar"):
        tool.execute(
            "SELECT id FROM investigation_demo_records WHERE service = :service",
            {"severity": {"unexpected": "object"}},
        )
    session.close()


def test_shared_rag_retrieval_keeps_phase_four_document_citations(database) -> None:
    engine, factory = database
    session = factory()
    document_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    session.add(
        Document(
            id=document_id,
            original_filename="payment-api-troubleshooting.md",
            media_type="text/markdown",
            file_extension=".md",
            checksum="a" * 64,
            size_bytes=100,
            status=DocumentStatus.INDEXED,
            storage_path="/tmp/synthetic-runbook.md",
            embedding_model="synthetic-test-vector",
        )
    )
    session.flush()
    session.add(
        DocumentChunk(
            id=chunk_id,
            document_id=document_id,
            chunk_index=0,
            text="For payment gateway 503 errors, bound retries and preserve idempotency.",
            page_number=2,
            section="Gateway timeouts",
            source_metadata={"synthetic": True},
        )
    )
    session.commit()

    class TestEmbeddings:
        def embed(self, texts: list[str]) -> list[list[float]]:
            assert texts == ["payment API gateway failures"]
            return [[0.25, 0.75]]

    class TestVectors:
        def query(self, embedding, *, top_k: int, document_id: str | None = None):
            assert embedding == [0.25, 0.75]
            assert top_k == 4
            assert document_id is None
            return [{
                "id": str(chunk_id),
                "score": 0.91,
                "metadata": {"document_id": str(document_id)},
            }]

    result = retrieve_knowledge(
        "payment API gateway failures",
        session,
        top_k=4,
        embeddings=TestEmbeddings(),
        vectors=TestVectors(),
    )

    assert result == [
        KnowledgeSearchResult(
            chunk_id=chunk_id,
            document_id=document_id,
            document_name="payment-api-troubleshooting.md",
            text="For payment gateway 503 errors, bound retries and preserve idempotency.",
            page_number=2,
            section="Gateway timeouts",
            score=0.91,
        )
    ]
    session.close()
