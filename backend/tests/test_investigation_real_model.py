import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.agents.llm import LLMTimeout, LLMUnavailable, OllamaService
from app.agents.workflow import execute_investigation
from app.core.config import PROJECT_ROOT, get_settings
from app.database.base import Base
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.investigation import Investigation, InvestigationStatus
from app.models.investigation_demo_record import InvestigationDemoRecord
from app.rag.embeddings import EmbeddingService
from app.rag.retrieval import retrieve_knowledge
from app.rag.vector_store import ChromaVectorStore
from app.tools.database import ReadOnlyDatabaseTool


@pytest.mark.integration
def test_real_qwen_investigates_payment_logs_runbook_and_database(
    tmp_path: Path,
) -> None:
    settings = get_settings()
    llm = OllamaService(
        base_url=settings.ollama_base_url,
        model="qwen2.5:3b",
        timeout_seconds=180,
        connect_timeout_seconds=settings.ollama_connect_timeout_seconds,
        num_ctx=4096,
        keep_alive="2m",
        max_prompt_chars=settings.ollama_max_prompt_chars,
    )
    try:
        available = llm.validate_connection()
    except (LLMTimeout, LLMUnavailable) as error:
        pytest.skip(f"Local Ollama server is not available: {type(error).__name__}")
    if not available["available"]:
        pytest.skip("qwen2.5:3b is not installed in the local Ollama server.")

    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'real-investigation.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    document_path = PROJECT_ROOT / "docs" / "synthetic" / "payment-api-troubleshooting.md"
    document_text = document_path.read_text(encoding="utf-8")
    incident_id = uuid.uuid4()
    investigation_id = uuid.uuid4()
    document_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    session = factory()
    try:
        session.add(
            Incident(
                id=incident_id,
                title="Payment API gateway 503 failures",
                description=(
                    "The payments-api has repeated gateway HTTP 503 responses after its "
                    "bounded retry budget. Synthetic correlation id SYNTH-PAY-001."
                ),
                severity=IncidentSeverity.HIGH,
                status=IncidentStatus.OPEN,
                affected_service="payments-api",
            )
        )
        session.add(
            Investigation(
                id=investigation_id,
                incident_id=incident_id,
                status=InvestigationStatus.QUEUED,
            )
        )
        session.add(
            Document(
                id=document_id,
                original_filename=document_path.name,
                media_type="text/markdown",
                file_extension=".md",
                checksum=hashlib.sha256(document_text.encode("utf-8")).hexdigest(),
                size_bytes=len(document_text.encode("utf-8")),
                status=DocumentStatus.INDEXED,
                storage_path=str(document_path),
                embedding_model=settings.embedding_model,
            )
        )
        session.flush()
        session.add(
            DocumentChunk(
                id=chunk_id,
                document_id=document_id,
                chunk_index=0,
                text=document_text,
                section="Payment API Troubleshooting",
                source_metadata={"synthetic": True},
            )
        )
        session.add(
            InvestigationDemoRecord(
                scenario_key="payment-api-failure",
                service="payments-api",
                record_type="gateway_health",
                observed_at=datetime(2026, 12, 14, 9, 53, tzinfo=UTC),
                details={
                    "gateway_status": 503,
                    "retry_attempts": 4,
                    "synthetic": True,
                },
            )
        )
        session.commit()
    finally:
        session.close()

    embeddings = EmbeddingService(
        settings.embedding_model,
        dimension=settings.embedding_dimension,
        batch_size=settings.embedding_batch_size,
    )
    vectors = ChromaVectorStore(
        persist_directory=tmp_path / "chroma",
        collection_name=f"real-investigation-{uuid.uuid4().hex[:12]}",
        embedding_model=settings.embedding_model,
        embedding_dimension=settings.embedding_dimension,
    )
    vectors.upsert(
        [str(chunk_id)],
        [document_text],
        embeddings.embed([document_text]),
        [{"document_id": str(document_id), "section": "Payment API Troubleshooting"}],
    )

    def search_documents(
        query: str,
        db_session: Session,
        *,
        top_k: int,
    ) -> list[Any]:
        return retrieve_knowledge(
            query,
            db_session,
            top_k=top_k,
            embeddings=embeddings,
            vectors=vectors,
        )

    try:
        result = execute_investigation(
            investigation_id,
            factory,
            llm=llm,
            database_tool=ReadOnlyDatabaseTool(
                engine,
                factory,
                timeout_seconds=5,
                max_rows=20,
            ),
            knowledge_search=search_documents,
            log_directory=PROJECT_ROOT / "data" / "sample_logs",
        )
        report = result["report"]
        evidence = report["evidence_collected"]
        evidence_ids = {item["id"] for item in evidence}
        print(
            json.dumps(
                {
                    "scenario": "synthetic payment API failure",
                    "category": report["incident_category"],
                    "severity": report["severity"],
                    "probable_root_cause": report["probable_root_cause"],
                    "confidence": report["confidence"],
                    "evidence_sources": sorted({item["source_type"] for item in evidence}),
                    "evidence_count": len(evidence),
                    "root_cause_evidence_ids": report["root_cause_evidence_ids"],
                    "log_findings": report["log_findings"],
                    "final_status": report["final_status"],
                },
                indent=2,
            )
        )
        assert report["incident_category"] == "payments"
        assert {item["source_type"] for item in evidence} == {
            "log",
            "document",
            "database",
        }
        assert report["final_status"] == "completed"
        assert set(report["root_cause_evidence_ids"]).issubset(evidence_ids)
        assert all(
            set(finding["evidence_ids"]).issubset(evidence_ids)
            for finding in [*report["confirmed_facts"], *report["hypotheses"]]
        )
        assert not any(
            "upstream" in finding["description"].casefold()
            for finding in report["hypotheses"]
        )
        assert all(
            finding["verification_status"] == "unverified"
            for finding in report["unverified_hypotheses"]
        )
    finally:
        engine.dispose()
