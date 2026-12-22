# Initial API Contracts

The API is versioned under `/api/v1`.

## Health

- `GET /health` returns `{"status":"ok","version":"0.1.0"}`.
- `GET /health/live` returns `{"status":"alive","version":"0.1.0"}` without requiring a database connection.
- `GET /health/ready` executes `SELECT 1`; returns `{"status":"ready","checks":{"database":"ok"}}` when connected and HTTP 503 with database status `unavailable` otherwise.

All health routes are prefixed with `/api/v1`.

## Authentication and User Administration

- `POST /auth/register` accepts an email and password and creates an Engineer account when
  `AUTH_REGISTRATION_ENABLED=true`; a supplied role is rejected. Returns HTTP 201 and a
  user representation plus an `HttpOnly` session cookie, never a token in JSON.
- `POST /auth/login` accepts email and password, returns HTTP 200 and sets the opaque
  session cookie. Unknown account and incorrect password responses are indistinguishable.
- `POST /auth/logout` revokes the current session and clears the cookie; authentication is
  required.
- `GET /auth/me` returns the current user's public profile.
- `GET /admin/users?page=1&page_size=50`, `POST /admin/users`, and
  `PATCH /admin/users/{user_id}` are administrator-only. Public user responses omit
  password hashes. Role/active-state changes revoke existing sessions; an admin cannot
  change their own role or disable their own account.
- `GET /audit-events` and `GET /audit-events/{event_id}` are administrator-only and
  read-only.

Private routes require a valid session cookie. Writes are role-checked by the backend;
resource details return not found for records outside the caller's ownership scope.
Admins may access all incidents, investigations, reports, and documents. Engineers may
create incidents, start investigations, upload documents, and read/update/delete only
their own records. Viewers are read-only and can inspect only their own records.
Investigations and reports inherit incident ownership. Legacy ownerless records are
visible only to admins.

## Incidents

- `POST /incidents` creates an owned incident and audit entry; Admin and Engineer only;
  returns HTTP 201.
- `GET /incidents?page=1&page_size=20&severity=critical&status=open&q=payment` returns a page of incidents; page size is limited to 100. `q` searches title, description, and service.
- `GET /incidents/{incident_id}` returns the incident with related investigation runs and audit history.
- `PATCH /incidents/{incident_id}` updates supplied non-null fields and records changed field names in the audit history.
- `DELETE /incidents/{incident_id}` deletes the incident and associated investigation runs, preserves a deletion audit entry, and returns HTTP 204.

Incident creation requires `title` (3-200 chars), `description` (10-20,000 chars), and `affected_service` (1-120 chars); `severity` defaults to `medium`, and `status` defaults to `open`. Text is trimmed and whitespace-only input is rejected.

Paginated list responses have `items`, `total`, `page`, `page_size`, and `pages`.

## Dashboard

- `GET /dashboard/summary` returns counts for total, open/investigating, critical, and resolved incidents, severity distribution, and five most recent incidents.
- `GET /dashboard/activity?limit=10` returns recent incident audit events; limit is 1-50.

## Investigations

- `GET /investigations?page=1&page_size=20&status=completed&severity=high&q=payment` returns investigation runs with incident title, severity, and service.
- `GET /investigations/{investigation_id}` returns a run with incident context.
- `POST /incidents/{incident_id}/investigations` creates and queues a read-only investigation; returns HTTP 202. Returns 404 for an unknown incident, 409 if that incident already has a queued/running investigation, and 503 if the bounded local queue is full.
- `GET /investigations/{investigation_id}/status` returns persisted run status, current stage, per-stage states, error, and last update.
- `GET /investigations/{investigation_id}/report` returns the persisted structured report or HTTP 409 while no report is available.

Investigation statuses are `queued`, `running`, `completed`, `partial`, and `failed`. Version-2 reports contain finding IDs, evidence references, source excerpts, classifications, verification state, contradictions, unknowns, and stage diagnostics. A missing or rejected cause is null with confidence `none`, not filled with a fabricated cause. Confidence is qualitative, not a calibrated probability. Runs use a single-worker local thread pool and are not durable across process restarts. See [Investigation API](./INVESTIGATIONS.md) for request/response details and lifecycle behavior.

## Knowledge Base

- `POST /knowledge/documents` accepts multipart field `file` for PDF, TXT, or Markdown. It enforces extension/MIME agreement, a configurable size limit, and SHA-256 duplicate detection. Returns HTTP 201 and a document record with `processing`, `indexed`, or `failed` status; a processing failure is recorded in `processing_error`.
- `GET /knowledge/documents?page=1&page_size=20&status=indexed` returns paginated metadata. Page size is limited to 100.
- `GET /knowledge/documents/{document_id}` returns one document or HTTP 404.
- `GET /knowledge/documents/{document_id}/chunks?page=1&page_size=50` returns paginated extracted text and source metadata.
- `DELETE /knowledge/documents/{document_id}` removes the vector records and PostgreSQL document/chunk records, then removes the stored file. A vector-store error returns HTTP 503 without deleting metadata. The response includes a warning if local file cleanup fails after metadata deletion.
- `POST /knowledge/search` accepts `{"query":"...", "top_k":5, "document_id":"optional UUID"}` and returns matching chunks with source document, page/section, chunk UUID, and cosine similarity score. `top_k` is configurable and capped at 20.
- `GET /knowledge/health` checks the metadata database and Chroma collection and returns the configured model and vector count.

All routes are prefixed with `/api/v1`. Upload and indexing are synchronous; there is no background job or OCR support yet. The vector collection records its embedding model and dimension and rejects an incompatible configuration. Document reads and search are owner-scoped for Engineers and Viewers; only Admins can inspect knowledge-store health.

## Audit

Audit events include actor, outcome, limited metadata, and timestamp. Normal API users have
no update or delete endpoint for audit records. Cookie-authenticated write requests must
carry an allowed Origin; CORS origins are explicit and credentialed. Default request and
upload limits are 12 MiB and 10 MiB respectively. Authentication and write rate limits
are process-local; see [security documentation](../security/SECURITY.md) for limitations.

