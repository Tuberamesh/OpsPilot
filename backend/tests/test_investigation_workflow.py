import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.agents.llm import LLMUnavailable
from app.agents.schemas import (
    IncidentIntakeOutput,
    InvestigationReportOutput,
    RootCauseOutput,
)
from app.agents.workflow import _service_domain_category, execute_investigation
from app.core.config import PROJECT_ROOT
from app.database.base import Base
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.investigation import (
    Investigation,
    InvestigationReport,
    InvestigationStatus,
)
from app.models.investigation_demo_record import InvestigationDemoRecord
from app.rag.retrieval import retrieve_knowledge
from app.services.investigation_store import InvestigationStore
from app.tools.database import ReadOnlyDatabaseTool

SCENARIOS = [
    {
        "title": "Payment API failure",
        "service": "payments-api",
        "key": "payment-api-failure",
        "category": "payments",
        "document": "payment-api-troubleshooting.md",
        "log_marker": "503",
    },
    {
        "title": "Database connection exhaustion",
        "service": "orders-api",
        "key": "database-connection-exhaustion",
        "category": "database",
        "document": "database-connection-management.md",
        "log_marker": "pool is exhausted",
    },
    {
        "title": "Authentication failure",
        "service": "auth-service",
        "key": "authentication-failure",
        "category": "authentication",
        "document": "authentication-errors.md",
        "log_marker": "issuer",
    },
    {
        "title": "Slow API response",
        "service": "catalog-api",
        "key": "slow-api-response",
        "category": "performance",
        "document": "api-performance-troubleshooting.md",
        "log_marker": "latency",
    },
    {
        "title": "Failed background job",
        "service": "notification-worker",
        "key": "failed-background-job",
        "category": "background_job",
        "document": "background-job-failures.md",
        "log_marker": "dead-letter",
    },
]


@pytest.mark.parametrize(
    ("service", "expected"),
    [
        ("payments-api", "payments"),
        ("auth-service", "authentication"),
        ("catalog-api", None),
    ],
)
def test_explicit_service_domain_provides_category_guardrail(
    service: str,
    expected: str | None,
) -> None:
    assert _service_domain_category(service) == expected


class EvidenceDrivenLLM:
    def __init__(
        self,
        *,
        fail_root_cause: bool = False,
        no_root_cause: bool = False,
        unsupported_upstream_hypothesis: bool = False,
        retry_intake_once: bool = False,
    ) -> None:
        self.fail_root_cause = fail_root_cause
        self.no_root_cause = no_root_cause
        self.unsupported_upstream_hypothesis = unsupported_upstream_hypothesis
        self.retry_intake_once = retry_intake_once
        self.intake_calls = 0

    def generate_structured(self, *, system_prompt, user_prompt, output_model):
        payload = json.loads(user_prompt)
        if output_model is IncidentIntakeOutput:
            self.intake_calls += 1
            if self.retry_intake_once and self.intake_calls == 1:
                raise LLMUnavailable("synthetic model unavailable")
            title = payload["title"]
            scenario = next(item for item in SCENARIOS if item["title"] == title)
            return IncidentIntakeOutput(
                summary=f"{title} needs investigation using its captured service evidence.",
                category=scenario["category"],
                severity="high",
                affected_services=[payload["affected_service"]],
                keywords=[payload["affected_service"], scenario["log_marker"]],
                investigation_plan=["Compare logs, technical guidance, and database evidence."],
            )
        if self.fail_root_cause:
            raise RuntimeError("synthetic model failure")
        evidence = payload["evidence"]
        log_item = next(item for item in evidence if item["source_type"] == "log")
        if self.no_root_cause:
            return RootCauseOutput(
                probable_root_cause=None,
                root_cause_evidence_ids=[log_item["id"]],
                confidence="high",
                confirmed_facts=[
                    {
                        "description": log_item["content"][:400],
                        "evidence_ids": [log_item["id"]],
                    }
                ],
                hypotheses=(
                    [
                        {
                            "description": (
                                "The upstream services are unhealthy and causing the "
                                "payments-api to fail."
                            ),
                            "evidence_ids": [
                                item["id"]
                                for item in evidence
                                if item["source_type"] == "database"
                            ][:1],
                            "inference": (
                                "Payment failures may be associated with an upstream outage."
                            ),
                        }
                    ]
                    if self.unsupported_upstream_hypothesis
                    else []
                ),
                missing_information=["The source evidence does not establish a cause."],
                recommended_actions=[],
            )
        return RootCauseOutput(
            probable_root_cause=log_item["content"][:500],
            root_cause_evidence_ids=[log_item["id"]],
            confidence="medium",
            confirmed_facts=[
                {
                    "description": log_item["content"][:400],
                    "evidence_ids": [log_item["id"]],
                }
            ],
            hypotheses=[],
            missing_information=[],
            recommended_actions=["Review the source runbook and verify the service condition."],
        )


