# AI Evaluation

## Synthetic dataset

`backend/evaluation/dataset.json` is versioned synthetic ground truth. It contains ten
cases covering payment API failures, database connection exhaustion, authentication
failures, slow API responses, background job failures, missing evidence, contradictory
evidence, misleading log messages, unrelated technical documents, and unknown root causes.
Labels include incident category, expected evidence/source attribution, expected root-cause
key and citations, and relevant document IDs.

The cases are test fixtures, not production incidents. The dataset intentionally does not
contain predictions or benchmark scores.

## Running metrics

From `backend/`, provide a JSON prediction file containing one result for every `case_id`:

```bash
.venv/bin/python -m app.evaluation.runner \
  --predictions /path/to/predictions.json \
  --output evaluation/results/latest.json
```

The prediction envelope is `{"predictions": [...]}`. Each entry contains:

- `case_id`
- `retrieved_document_ids` in ranked order
- `predicted_category`
- `extracted_evidence_ids`
- nullable `root_cause_key` and `root_cause_evidence_ids`
- `claim_count` and `unsupported_claim_count`
- `evidence_source_attributions` mapping evidence IDs to source type and source identifier
- `report_fields_present`

The runner validates duplicate, missing, and unknown cases and rejects impossible unsupported
claim counts. It writes JSON with dataset/evaluation versions, metrics, mode, timestamp, and
limitations. Without a prediction file it still writes a machine-readable result, but sets
`evaluation_mode` to `not_evaluated` and `metrics` to null.

## Metrics

- **RAG:** micro retrieval precision and recall over document IDs, plus macro mean reciprocal
  rank over the ten queries.
- **Investigation:** classification accuracy; micro evidence precision/recall; root-cause
  key plus citation accuracy; unsupported claim rate; abstention accuracy on cases whose
  ground truth has no cause; source-type attribution accuracy; and report-field completeness.

Scores describe only the prediction file passed to the runner. Root-cause correctness uses
the dataset's canonical root-cause keys, not fuzzy text similarity. Empty prediction
coverage is not silently treated as a successful evaluation.

## Verification types and limitations

- Deterministic guardrail tests in `backend/tests/test_grounding.py` exercise missing IDs,
  unsupported upstream hypotheses, direct causal evidence, contradictions, legacy report
  recovery, and abstention.
- Metric tests use controlled in-memory prediction objects to verify calculations; their
  outputs are not model or retriever scores.
- `backend/tests/test_rag_components.py` covers retrieval with the configured CPU embedding
  model and temporary Chroma.
- `backend/tests/test_investigation_real_model.py` is the opt-in end-to-end local Qwen test.
  Run it separately from the mocked/default suite. It is skipped if Ollama or the configured
  model is unavailable.

No embedding/model configuration was changed in this phase. A current real-Qwen evaluation
could not be run when the Ollama server was unavailable; do not infer quality from the
historical Phase 5 model output or the deterministic fixture tests.
