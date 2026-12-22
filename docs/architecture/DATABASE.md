# Database Design

PostgreSQL is the application database. SQLAlchemy models define the schema, and Alembic migrations are the schema-management path. Isolated API and workflow tests use temporary SQLite databases. The read-only investigation tool uses the explicit table/column allowlist described below; it does not expose arbitrary database access.

## Implemented Tables

Migrations `0001` through `0004` create the incident, audit, knowledge, investigation,
user, and authentication schema. Migration `0004_auth_and_ownership` adds nullable owner
fields to preserve legacy data without inventing account ownership.

### users

- `id`: UUID primary key
- `email`: unique, normalized, maximum 254 characters
- `password_hash`: Argon2 password hash; plaintext is never stored
- `role`: constrained to `admin`, `engineer`, or `viewer`
- `is_active`: account access switch
- `created_at`: timezone-aware timestamp

### auth_sessions

- `id`: UUID primary key
- `user_id`: required foreign key to users, `ON DELETE CASCADE`
- `token_hash`: unique SHA-256 digest of a random opaque browser token
- `created_at`, `expires_at`, `revoked_at`: session lifecycle timestamps
- Index on `(user_id, expires_at)`

### incidents

- `id`: UUID primary key
- `title`: required, 3-200 characters
- `description`: required, 10-20,000 characters
- `severity`: constrained to `low`, `medium`, `high`, `critical`
- `status`: constrained to `open`, `investigating`, `resolved`, `closed`
- `affected_service`: required, 1-120 characters
- `created_by`: nullable foreign key to users, `ON DELETE SET NULL`
- `created_at`, `updated_at`: timezone-aware timestamps
- Indexes on `(status, created_at)` and `(severity, created_at)`

### investigations

- `id`: UUID primary key
- `incident_id`: required foreign key to incidents, `ON DELETE CASCADE`
- `requested_by`: nullable foreign key to users, `ON DELETE SET NULL`
- `status`: constrained to `queued`, `running`, `completed`, `partial`, or `failed`
- `started_at`: timezone-aware timestamp
- `completed_at`: nullable timezone-aware timestamp
- `summary`: nullable text
- `current_stage`, `stage_status`: current graph stage and JSON stage-state mapping
- `error`: explicit failure/partial outcome information
- `updated_at`: timezone-aware timestamp updated as execution progresses
- Indexes on `incident_id` and `(status, started_at)`, plus a partial unique index on `incident_id` while status is `queued` or `running`, preventing simultaneous active investigations for one incident.

This table implements the Phase 1 `investigation_runs` concept. The status endpoint returns the persisted stage map; a failed node is not represented as a successful stage.

### investigation_reports

- `id`: UUID primary key
- `investigation_id`: unique foreign key to `investigations`, `ON DELETE CASCADE`
- `schema_version`: report schema identifier (`2` for reports with evidence verification and stage telemetry; legacy reports remain readable conservatively)
- `report`: JSON structured report containing findings, evidence references, recommendations, confidence, and unresolved questions
- `created_at`: timezone-aware timestamp

The report is stored separately so that stage updates and the report can be read independently. The report contains evidence IDs/source metadata, not copies of vector embeddings.

### investigation_demo_records

- `id`: UUID primary key
- `scenario_key`, `service`, `record_type`: synthetic scenario identifiers
- `observed_at`: timezone-aware timestamp
- `details`: JSON demonstration evidence
- `created_at`: timezone-aware timestamp
- Unique constraint on `(scenario_key, service, record_type)` and index on `(service, observed_at)`

This table contains synthetic investigation fixtures only. The optional idempotent seed script is `backend/scripts/seed_investigation_demo.py`; it is not populated by migrations. Do not treat these rows as production telemetry.

### audit_logs

