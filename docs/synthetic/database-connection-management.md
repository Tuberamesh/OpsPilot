# Synthetic Demonstration Document

## Database Connection Management

This fictional runbook is demonstration content for OpsPilot. It does not describe a real company or production system.

### Pool exhaustion

Check active, idle, and waiting database connections alongside the configured pool size and overflow. A growing wait queue with all connections checked out usually indicates leaked sessions, long transactions, or excessive concurrency. Ensure every request returns its connection to the pool in a `finally` block and closes sessions after use.

### Connection refused or timeouts

Verify the database host, port, TLS mode, network route, and database availability. Distinguish an unavailable server from authentication rejection and pool acquisition timeout. Review connection creation and checkout durations before increasing pool limits; a larger pool can overload the database.

### Recovery guidance

Use bounded connection timeouts, keep transactions short, and expose pool wait metrics. Restarting application workers can temporarily release leaked connections but does not fix the leak. Capture sanitized error codes and timestamps for follow-up.
