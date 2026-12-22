# Synthetic Demonstration Document

## Background Job Failures

This fictional runbook is demonstration content for OpsPilot. It does not describe a real company or production system.

### Queue backlog and repeated failures

Inspect queue depth, oldest-message age, worker concurrency, and retry counts. A growing backlog with healthy workers may indicate slow downstream dependencies or insufficient capacity. Repeated failures for one message may indicate invalid input or a deterministic code error rather than a transient outage.

### Retry and dead-letter handling

Use bounded exponential backoff with jitter for transient failures. After the configured retry budget is exhausted, route the message to a dead-letter queue and preserve its correlation ID and sanitized failure reason. Do not retry non-idempotent work without a deduplication strategy.

### Investigation steps

- Compare enqueue and completion rates with worker resource metrics.
- Check dependency latency, timeouts, and recent releases.
- Group failures by error class and job type.
- Verify dead-letter retention and controlled replay procedures.
