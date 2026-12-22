# Investigation API

All endpoints are under `/api/v1`. Schemas are defined in `backend/app/schemas/investigation.py`. The start endpoint queues a local, read-only investigation; it does not accept a model prompt, SQL query, or remediation instruction.

## Start

```http
POST /api/v1/incidents/{incident_id}/investigations
```

Returns **202 Accepted** with an `InvestigationRunResponse` containing `id`, `incident_id`, `status`, `started_at`, nullable `completed_at`/`summary`/`current_stage`/`error`, `stage_status`, and `updated_at`.

- `404`: incident does not exist.
- `409`: an investigation for the incident is already queued or running.
- `503`: the bounded local worker queue is full.

The run row and audit event are committed before it is submitted to the local worker. The worker has one execution thread. Queue capacity and stale-run behavior are described in [LangGraph workflow](../architecture/LANGGRAPH.md).

## Read progress and details

```http
GET /api/v1/investigations/{investigation_id}
GET /api/v1/investigations/{investigation_id}/status
GET /api/v1/investigations/{investigation_id}/report
```

`GET .../{id}` returns the run plus incident title, severity, affected service, and description. `GET .../{id}/status` returns the status, current stage, stage-to-status mapping, explicit error, and update timestamp. `GET .../{id}/report` returns the persisted report envelope (`id`, `investigation_id`, `schema_version`, `created_at`, and `report`); it returns **409 Conflict** until a report exists. All three return **404** for an unknown run.

Terminal statuses are `completed`, `partial`, and `failed`; active statuses are `queued` and `running`. New reports use schema version `2` and include evidence-backed findings, deterministic finding IDs, source identifiers and excerpts, supported and unverified hypotheses, unknown information, contradictions, root-cause abstention, and a stage timeline with duration, retries, error category, model identifier, evidence count, and retrieved chunk IDs. Confidence is qualitative, not a calibrated probability. Legacy report causes and findings are presented as unverified until revalidated.

The list endpoint supports `page`, `page_size` (maximum 100), `status`, `severity`, and `q`:

```http
GET /api/v1/investigations?page=1&page_size=20&status=partial&severity=high&q=payment
```

## UI polling

The incident detail page starts a run and the investigation detail page polls the status endpoint while the run is queued/running. It then displays the report fetched from the report endpoint. Stage progress is persisted state, not estimated client-side progress.

## Operational constraints

The local in-process worker is bounded but not durable. If the server exits while work is running, a later status request marks an inactive stale run failed instead of claiming it continued; it is not automatically resumed. Node timeout cancellation cannot forcibly stop Python thread work already in progress, although source operations have their own bounds. These endpoints require authentication; engineers and viewers may access investigations only when the parent incident is theirs, while admins may access all records. See [security documentation](../security/SECURITY.md).
