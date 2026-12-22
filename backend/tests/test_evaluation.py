import json

import pytest

from app.evaluation.runner import (
    CasePrediction,
    evaluate_predictions,
    load_dataset,
    run_evaluation,
)


def _perfect_control_predictions(dataset):
    return [
        CasePrediction(
            case_id=case.case_id,
            retrieved_document_ids=case.relevant_document_ids,
            predicted_category=case.expected_category,
            extracted_evidence_ids=[item["id"] for item in case.expected_evidence],
            root_cause_key=case.expected_root_cause_key,
            root_cause_evidence_ids=case.expected_root_cause_evidence_ids,
            claim_count=1,
            unsupported_claim_count=0,
            evidence_source_attributions={
                item["id"]: {
                    "source_type": item["source_type"],
                    "source_identifier": item["source_identifier"],
                }
                for item in case.expected_evidence
            },
            report_fields_present=[
                "incident_summary",
                "incident_category",
                "evidence_collected",
                "unresolved_questions",
            ],
        )
        for case in dataset.cases
    ]


def test_synthetic_dataset_covers_required_scenario_categories() -> None:
    dataset = load_dataset()

    assert len(dataset.cases) == 10
    assert {
        "payment-api-503",
        "database-pool-exhaustion",
        "authentication-issuer",
        "slow-api-response",
        "background-job-failure",
        "missing-evidence",
        "contradictory-evidence",
        "misleading-log-message",
        "unrelated-technical-document",
        "unknown-root-cause",
    } == {case.case_id for case in dataset.cases}


def test_metrics_are_deterministic_for_controlled_predictions() -> None:
    dataset = load_dataset()
    metrics = evaluate_predictions(dataset, _perfect_control_predictions(dataset))

    assert metrics["case_count"] == 10
    assert metrics["retrieval"]["precision"] == 1
    assert metrics["retrieval"]["recall"] == 1
    assert metrics["retrieval"]["mean_reciprocal_rank"] == 0.8
    assert metrics["investigation"]["classification_accuracy"] == 1
    assert metrics["investigation"]["root_cause_accuracy"] == 1
    assert metrics["investigation"]["unsupported_claim_rate"] == 0
    assert metrics["investigation"]["abstention_accuracy"] == 1
    assert metrics["investigation"]["report_completeness"] == 1


def test_undefined_metrics_are_null_instead_of_success_shaped_zeroes() -> None:
    dataset = load_dataset()
    predictions = [
        item.model_copy(
            update={
                "retrieved_document_ids": [],
                "extracted_evidence_ids": [],
                "claim_count": 0,
                "unsupported_claim_count": 0,
                "evidence_source_attributions": {},
            }
        )
        for item in _perfect_control_predictions(dataset)
    ]

    metrics = evaluate_predictions(dataset, predictions)

    assert metrics["retrieval"]["precision"] is None
    assert metrics["investigation"]["unsupported_claim_rate"] is None
    assert metrics["investigation"]["source_attribution_accuracy"] is None


def test_predictions_must_match_dataset_and_claim_counts(tmp_path) -> None:
    dataset = load_dataset()
    predictions = _perfect_control_predictions(dataset)
    with pytest.raises(ValueError, match="cases mismatch"):
        evaluate_predictions(dataset, predictions[:-1])

    predictions[0] = predictions[0].model_copy(
        update={"unsupported_claim_count": 2, "claim_count": 1}
    )
    with pytest.raises(ValueError, match="cannot exceed"):
        evaluate_predictions(dataset, predictions)


def test_runner_saves_machine_readable_not_evaluated_result(tmp_path) -> None:
    output = tmp_path / "eval" / "result.json"
    result = run_evaluation(predictions_path=None, output_path=output)

    saved = json.loads(output.read_text(encoding="utf-8"))
    assert result["evaluation_mode"] == "not_evaluated"
    assert result["metrics"] is None
    assert saved == result
