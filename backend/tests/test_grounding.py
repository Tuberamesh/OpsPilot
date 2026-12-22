import uuid

from app.agents.grounding import validate_root_cause_output
from app.agents.schemas import InvestigationReportOutput, RootCauseOutput


INVESTIGATION_ID = uuid.UUID("405d22fd-b2cd-4a2d-b547-68ca4ccf190a")


def _evidence(evidence_id: str, content: str, source_type: str = "database") -> dict[str, str]:
    return {
        "id": evidence_id,
        "source_type": source_type,
        "source_name": "synthetic-record",
        "content": content,
    }


def test_phase_five_upstream_hypothesis_is_withheld_after_cause_abstention() -> None:
    record = _evidence(
        "database:row-1",
        '{"service":"payments-api","gateway_status":503,"retry_attempts":4}',
    )
    output = RootCauseOutput(
        probable_root_cause=None,
        root_cause_evidence_ids=[],
        confidence="none",
        confirmed_facts=[],
        hypotheses=[
            {
                "description": (
                    "The upstream services are unhealthy and causing the payments-api to fail."
                ),
                "evidence_ids": ["database:row-1"],
                "inference": "The payment failures may be associated with an upstream outage.",
            }
        ],
        missing_information=["Upstream service health was not observed."],
        recommended_actions=[],
    )

    report = validate_root_cause_output(output, [record], INVESTIGATION_ID)

    assert report["probable_root_cause"] is None
    assert report["root_cause_evidence_ids"] == []
    assert report["hypotheses"] == []
    rejected = report["unverified_hypotheses"]
    assert len(rejected) == 1
    assert rejected[0].classification == "unverified_hypothesis"
    assert rejected[0].verification_status == "unverified"
    assert rejected[0].supporting_sources == []
    assert rejected[0].finding_id
    assert rejected[0].rejection_reason
    assert any("withheld" in question for question in report["missing_information"])


def test_causal_root_cause_requires_cited_direct_causal_record() -> None:
    evidence = _evidence(
        "log:entry-1",
        "orders-api connection timeout was caused by an exhausted database pool.",
        "log",
    )
    output = RootCauseOutput(
        probable_root_cause=(
            "The orders-api connection timeout was caused by an exhausted database pool."
        ),
        root_cause_evidence_ids=["log:entry-1"],
        confidence="medium",
        confirmed_facts=[
            {
                "description": "The orders-api connection timeout occurred.",
                "evidence_ids": ["log:entry-1"],
            }
        ],
        hypotheses=[],
        missing_information=[],
        recommended_actions=[],
    )

    report = validate_root_cause_output(output, [evidence], INVESTIGATION_ID)

    assert report["probable_root_cause"] == output.probable_root_cause
    finding = report["root_cause_finding"]
    assert finding.classification == "confirmed"
    assert finding.source_type == "log"
    assert finding.confidence == "high"
    assert finding.verification_status == "verified"
    assert finding.evidence_ids == ["log:entry-1"]
    assert finding.supporting_sources[0].excerpt == evidence["content"]


def test_contradictory_evidence_withholds_a_claim_and_records_conflict() -> None:
    evidence = _evidence(
        "database:row-2",
        "The database connection pool is available and healthy.",
    )
    output = RootCauseOutput(
        probable_root_cause=None,
        root_cause_evidence_ids=[],
        confidence="none",
        confirmed_facts=[],
        hypotheses=[
            {
                "description": "The database connection pool is exhausted.",
                "evidence_ids": ["database:row-2"],
                "inference": "Pool exhaustion could account for the reported timeouts.",
            }
        ],
        missing_information=[],
        recommended_actions=[],
    )

    report = validate_root_cause_output(output, [evidence], INVESTIGATION_ID)

    rejected = report["unverified_hypotheses"][0]
    assert rejected.classification == "unverified_hypothesis"
    assert rejected.contradictory_evidence_ids == ["database:row-2"]
    assert report["contradictory_evidence_ids"] == ["database:row-2"]


def test_unknown_reference_is_not_copied_into_supporting_sources() -> None:
    output = RootCauseOutput(
        probable_root_cause=None,
        root_cause_evidence_ids=[],
        confidence="none",
        confirmed_facts=[
            {
                "description": "The service returned a gateway timeout.",
                "evidence_ids": ["log:invented"],
            }
        ],
        hypotheses=[],
        missing_information=["No source log was returned."],
        recommended_actions=[],
    )

    report = validate_root_cause_output(output, [], INVESTIGATION_ID)

    assert report["confirmed_facts"] == []
    rejected = report["unverified_hypotheses"][0]
    assert rejected.evidence_ids == []
    assert rejected.supporting_sources == []
    assert rejected.rejection_reason == "One or more cited evidence references do not exist."
    assert report["unknown_information"][0].classification == "unknown"


def test_legacy_persisted_report_cause_is_withheld_until_revalidated() -> None:
    report = InvestigationReportOutput.model_validate(
        {
            "incident_summary": "Legacy report.",
            "incident_category": "payments",
            "severity": "high",
            "affected_service": "payments-api",
            "investigation_steps": [],
            "log_findings": [
                {
                    "pattern_type": "repeated_error",
                    "description": "A legacy repeated-error pattern.",
                    "evidence_ids": ["log:old"],
                }
            ],
            "evidence_collected": [],
            "confirmed_facts": [
                {"description": "A legacy fact.", "evidence_ids": ["log:old"]}
            ],
            "probable_root_cause": "An unverified legacy cause.",
            "root_cause_evidence_ids": ["database:old"],
            "hypotheses": [
                {"description": "An unverified legacy hypothesis.", "evidence_ids": ["log:old"]}
            ],
            "confidence": "high",
            "recommended_actions": [],
            "unresolved_questions": [],
            "final_status": "completed",
        }
    )

    assert report.probable_root_cause is None
    assert report.root_cause_evidence_ids == []
    assert report.confidence == "none"
    assert report.log_findings[0].source_type == "unknown"
    assert report.log_findings[0].verification_status == "unverified"
    assert report.log_findings[0].supporting_sources == []
    assert report.confirmed_facts == []
    assert report.hypotheses == []
    assert {
        finding.description for finding in report.unverified_hypotheses
    } == {
        "An unverified legacy cause.",
        "An unverified legacy hypothesis.",
        "A legacy fact.",
    }
