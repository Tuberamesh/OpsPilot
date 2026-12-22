# Authentication, Authorization, and Security

Phase 7 adds application-level authentication and access controls. This is a local
development security baseline, not a claim that the service is production-ready.

## Authentication and Sessions

- Passwords are validated with Pydantic and hashed with Argon2 through `pwdlib`.
  Plaintext passwords are never persisted or returned.
- Registration, when enabled, always creates an Engineer; client-supplied roles are
  rejected. The default local setting enables registration. Production settings require
  `AUTH_REGISTRATION_ENABLED=false`.
- Create the first administrator from the backend virtual environment with
  `python scripts/create_admin.py` after configuring the database and applying migrations.
  The command prompts for the password without echoing it.
- Login creates a cryptographically random opaque session cookie. The database stores
  only its SHA-256 digest. The cookie is `HttpOnly`, `SameSite=Strict`, host-only, and
  `Secure` by default in production. Sessions expire after eight hours by default.
- Logout revokes the current database session. Deactivating an account or changing its
  role revokes that user's sessions. Expired and revoked sessions are rejected.
- Authentication failures return a generic message. Responses never include password
  hashes or session tokens.

The browser uses credentialed requests. Mutating requests that include a session cookie
must carry an allowed `Origin`; CORS is restricted to the configured exact origin list.
This is the application's CSRF boundary. Do not broaden CORS to `*`.

## Permission Matrix

| Operation | Admin | Engineer | Viewer |
|---|---:|---:|---:|
| Read incidents, investigations, and reports | All | Owned incidents | Owned incidents |
| Create/update/delete incidents | Yes | Owned incidents | No |
| Start investigations | Yes | Owned incidents | No |
| Read knowledge documents and search | All | Own documents | Own documents |
| Upload/delete knowledge documents | Yes | Own documents | No |
| Manage users and roles | Yes | No | No |
| Read audit events | Yes | No | No |
| Read liveness/readiness | Yes | Yes | Yes |
| Read knowledge-store health | Yes | No | No |

Authorization is enforced by backend dependencies and owner-scoped queries. Investigation
detail, status, and report access inherit the owning incident's scope. New incidents and
documents record their creator/uploader. Existing records have nullable owner fields and
are visible only to administrators until an administrator explicitly migrates or
reassigns them. The frontend hides write controls for Viewers but does not grant access.

Admins can create users and change another account's role or active status. An
administrator cannot change their own role or deactivate their own account through the
user-management API. Public profile endpoints do not accept role changes.
Runtime/system configuration is host-managed through the environment; there is no
user-facing API for reading environment variables or changing process configuration.

## Audit Events

Security-relevant events record actor (when known), action, resource reference, outcome,
timestamp, and limited metadata. Events include login success/failure, registration,
logout, user creation/role changes, denied access, incident changes, knowledge operations,
and MCP tool use. Passwords, cookie tokens, document bodies, and login email input are
not stored in event details. Audit endpoints are administrator-only and read-only; normal
API users cannot edit or delete audit events.

Audit data has no automatic retention or tamper-proof archive policy. When the provided
PostgreSQL role grants are applied, the runtime application role can read and append audit
events but cannot update, delete, or truncate them. A compromised application can still
insert misleading events, and database owners/superusers can alter or remove the records.
Choose a retention duration, backup/archive policy, and administrative access process
before deployment; no retention duration is assumed here.

## API and Upload Protections

- Authentication endpoints are limited to five requests per minute per source address by
  default; other writes have a separate in-process limit. Limits are not shared across
  worker processes or hosts.
- Request bodies are capped at 12 MiB by default; document uploads are capped at 10 MiB.
  Accepted formats are PDF, TXT, and Markdown with extension/MIME checks. Storage names
  are generated server-side; submitted paths are reduced to a sanitized display name.
- Standard secure response headers are set. Production enables HSTS and disables
  interactive API documentation.
- API errors use safe response messages; production does not return stack traces.

## SQL and MCP Boundaries

The investigation SQL tool remains SELECT-only, single-statement, allowlisted, parameterized,
row-limited, timed, audited, and executed read-only. It exposes only the synthetic
`investigation_demo_records` table, not operational incidents, reports, users, or audit
records. The frontend never receives database connection credentials.

The stdio MCP server requires `MCP_USER_ID` to name an active OpsPilot user. It applies
that user's role and incident/document ownership to tool access and writes MCP audit
events. This identity is process configuration, not interactive user authentication.
Anyone able to launch or reconfigure the local MCP process under the same OS account may
use that configured identity. Do not expose the stdio process to untrusted clients.
Tools have no arbitrary filesystem interface; log reads are limited to the configured
JSONL directory.

## Configuration and Production Limitations

Keep the root `.env` and frontend `.env.local` out of version control. `.env.example`
contains development placeholders only. For production, explicitly set a PostgreSQL
`DATABASE_URL` for the non-owner runtime role, a separate PostgreSQL
`INVESTIGATION_DATABASE_URL` for the read-only investigator role, exact HTTPS
`CORS_ORIGINS`, `AUTH_REGISTRATION_ENABLED=false`, and `SESSION_COOKIE_SECURE=true` (or
leave it unset to use the secure production default). `LOG_LEVEL=DEBUG` is rejected.
Supply `MIGRATION_DATABASE_URL` only to Alembic, not to the API process. Terminate HTTPS
at a trusted reverse proxy and configure Uvicorn to trust only that proxy's forwarded
headers. See [configuration](../development/CONFIGURATION.md) and the
[deployment guide](../development/DEPLOYMENT.md).

The request limiter is in memory and process-local; sessions are database-backed, but
investigation execution is still a bounded in-process worker and is not durable across
restarts. The PostgreSQL role bootstrap and verifier are provided, but no live PostgreSQL
grants, Docker deployment, or reverse-proxy/TLS behavior has been verified. There is no
distributed rate limiter, MFA, email verification, password recovery, account lockout
workflow, audit retention/immutable archive, or security monitoring/alerting. Complete
deployment-specific checks and an independent threat review before exposing the service
to untrusted networks.
