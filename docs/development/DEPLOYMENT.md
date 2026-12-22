# Deployment and Operational Security

OpsPilot currently provides a local PostgreSQL Compose service, not a production
application deployment. There is no application container, reverse-proxy configuration,
or durable investigation worker in this repository. Follow this guide as a deployment
checklist; it is not evidence that a production deployment has been tested.

## Database identities

Use three separate PostgreSQL identities:

| Identity | Use | Expected permissions |
|---|---|---|
| Database owner/migrator | Alembic only | Owns the OpsPilot schema and performs DDL; never used by the API |
| `opspilot_app` | FastAPI runtime and audit writes | OpsPilot table DML, except `audit_logs` is SELECT/INSERT only; CONNECT and schema USAGE, no DB/schema creation, TEMP, table ownership, TRUNCATE, REFERENCES, or TRIGGER |
| `opspilot_investigator` | Restricted SQL tool | CONNECT, schema USAGE, and SELECT only on `public.investigation_demo_records`; no DB/schema creation, TEMP, or writes |

Use a dedicated OpsPilot database and schema. The local Compose bootstrap grants runtime
permissions only to the named OpsPilot tables, revokes app access to `alembic_version`,
and gives the investigator no access to user, incident, report, document, or audit data.
It does not grant access automatically to future tables. Update the provisioning
allowlist and rerun the script after migrations that add tables.

Runtime grants are operation-specific: users, sessions, investigations, reports, and
synthetic demo rows receive SELECT/INSERT/UPDATE; incidents and documents receive CRUD;
document chunks receive SELECT/INSERT/DELETE; audit events receive SELECT/INSERT. The
investigator role receives SELECT only on the synthetic demo table.

For a new local database, Compose runs
[`10-opspilot-roles.sh`](../../docker/postgres/init/10-opspilot-roles.sh) at first
initialization. On an existing volume, or after applying migrations, run it again:

```bash
docker compose exec -T postgres sh /docker-entrypoint-initdb.d/10-opspilot-roles.sh
```

The script resets the two role passwords from the container environment. Keep those
values synchronized with the backend-only connection URLs. The Compose `POSTGRES_USER`
is a local bootstrap superuser and is not the application user. For production, create
the same separation with the database administrator or managed-database role tooling;
do not use the local bootstrap superuser as the API identity.

On an existing Compose volume, retain the original `POSTGRES_USER` and
`POSTGRES_PASSWORD`; changing those environment values does not rename roles in an
initialized PostgreSQL data directory. Update the runtime/investigation URLs and add the
two role passwords, then execute the provisioning script against that existing database.

Run migrations with a privileged URL provided only to that command:

```bash
cd backend
MIGRATION_DATABASE_URL='postgresql+psycopg://<owner>:<password>@<host>/<database>' \
  .venv/bin/alembic upgrade head
```

Run the grant verifier from `backend/` after migrations and provisioning:

```bash
.venv/bin/python scripts/verify_postgres_roles.py
```

It reports role attributes, schema access, table ownership, and table grants without
printing connection URLs or passwords. It requires a reachable PostgreSQL database and
has not been run against one in this environment. The optional live-role test can be
enabled against a dedicated, provisioned test database by setting
`OPSPILOT_ROLE_TEST_DATABASE_URL` and `OPSPILOT_ROLE_TEST_INVESTIGATION_URL`, then running
`pytest -m postgres`; it is skipped when those variables are absent.

## TLS, ingress, and proxy trust

- Terminate TLS at a maintained reverse proxy or ingress controller. The FastAPI process
  does not configure TLS.
- Expose only the proxy publicly. Bind the API to loopback or a private interface and
  firewall PostgreSQL so only the API and migration operator can reach it.
- The proxy must remove client-supplied forwarding headers and set its own
  `X-Forwarded-For` and `X-Forwarded-Proto` values.
- Configure Uvicorn to trust only the actual proxy address. For a same-host proxy, an
  illustrative command is:

  ```bash
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 \
    --proxy-headers --forwarded-allow-ips=127.0.0.1
  ```

  Replace the trusted address with the proxy's exact private address when it is not
  local. Never trust `*` on a reachable interface. This example has not been tested with
  a live proxy or TLS certificate.
- Configure exact HTTPS frontend origins in `CORS_ORIGINS`; do not include development
  origins or wildcards in production.
- Production settings reject public registration, insecure session cookies, and DEBUG
  logging. Use the host-side bootstrap script to create the first administrator.

## Process and investigation limits

Run one API process with one worker. Authentication/write rate limits are in-memory and
per process. Investigation execution is a bounded in-process thread pool; multiple API
processes do not share its active-run state, and a process can mark another process's
long-running investigation as orphaned. A process restart interrupts work; later polling
marks stale work failed rather than resuming it. A synchronous thread cannot be forcibly
stopped at timeout. Do not claim durable, distributed, or restart-surviving background
execution.

Shutdown waits for the worker thread pool. Use a supervisor termination grace period
longer than configured investigation node timeouts, but recognize that blocking calls
may outlive those limits. A persistent queue, worker lease/heartbeat, cross-process rate
limiter, and recovery/replay process are not implemented.

## Secrets, logging, and audit retention

- Keep `.env`, frontend local configuration, database URLs, and bootstrap credentials out
  of version control. Use protected environment injection or a secret manager in a
  deployment; do not bake credentials into images or frontend `VITE_*` variables.
- Do not pass migration credentials to the API service. Keep `MIGRATION_DATABASE_URL`
  scoped to a migration job or operator shell.
- The application avoids logging request bodies, passwords, session cookies, prompts,
  uploaded contents, and SQL parameter values. Restrict access to process logs and
  validate this against the selected host/log collector.
- Audit events have no automatic retention or purge policy. They are stored in the
  application database. The runtime role cannot update, delete, or truncate existing
  `audit_logs`, but a compromised application can still insert events, and database
  owners/superusers can alter or remove them. Choose and document a retention period,
  backup/archive policy, and administrative access process before deployment; no
  retention duration is assumed here.

## Readiness checks and unsupported claims

The app exposes liveness and database readiness endpoints, but Compose currently starts
only PostgreSQL. There is no production deployment definition, ingress/TLS test,
automated backup/restore test, live PostgreSQL grant test, or external monitoring setup.
The frontend is a Vite application and requires a separately secured production static
hosting configuration. Verify these deployment-specific controls before exposing the
service to untrusted networks.
