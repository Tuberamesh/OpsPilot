# Environment Configuration

## Local Development

Copy the templates; never copy real credentials into source control:

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

Set a local PostgreSQL password in `.env`, matching the Compose configuration and
`DATABASE_URL`. Local defaults use development HTTP origins and an insecure cookie
setting, which is appropriate only for loopback development. Keep the frontend and API
on the same hostname (`localhost` or `127.0.0.1`) so the host-only cookie is sent.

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
- `CORS_ORIGINS` must contain one or more exact HTTPS frontend origins; wildcards are
  rejected.
- `AUTH_REGISTRATION_ENABLED=false` is required. Provision administrators using the
  host-side bootstrap script.
- `SESSION_COOKIE_SECURE` cannot be disabled; if omitted it defaults to `true`.

Use a secret manager or protected runtime environment to supply credentials. Do not
commit `.env`, tokens, passwords, database URLs with credentials, or private frontend
configuration. The frontend API base URL (`VITE_API_BASE_URL`) is a public endpoint, not
a place for a secret. Serve the browser over HTTPS and terminate TLS at a trusted
reverse proxy; the application server itself does not configure TLS.

These settings validate configuration, but do not constitute a verified production
deployment. PostgreSQL least-privilege roles, reverse-proxy behavior, Docker deployment,
backups, key rotation, and external ingress controls still require deployment-specific
validation.

## Sensitive Values

- Do not put credentials in frontend `VITE_*` variables.
- Do not log environment variables, passwords, session cookies, or uploaded source text.
- `MCP_USER_ID` is a local stdio process identity selector, not a secret or a substitute
  for OS-level process isolation.
- Keep `DATABASE_URL` and `INVESTIGATION_DATABASE_URL` on the backend only. SQL
  investigation remains restricted independently of these connection strings.