class ScenarioEmbeddings:
    def __init__(self, scenario_index: int) -> None:
        self.scenario_index = scenario_index

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(self.scenario_index)] for _ in texts]


class ScenarioVectorStore:
    def __init__(self, chunk_ids: list[uuid.UUID]) -> None:
        self.chunk_ids = chunk_ids

    def query(self, embedding, *, top_k: int, document_id: str | None = None):
        index = int(embedding[0]) - 1
        return [
            {
                "id": str(self.chunk_ids[index]),
                "score": 0.9,
                "metadata": {},
            }
        ]


@pytest.fixture
def investigation_database(tmp_path: Path):
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'workflow.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    identifiers: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = []
    session = factory()
    try:
        for index, scenario in enumerate(SCENARIOS, start=1):
            incident = Incident(
                title=scenario["title"],
                description=f"Synthetic incident evidence: {scenario['log_marker']} for {scenario['service']}.",
                severity=IncidentSeverity.HIGH,
                status=IncidentStatus.OPEN,
                affected_service=scenario["service"],
            )
            session.add(incident)
            session.flush()
            investigation = Investigation(
                incident_id=incident.id,
                status=InvestigationStatus.QUEUED,
            )
            session.add(investigation)
            document_path = PROJECT_ROOT / "docs" / "synthetic" / scenario["document"]
            document = Document(
                original_filename=scenario["document"],
                media_type="text/markdown",
                file_extension=".md",
                checksum=f"{index:064x}",
                size_bytes=document_path.stat().st_size,
                status=DocumentStatus.INDEXED,
                storage_path=str(document_path),
                embedding_model="synthetic-test-vector",
            )
            session.add(document)
            session.flush()
            chunk = DocumentChunk(
                document_id=document.id,
                chunk_index=0,
                text=document_path.read_text(encoding="utf-8"),
                page_number=None,
                section=scenario["title"],
                source_metadata={"synthetic": True},
            )
            session.add(chunk)
            session.add(
                InvestigationDemoRecord(
                    scenario_key=scenario["key"],
                    service=scenario["service"],
                    record_type="synthetic_observation",
                    observed_at=incident.created_at,
                    details={"symptom": scenario["log_marker"], "synthetic": True},
                )
            )
            session.flush()
            identifiers.append((incident.id, investigation.id, chunk.id))
        session.commit()
    finally:
        session.close()
    yield engine, factory, identifiers
    engine.dispose()


def _knowledge_search(chunk_ids: list[uuid.UUID]):
    def search(
        query: str,
        session,
        *,
        top_k: int,
        owner_id: uuid.UUID | None = None,
    ):
        scenario_index = next(
            index
            for index, scenario in enumerate(SCENARIOS, start=1)
            if scenario["title"].casefold() in query.casefold()
        )
        return retrieve_knowledge(
            query,
            session,
            top_k=top_k,
            owner_id=owner_id,
            embeddings=ScenarioEmbeddings(scenario_index),
            vectors=ScenarioVectorStore(chunk_ids),
        )

    return search


