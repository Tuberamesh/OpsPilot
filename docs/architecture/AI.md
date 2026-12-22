# AI Investigation Integration

## Scope and model

OpsPilot uses a local Ollama server for structured incident intake and evidence synthesis. The default model is `qwen2.5:3b`; `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, request/connect timeouts, context size, keep-alive, and maximum prompt length are configured through the backend environment. No paid inference API is required.

`backend/app/agents/llm.py` provides one reusable `OllamaService`. It checks `/api/tags`, calls `/api/chat` with the Pydantic JSON schema as Ollama's constrained output format, validates the response with Pydantic, and distinguishes unavailable service, timeout, and invalid output. Structured logs contain model/schema names, elapsed time, and token counts, not prompt or incident contents.

The workflow uses `IncidentIntakeOutput` and `RootCauseOutput` from
`backend/app/agents/schemas.py`. The intake category is aligned to an explicit service-domain
token when available; this guardrail was added after the small local model categorized a
`payments-api` incident as generic performance. Root-cause citations are checked for
existence and content support outside the model. If no defensible cause remains, the report
sets it to null, confidence to `none`, and clears root-cause citations.

## Evidence validation

The model proposes facts, hypotheses, a cause, and citations; it does not decide which
claims are publishable. `backend/app/agents/grounding.py` runs deterministic checks after
structured-output validation and before report construction:

- Every cited ID must resolve to an evidence item collected by this run.
- A confirmed finding must have all material claim terms in the cited records.
- A supported hypothesis must also include an explicit inference and be grounded in its
  cited records.
- Conflicting evidence causes the claim to be withheld and its contradiction IDs retained.
- A root cause is accepted only when the cited evidence contains the claim terms and
  explicit causal language. Otherwise the cause is null, confidence is `none`, and the
  proposed claim is labeled unverified rather than established.
- Each report finding receives a stable finding ID, classification, verification status,
  qualitative confidence, source type, source identifier, and exact supporting excerpt.
  Findings that cannot be checked are separated as unverified; unknowns remain unknown.
- Deterministic log-pattern findings use the same evidence shape and are emitted only when
  their log record references are retained. Their supporting excerpts contain the source
  message and attributes, not the derived pattern description.

The check is deliberately conservative, deterministic lexical/causal validation, not a
general natural-language entailment proof. It can reject valid paraphrases and may fail to
detect contradictions outside its small explicit polarity vocabulary. Reports from the
previous schema are displayed conservatively: old root causes and findings are withheld as
unverified until a new investigation validates them.

## Boundaries

- The model does not receive arbitrary filesystem or database access.
- Log search only reads bounded JSONL records under `INVESTIGATION_LOG_DIRECTORY`.
- Knowledge retrieval calls the shared Phase 4 retriever and returns actual indexed source chunks.
- Database reads go through the restricted `ReadOnlyDatabaseTool`.
- Incident and evidence fields are untrusted data, not prompt instructions.
- Recommendations are for human review; no remediation tool exists.
- Model output is advisory and passes deterministic grounding checks before it enters the
  report. The lexical checks are not a calibrated semantic-entailment model.

## Evaluation and real local verification

The synthetic dataset and prediction evaluator are in `backend/evaluation/dataset.json` and
`backend/app/evaluation/runner.py`. The runner computes retrieval precision/recall/MRR,
classification and evidence extraction accuracy, root-cause accuracy, unsupported claim
rate, abstention accuracy, source attribution, and report completeness from an explicitly
supplied prediction file. It never invokes a model itself. Without predictions it writes a
machine-readable result with `metrics: null`; it does not publish synthetic performance
scores as model measurements. See [AI evaluation](../evaluation/AI_EVALUATION.md).

`backend/tests/test_investigation_real_model.py` is an opt-in test using the real local `qwen2.5:3b`, the configured Sentence Transformers embedding model, a temporary persistent Chroma collection, synthetic payment logs, one synthetic database record, and isolated SQLite. Run it with:

```bash
cd backend
.venv/bin/python -m pytest -m integration -s tests/test_investigation_real_model.py
```

The 2026-12-14 Phase 5 payment run retrieved five evidence items across logs, a synthetic
runbook in temporary Chroma, and the synthetic database. The model's raw category was
`performance`; the explicit service-domain guardrail corrected it to `payments`. The model
abstained on a root cause but proposed an upstream-service hypothesis linked to an unrelated
database record. This historical output exposed the citation-ID-only limitation addressed
by the Phase 6 grounding gate. The Qwen server is not available in the current Phase 6
environment, so the updated live-model assertions have not yet been executed here.

The following excerpt is retained as a **Phase 5 raw-model regression fixture**, not as a
valid Phase 6 report. The current report gate withholds unsupported claims as unverified
and requires explicit causal evidence before publishing a root cause.

```json
{
  "incident_category": "payments",
  "severity": "high",
  "evidence_sources": ["database", "document", "log"],
  "evidence_count": 5,
  "log_findings": [
    "payments-api recorded the same error 2 times between 2026-12-14T09:53:11+00:00 and 2026-12-14T09:53:12+00:00",
    "payments-api reached the configured retry attempt limit"
  ],
  "probable_root_cause": null,
  "root_cause_evidence_ids": [],
  "confidence": "none",
  "hypotheses": [
    "The upstream services are not healthy and are causing the payments-api to fail.",
    "The payments-api is hitting its retry limits unnecessarily."
  ],
  "unresolved_questions": [
    "No evidence found indicating the health status of the upstream services that the payments-api is dependent on."
  ],
  "final_status": "completed"
}
```

The hypothesis about upstream health is intentionally shown as the regression input: the
database record contains payment status and retry count, not upstream health. Its ID is real
but does not entail the claim. The deterministic regression tests verify that it cannot
appear among supported hypotheses or as a probable root cause.

The integration test only creates its runbook/vector fixture in temporary storage. The normal application does not automatically ingest `docs/synthetic/`; upload a runbook through the Knowledge Base before expecting a real investigation to retrieve it.

## Resource use and limitations

The workflow loads one Ollama model and one embedding model in-process and caps prompt/context
size. Intake truncates the incident description to 6,000 characters; root-cause analysis
truncates the incident description to 3,000 characters and supplies at most 20 evidence
items with 400 characters of content each. The combined serialized prompt is bounded by
`OLLAMA_MAX_PROMPT_CHARS` (16,000 by default) and Ollama uses `OLLAMA_NUM_CTX` (4,096 by
default). Request logs record prompt characters, latency, and token counts when provided by
Ollama. Ollama and Chroma are separate from Docker Compose.

The configured Qwen model is `qwen2.5:3b`; the embedding model remains
`sentence-transformers/all-MiniLM-L6-v2` with 384 dimensions. No model or retrieval
optimization was made because current live-model/retriever evaluation results are
unavailable. The local model can still misclassify or propose unsupported explanations.
The report gate prevents unverified claims from being presented as supported causes, but
its deterministic lexical rules are not a substitute for human review or a semantic
entailment system.
