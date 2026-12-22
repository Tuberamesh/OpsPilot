# Synthetic Demonstration Document

## Payment API Troubleshooting

This fictional runbook is demonstration content for OpsPilot. It does not describe a real company or production system.

### Gateway timeouts and 5xx responses

When the payment gateway returns a 502 or 503, record the request ID and check the gateway status before retrying. Retry only transient failures, using exponential backoff with jitter and a bounded attempt count. Reuse the original idempotency key for every retry so a timed-out request cannot create a duplicate charge.

### Slow or failed payment requests

Compare API latency, gateway latency, and connection-pool wait time. A rise in pool wait time suggests local saturation; a rise isolated to the gateway suggests an upstream dependency. Do not log full card data or authentication tokens. Escalate persistent upstream errors with timestamps and sanitized request IDs.

### Verification checklist

- Confirm the failure rate and latency window from service metrics.
- Check recent gateway status and deployment changes.
- Confirm retries preserve idempotency keys and stop at the configured budget.
- Record representative request IDs without including payment credentials.
