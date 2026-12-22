# Synthetic Demonstration Document

## API Performance Troubleshooting

This fictional runbook is demonstration content for OpsPilot. It does not describe a real company or production system.

### High latency

Compare request rate, p50/p95/p99 latency, error rate, CPU, memory, and dependency timings over the same interval. Break down latency by route and distinguish application processing from database pool wait, query time, and upstream calls.

### Saturation and regressions

Check recent deployments, traffic changes, cache hit rate, database connection waits, and queue depth. A rising p95 with stable CPU can indicate a slow dependency or lock contention. A rise across all routes can suggest resource saturation or network trouble.

### Safe response

Use traces and sanitized request IDs to isolate slow spans. Apply timeouts and bounded retries to dependencies; avoid retry storms. Optimize only after identifying the bottleneck, and verify changes against representative load.
