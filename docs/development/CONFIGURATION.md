# Environment Configuration

## Local Development

Copy the templates; never copy real credentials into source control:

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

Set the local owner, application, and investigation passwords in `.env`. Compose creates
the application roles on first database initialization; the role script can also be run
again to apply grants to existing volumes. `DATABASE_URL` uses the runtime application
role, `INVESTIGATION_DATABASE_URL` uses a separate read-only role, and
`MIGRATION_DATABASE_URL` is only for Alembic. Local defaults use development HTTP origins
and an insecure cookie setting, which is appropriate only for loopback development. Keep
the frontend and API on the same hostname (`localhost` or `127.0.0.1`) so the host-only
cookie is sent.

The local example enables Engineer self-registration. Create an initial administrator
after `alembic upgrade head`:

```bash
cd backend
source .venv/bin/activate
python scripts/create_admin.py
```

The administrator bootstrap prompts for a password and hashes it before persistence.

## Production Configuration Requirements

`ENVIRONMENT=production` or `prod` requires explicit production values at startup:

- `DATABASE_URL` must be explicitly configured and use PostgreSQL.
- `INVESTIGATION_DATABASE_URL` must be explicit, use PostgreSQL, and use a different
  database role from `DATABASE_URL`.
- `CORS_ORIGINS` must contain one or more exact HTTPS frontend origins; wildcards are
  rejected.
- `AUTH_REGISTRATION_ENABLED=false` is required. Provision administrators using the
  host-side bootstrap script.
- `SESSION_COOKIE_SECURE` cannot be disabled; if omitted it defaults to `true`.
- `LOG_LEVEL=DEBUG` is rejected. Keep the privileged `MIGRATION_DATABASE_URL` out of the
  API process; provide it only to the Alembic command.

Use a secret manager or protected runtime environment to supply credentials. Do not
commit `.env`, tokens, passwords, database URLs with credentials, or private frontend
configuration. The frontend API base URL (`VITE_API_BASE_URL`) is a public endpoint, not
a place for a secret. Serve the browser over HTTPS and terminate TLS at a trusted
reverse proxy; the application server itself does not configure TLS. See the
[deployment guide](./DEPLOYMENT.md) for trusted proxy, worker-count, and PostgreSQL role
requirements.

These settings validate configuration, but do not constitute a verified production
deployment. PostgreSQL permissions, reverse-proxy behavior, Docker deployment, backups,
key rotation, and external ingress controls still require deployment-specific validation.

## Sensitive Values

- Do not put credentials in frontend `VITE_*` variables.
- Do not log environment variables, passwords, session cookies, or uploaded source text.
- `MCP_USER_ID` is a local stdio process identity selector, not a secret or a substitute
  for OS-level process isolation.
- Keep all database URLs on the backend only. Do not place migration credentials in the
  running API process. SQL investigation remains restricted by both query validation and
  a separate database role.
