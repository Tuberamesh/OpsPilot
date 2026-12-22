# Investigation Observability

## Correlation and structured events

The investigation UUID and incident UUID are bound as structlog context variables during
workflow execution. Each LangGraph node emits a structured completion or failure event with
node name, execution status, duration, retry count, error category, configured model ID
where applicable, evidence count, and retrieved document chunk IDs.

Ollama request logs include model/schema ID, elapsed time, prompt character count, and token
counts when Ollama returns them. Prompt and incident text are not logged. The read-only SQL
tool retains its existing hashed-query audit metadata; it does not log query values.

## Persisted timeline and frontend

The version-2 report records one timeline entry per stage with status, start/end timestamps,
duration, retries, error category, model identifier, evidence count, and retrieved chunk IDs.
The investigation detail UI renders the stage timeline, failure status, retry/error
diagnostics, source citations and excerpts, contradiction references, unknowns, and
unverified hypotheses. Confidence labels are qualitative and are explicitly not calibrated
probabilities.

The run's current stage/status remains persisted independently for polling. Detailed
per-stage timing is available with the report after report generation; it is not exposed as
a separate metrics API or streamed event feed.

## Failure classification and safety

Stage errors are classified as timeout, model unavailable, invalid model output, database
error, evidence-source error, or unexpected error. Model retries are bounded, node timeouts
are configurable with `INVESTIGATION_NODE_TIMEOUT_SECONDS`, and timed-out runs are marked
failed. Terminal run/stage transitions cannot be overwritten by late node results. The
single-worker queue and active-run database constraint protect against duplicate execution
for one incident within the supported local deployment.

## Data excluded from logs

Do not log API secrets, environment variables, uploaded document contents, prompts, arbitrary
database results, tokens, or unnecessary personal information. Only source identifiers and
counts are recorded for retrieval/evidence diagnostics. Source excerpts are persisted in
the report because the user needs evidence traceability; they are not copied into
application logs.

Security audit events are stored in the application PostgreSQL database and are available
through administrator-only read endpoints. The optional PostgreSQL role provisioning
limits the application role to SELECT/INSERT on `audit_logs`; database owners can still
alter or remove events, and the application can append misleading events if compromised.
There is no automatic retention, archival, or purge policy. Deployment operators must
select and verify retention, backup, access, and alerting policies. Avoid forwarding
credentials, request bodies, or document contents into external log collectors.

## Limitations

Execution uses a bounded in-process thread pool, not a durable worker or restart-surviving
queue. A process restart can interrupt work; stale queued/running runs are marked failed on
a later poll and are not resumed. Async timeout cancellation cannot forcibly stop a
synchronous Python thread already in progress. Existing HTTP, database, log-size, and
inference timeouts bound the configured operations, but this design is not suitable for
claiming durable or distributed execution. The in-memory rate limiter and worker state
also require a single API process; multiple processes do not share reliable rate-limit or
active-run state. No live PostgreSQL grants, TLS proxy, production log collector, or
retention/restore policy has been verified.