@pytest.mark.parametrize("scenario_index", range(len(SCENARIOS)))
def test_full_synthetic_investigation_correlates_real_sources(
    investigation_database,
    scenario_index: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, factory, identifiers = investigation_database
    incident_id, investigation_id, _chunk_id = identifiers[scenario_index]
    chunk_ids = [item[2] for item in identifiers]
    db_tool = ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10)

    result = execute_investigation(
        investigation_id,
        factory,
        llm=EvidenceDrivenLLM(),
        database_tool=db_tool,
        knowledge_search=_knowledge_search(chunk_ids),
        log_directory=PROJECT_ROOT / "data" / "sample_logs",
    )

    report = result["report"]
    sources = {item["source_type"] for item in report["evidence_collected"]}
    assert report["final_status"] == "completed"
    assert sources == {"log", "document", "database"}
    assert report["probable_root_cause"] is None
    assert report["root_cause_evidence_ids"] == []
    assert report["confidence"] == "none"
    assert report["log_findings"]
    evidence_by_id = {item["id"]: item for item in report["evidence_collected"]}
    for finding in report["log_findings"]:
        assert finding["finding_id"]
        assert finding["source_type"] == "log"
        assert finding["classification"] == "confirmed"
        assert finding["verification_status"] == "verified"
        assert finding["evidence_ids"]
        assert all(identifier in evidence_by_id for identifier in finding["evidence_ids"])
        assert all(
            source["excerpt"] == evidence_by_id[source["evidence_id"]]["content"]
            for source in finding["supporting_sources"]
        )
    assert report["investigation_steps"]
    assert all(step["duration_ms"] is not None for step in report["investigation_steps"])
    assert str(investigation_id) in caplog.text
    assert '"node_name": "knowledge_retrieval"' in caplog.text
    assert '"execution_duration_ms":' in caplog.text

    session = factory()
    investigation = session.get(Investigation, investigation_id)
    saved_report = session.scalar(
        select(InvestigationReport).where(
            InvestigationReport.investigation_id == investigation_id
        )
    )
    assert investigation is not None
    assert investigation.status == InvestigationStatus.COMPLETED
    assert investigation.stage_status["log_analysis"] == "completed"
    assert saved_report is not None
    assert saved_report.report["evidence_collected"]
    assert saved_report.report["investigation_steps"][0]["duration_ms"] >= 0
    InvestigationStore(factory).persist_report(
        investigation_id,
        InvestigationReportOutput.model_validate(report),
    )
    saved_reports = session.scalars(
        select(InvestigationReport).where(
            InvestigationReport.investigation_id == investigation_id
        )
    ).all()
    assert len(saved_reports) == 1
    session.close()


def test_failed_model_stage_persists_partial_report(investigation_database) -> None:
    engine, factory, identifiers = investigation_database
    _incident_id, investigation_id, _chunk_id = identifiers[0]
    chunk_ids = [item[2] for item in identifiers]

    result = execute_investigation(
        investigation_id,
        factory,
        llm=EvidenceDrivenLLM(fail_root_cause=True),
        database_tool=ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10),
        knowledge_search=_knowledge_search(chunk_ids),
        log_directory=PROJECT_ROOT / "data" / "sample_logs",
    )

    assert result["report"]["final_status"] == "partial"
    assert result["stage_status"]["root_cause_analysis"] == "failed"
    assert result["report"]["unresolved_questions"]
    session = factory()
    investigation = session.get(Investigation, investigation_id)
    assert investigation.status == InvestigationStatus.PARTIAL
    assert investigation.error == "root_cause_analysis: RuntimeError"
    session.close()


def test_missing_root_cause_is_reported_with_no_confidence(
    investigation_database,
) -> None:
    engine, factory, identifiers = investigation_database
    _incident_id, investigation_id, _chunk_id = identifiers[0]
    chunk_ids = [item[2] for item in identifiers]

    result = execute_investigation(
        investigation_id,
        factory,
        llm=EvidenceDrivenLLM(no_root_cause=True),
        database_tool=ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10),
        knowledge_search=_knowledge_search(chunk_ids),
        log_directory=PROJECT_ROOT / "data" / "sample_logs",
    )

    report = result["report"]
    assert report["final_status"] == "completed"
    assert report["probable_root_cause"] is None
    assert report["root_cause_evidence_ids"] == []
    assert report["confidence"] == "none"
    assert report["confirmed_facts"]


