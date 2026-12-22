# LangGraph Investigation Workflow

## Controlled graph

```mermaid
flowchart TD
    S([START]) --> I[Incident intake]
    I --> L[Log analysis]
    I --> K[Knowledge retrieval]
    I --> D[Read-only database investigation]
    L --> A[Evidence aggregation]
    K --> A
    D --> A
    A --> R[Root-cause analysis]
    R --> G[Report generation and persistence]
    G --> E([END])
```

This is one bounded workflow, not a set of autonomous agents. LangGraph runs the three evidence branches after intake and joins them before synthesis. No model-selected tool routing or remediation path is present.

## Nodes

| Node | Behavior |
|---|---|
| Incident intake | Sends title, description, severity, and service to Ollama; validates the Pydantic result and referenced services; prepares category, keywords, and a plan. An explicit service-domain mapping corrects a generic model category when the service name is unambiguous. |
| Log analysis | Searches only configured JSONL files with bounded file/record limits; applies service/time/severity/message filters and reports repeated errors and selected patterns. Pattern findings cite retained log records using the shared finding schema and source excerpts. Malformed files/records produce explicit issues. |
| Knowledge retrieval | Uses `app.rag.retrieval.retrieve_knowledge`, the same embedding/vector/database path used by the Knowledge API and MCP. No matching indexed chunk is reported as no evidence. |
| Database investigation | Uses a fixed parameterized SELECT over `investigation_demo_records`; the shared database tool validates and audits the query. |
| Evidence aggregation | Deduplicates evidence by stable ID and preserves source name, source type, timestamps, page/section, and retrieval score where available. |
| Root-cause analysis | Sends a bounded set of evidence IDs and excerpts to Ollama. A deterministic grounding layer validates references, factual term support, contradictions, and explicit causal language before accepting a cause. Unsupported model claims are labeled unverified. |
| Report generation | Persists a version-2 report with finding IDs, source excerpts, classifications, uncertainty, and per-stage timing/retry/error/model/evidence/retrieval metadata. Node failures remain visible and yield a partial report rather than invented results. |

## Execution and persistence

`POST /api/v1/incidents/{incident_id}/investigations` creates a run and returns HTTP 202. The application uses one local `ThreadPoolExecutor` worker and a bounded queue (`INVESTIGATION_MAX_PENDING`, default 3 waiting runs). A partial unique database index prevents two `queued`/`running` investigations for one incident.

The `investigations` row stores status (`queued`, `running`, `completed`, `partial`, or `failed`), current stage, stage status JSON, error, and timestamps. The final JSON report is stored separately in `investigation_reports`. Each stage transition is committed so the UI can poll current progress. If a local worker is no longer active and a queued/running record is stale beyond the grace period, polling marks it failed as orphaned.

The worker is in-process, not a durable job system. An API process restart can interrupt
active work; an inactive stale run is marked failed when it is next polled and is not
automatically resumed. Transient model-unavailable and invalid-structured-output errors
receive bounded retries; graph nodes have configured async timeouts. Synchronous node work
runs in a bounded thread pool. Cancelling a timed-out async wait cannot forcibly stop an
already-running Python thread, so source operations must retain their own network, database,
and input-size bounds. This is not restart-surviving background execution.

## Failure behavior

- A failed evidence branch is recorded with its stage and error type; other evidence branches can still contribute.
- A failed intake or root-cause model stage is not converted into a fabricated success.
- A node timeout is recorded as a failed stage and terminal failed run; a late worker result
  cannot overwrite terminal persisted state.
- With no evidence, root-cause analysis is skipped, the report is partial, and the cause remains null.
- A valid report with no supported probable cause uses confidence `none` and empty root-cause citation IDs. Facts/hypotheses may still refer to collected evidence.
- Citation existence alone is not support. Unsupported model claims are shown only as
  unverified hypotheses; confidence labels are qualitative, not calibrated probabilities.
- Structured logs carry investigation/incident correlation IDs and report node duration,
  retries, error category, model identifier, evidence counts, and retrieved chunk IDs.
  Prompts and evidence contents are not logged.
- The frontend reads persisted stage states and report content; it does not simulate progress.

The API lifecycle and polling examples are documented in [Investigation API](../api/INVESTIGATIONS.md).
