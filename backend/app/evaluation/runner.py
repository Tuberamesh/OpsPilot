import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

DATASET_PATH = Path(__file__).resolve().parents[2] / "evaluation" / "dataset.json"
REQUIRED_REPORT_FIELDS = {
    "incident_summary",
    "incident_category",
    "evidence_collected",
    "unresolved_questions",
}


class EvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    query: str
    expected_category: str
    expected_evidence: list[dict[str, str]]
    expected_root_cause_key: str | None
    expected_root_cause_evidence_ids: list[str]
    relevant_document_ids: list[str]


class EvaluationDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_version: str
    dataset_kind: str
    cases: list[EvaluationCase]


class CasePrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    retrieved_document_ids: list[str] = Field(default_factory=list)
    predicted_category: str
    extracted_evidence_ids: list[str] = Field(default_factory=list)
    root_cause_key: str | None
    root_cause_evidence_ids: list[str] = Field(default_factory=list)
    claim_count: int = Field(default=0, ge=0)
    unsupported_claim_count: int = Field(default=0, ge=0)
    evidence_source_attributions: dict[str, dict[str, str]] = Field(default_factory=dict)
    report_fields_present: list[str] = Field(default_factory=list)


def load_dataset(path: Path = DATASET_PATH) -> EvaluationDataset:
    payload = json.loads(path.read_text(encoding="utf-8"))
    dataset = EvaluationDataset.model_validate(payload)
    case_ids = [case.case_id for case in dataset.cases]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("Evaluation dataset contains duplicate case identifiers.")
    return dataset


def evaluate_predictions(
    dataset: EvaluationDataset,
    predictions: Sequence[CasePrediction],
) -> dict[str, Any]:
    predictions_by_id = {prediction.case_id: prediction for prediction in predictions}
    expected_ids = {case.case_id for case in dataset.cases}
    if len(predictions_by_id) != len(predictions):
        raise ValueError("Predictions contain duplicate case identifiers.")
    if set(predictions_by_id) != expected_ids:
        missing = sorted(expected_ids - set(predictions_by_id))
        unknown = sorted(set(predictions_by_id) - expected_ids)
        raise ValueError(f"Prediction cases mismatch; missing={missing}, unknown={unknown}.")
    if any(item.unsupported_claim_count > item.claim_count for item in predictions):
        raise ValueError("Unsupported claim count cannot exceed total claim count.")

    retrieval_hits = retrieval_total = relevant_total = 0
    reciprocal_rank_sum = 0.0
    correct_categories = correct_causes = correct_abstentions = 0
    evidence_tp = evidence_fp = evidence_fn = 0
    attribution_correct = attribution_total = 0
    unsupported_claims = total_claims = complete_fields = possible_fields = 0

    for case in dataset.cases:
        prediction = predictions_by_id[case.case_id]
        relevant_docs = set(case.relevant_document_ids)
        retrieved_docs = prediction.retrieved_document_ids
        retrieval_total += len(retrieved_docs)
        relevant_total += len(relevant_docs)
        retrieval_hits += sum(item in relevant_docs for item in retrieved_docs)
        reciprocal_rank_sum += next(
            (1 / rank for rank, item in enumerate(retrieved_docs, 1) if item in relevant_docs),
            0.0,
        )

        correct_categories += prediction.predicted_category == case.expected_category
        expected_evidence = {item["id"] for item in case.expected_evidence}
        actual_evidence = set(prediction.extracted_evidence_ids)
        evidence_tp += len(expected_evidence & actual_evidence)
        evidence_fp += len(actual_evidence - expected_evidence)
        evidence_fn += len(expected_evidence - actual_evidence)

        cause_matches = prediction.root_cause_key == case.expected_root_cause_key
        citations_match = (
            set(prediction.root_cause_evidence_ids)
            == set(case.expected_root_cause_evidence_ids)
        )
        correct_causes += cause_matches and citations_match
        if case.expected_root_cause_key is None:
            correct_abstentions += prediction.root_cause_key is None

        expected_attributions = {
            item["id"]: {
                "source_type": item["source_type"],
                "source_identifier": item["source_identifier"],
            }
            for item in case.expected_evidence
        }
        for evidence_id in actual_evidence & expected_attributions.keys():
            attribution_total += 1
            attribution_correct += (
                prediction.evidence_source_attributions.get(evidence_id)
                == expected_attributions[evidence_id]
            )
        unsupported_claims += prediction.unsupported_claim_count
        total_claims += prediction.claim_count
        complete_fields += len(REQUIRED_REPORT_FIELDS & set(prediction.report_fields_present))
        possible_fields += len(REQUIRED_REPORT_FIELDS)

    precision = retrieval_hits / retrieval_total if retrieval_total else None
    recall = retrieval_hits / relevant_total if relevant_total else None
    evidence_precision = (
        evidence_tp / (evidence_tp + evidence_fp)
        if evidence_tp + evidence_fp
        else None
    )
    evidence_recall = (
        evidence_tp / (evidence_tp + evidence_fn)
        if evidence_tp + evidence_fn
        else None
    )
    unsupported_rate = unsupported_claims / total_claims if total_claims else None
    unknown_cases = sum(case.expected_root_cause_key is None for case in dataset.cases)
    return {
        "case_count": len(dataset.cases),
        "retrieval": {
            "precision": precision,
            "recall": recall,
            "mean_reciprocal_rank": reciprocal_rank_sum / len(dataset.cases),
            "retrieved_count": retrieval_total,
            "relevant_count": relevant_total,
        },
        "investigation": {
            "classification_accuracy": correct_categories / len(dataset.cases),
            "evidence_precision": evidence_precision,
            "evidence_recall": evidence_recall,
            "root_cause_accuracy": correct_causes / len(dataset.cases),
            "unsupported_claim_rate": unsupported_rate,
            "abstention_accuracy": correct_abstentions / unknown_cases if unknown_cases else None,
            "abstention_case_count": unknown_cases,
            "source_attribution_accuracy": (
                attribution_correct / attribution_total if attribution_total else None
            ),
            "report_completeness": complete_fields / possible_fields if possible_fields else 0.0,
        },
    }


def build_result(
    dataset: EvaluationDataset,
    predictions: Sequence[CasePrediction] | None,
) -> dict[str, Any]:
    return {
        "evaluation_version": "1",
        "dataset_version": dataset.dataset_version,
        "dataset_kind": dataset.dataset_kind,
        "evaluation_mode": "prediction_file" if predictions is not None else "not_evaluated",
        "generated_at": datetime.now(UTC).isoformat(),
        "metrics": evaluate_predictions(dataset, predictions) if predictions is not None else None,
        "limitations": [
            "Metrics describe the supplied predictions only; no model is invoked by this runner.",
            "The dataset is synthetic and does not establish production performance.",
        ],
    }


def run_evaluation(
    *,
    predictions_path: Path | None,
    output_path: Path,
    dataset_path: Path = DATASET_PATH,
) -> dict[str, Any]:
    dataset = load_dataset(dataset_path)
    predictions = None
    if predictions_path is not None:
        payload = json.loads(predictions_path.read_text(encoding="utf-8"))
        raw_predictions = payload.get("predictions")
        if not isinstance(raw_predictions, list):
            raise ValueError("Prediction input must contain a 'predictions' list.")
        predictions = [CasePrediction.model_validate(item) for item in raw_predictions]
    result = build_result(dataset, predictions)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate supplied OpsPilot investigation predictions.")
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path, default=Path("evaluation/results/latest.json"))
    arguments = parser.parse_args(argv)
    result = run_evaluation(
        predictions_path=arguments.predictions,
        output_path=arguments.output,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