def test_unrelated_database_citation_cannot_support_upstream_hypothesis(
    investigation_database,
) -> None:
    engine, factory, identifiers = investigation_database
    _incident_id, investigation_id, _chunk_id = identifiers[0]
    chunk_ids = [item[2] for item in identifiers]

    result = execute_investigation(
        investigation_id,
        factory,
        llm=EvidenceDrivenLLM(
            no_root_cause=True,
            unsupported_upstream_hypothesis=True,
        ),
        database_tool=ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10),
        knowledge_search=_knowledge_search(chunk_ids),
        log_directory=PROJECT_ROOT / "data" / "sample_logs",
    )

    report = result["report"]
    assert report["probable_root_cause"] is None
    assert report["root_cause_evidence_ids"] == []
    assert report["hypotheses"] == []
    assert len(report["unverified_hypotheses"]) == 1
    assert report["unverified_hypotheses"][0]["classification"] == "unverified_hypothesis"
    assert report["unverified_hypotheses"][0]["supporting_sources"] == []


def test_transient_model_failure_is_retried_once_and_recorded(investigation_database) -> None:
    engine, factory, identifiers = investigation_database
    _incident_id, investigation_id, _chunk_id = identifiers[0]
    chunk_ids = [item[2] for item in identifiers]
    llm = EvidenceDrivenLLM(retry_intake_once=True, no_root_cause=True)

    result = execute_investigation(
        investigation_id,
        factory,
        llm=llm,
        database_tool=ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10),
        knowledge_search=_knowledge_search(chunk_ids),
        log_directory=PROJECT_ROOT / "data" / "sample_logs",
    )

    intake_step = next(
        step for step in result["report"]["investigation_steps"]
        if step["stage"] == "incident_intake"
    )
    assert llm.intake_calls == 2
    assert intake_step["retry_count"] == 1


def test_node_timeout_fails_run_and_cannot_be_overwritten_by_late_node(
    investigation_database,
) -> None:
    import time

    engine, factory, identifiers = investigation_database
    _incident_id, investigation_id, _chunk_id = identifiers[0]

    class SlowIntakeLLM(EvidenceDrivenLLM):
        def generate_structured(self, *, system_prompt, user_prompt, output_model):
            if output_model is IncidentIntakeOutput:
                time.sleep(0.15)
            return super().generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                output_model=output_model,
            )

    with pytest.raises(Exception, match="timeout"):
        execute_investigation(
            investigation_id,
            factory,
            llm=SlowIntakeLLM(),
            database_tool=ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10),
            knowledge_search=lambda *_args, **_kwargs: [],
            log_directory=PROJECT_ROOT / "data" / "sample_logs",
            node_timeout_seconds=0.03,
        )
    time.sleep(0.2)
    session = factory()
    investigation = session.get(Investigation, investigation_id)
    assert investigation is not None
    assert investigation.status == InvestigationStatus.FAILED
    assert investigation.stage_status["incident_intake"] == "failed"
    session.close()


def test_no_source_evidence_produces_explicit_partial_report(
    investigation_database,
    tmp_path: Path,
) -> None:
    engine, factory, identifiers = investigation_database
    _incident_id, investigation_id, _chunk_id = identifiers[0]
    empty_logs = tmp_path / "empty-logs"
    empty_logs.mkdir()
    session = factory()
    session.query(InvestigationDemoRecord).filter_by(service="payments-api").delete()
    session.commit()
    session.close()

    def no_documents(_query, _session, *, top_k):
        return []

    result = execute_investigation(
        investigation_id,
        factory,
        llm=EvidenceDrivenLLM(),
        database_tool=ReadOnlyDatabaseTool(engine, factory, timeout_seconds=2, max_rows=10),
        knowledge_search=no_documents,
        log_directory=empty_logs,
    )

    report = result["report"]
    assert report["final_status"] == "partial"
    assert report["evidence_collected"] == []
    assert report["probable_root_cause"] is None
    assert result["stage_status"]["root_cause_analysis"] == "skipped"