- `id`: UUID primary key
- `actor_id`: nullable foreign key to users, `ON DELETE SET NULL`
- `incident_id`: nullable foreign key to incidents, `ON DELETE SET NULL`
- `action`, `resource_type`, `resource_id`, and `outcome`
- `details`: JSON object
- `created_at`: timezone-aware timestamp
- Indexes on `incident_id` and `(resource_type, created_at)`

The nullable relationships preserve audit events if the actor or incident is later
deleted. This is the Phase 3 implementation of the Phase 1 `audit_events` concept.

### documents

- `id`: UUID primary key
- `original_filename`: sanitized basename supplied by the uploader
- `uploaded_by`: nullable foreign key to users, `ON DELETE SET NULL`
- `media_type`, `file_extension`, `size_bytes`
- `checksum`: unique SHA-256 digest used to reject duplicate uploads
- `status`: constrained to `processing`, `indexed`, or `failed`
- `storage_path`: generated UUID-based local storage path, never based on the submitted filename
- `embedding_model`: model identifier used for indexing
- `chunk_count`, `processing_error`
- `created_at`, `updated_at`: timezone-aware timestamps
- Index on `(status, created_at)`

### document_chunks

- `id`: UUID primary key; the UUID is also the corresponding Chroma vector record ID
- `document_id`: required foreign key to `documents`, `ON DELETE CASCADE`
- `chunk_index`: stable order within the document; unique with `document_id`
- `text`: extracted chunk body
- `page_number`, `section`, `source_start`, `source_end`, `source_metadata`: source provenance
- `created_at`: timezone-aware timestamp
- Index on `document_id`

PostgreSQL is the source of truth for document metadata, extracted text, chunk order, and citations. ChromaDB stores the vectors and query metadata; vector values are not duplicated in PostgreSQL. Both document tables are added by migration `0002_knowledge_documents`. Migration `0003_investigation_execution` adds persisted workflow state, reports, synthetic database evidence, and active-run protection.

## Deliberate Schema Boundaries

- Legacy incident/document rows have null owner fields and are administrator-only until explicitly reassigned. Deleting a user sets ownership/actor references to null; non-admins cannot then see those resources.
- Attachments and separate normalized evidence/finding tables are not created. Investigation reports are stored as versioned JSON in `investigation_reports`, with source IDs, classifications, supporting excerpts, uncertainty, and stage metadata included in the report. Schema version 2 uses the existing JSON column, so no relational migration was required; legacy reports are marked unverified by response validation.
- Incident deletion cascades associated investigation runs; audit rows are preserved with `incident_id` cleared.
- Document deletion cascades stored chunk records; vector and uploaded-file cleanup are coordinated by the knowledge service.

## Migrations

From `backend/`:

```bash
alembic upgrade head
alembic downgrade -1
alembic check
```

Alembic uses `MIGRATION_DATABASE_URL` when set and otherwise falls back to
`DATABASE_URL` for backwards-compatible local setups. Production deployments should
provide migration credentials only to Alembic, not to the API process.

The application runtime uses a non-owner `DATABASE_URL`. Investigation SQL uses
`INVESTIGATION_DATABASE_URL`, which production configuration requires to use a distinct
PostgreSQL role. The provided role bootstrap grants the application role access to the
OpsPilot tables but not `alembic_version`; it allows only SELECT and INSERT on `audit_logs`.
The investigator role receives SELECT on `investigation_demo_records` only, with no
access to incidents, reports, users, documents, or audit rows. Run the provisioning script
after migrations to apply the table-specific grant, and run
`backend/scripts/verify_postgres_roles.py` to check the live grants.

The grants revoke PUBLIC database/schema access, deny the app and investigator roles
database CREATE/TEMP and schema CREATE, and grant only schema USAGE. They assume a
dedicated OpsPilot database and the `public` schema; do not share that schema with
unrelated applications. New tables are not granted automatically: update the provisioning
allowlist and rerun it after migrations that add tables. Table ownership and schema changes
belong to the migration/owner credential. PostgreSQL roles, grants, and the verifier have
not been exercised against a live server in this environment.

