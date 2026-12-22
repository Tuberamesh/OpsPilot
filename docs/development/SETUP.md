# Development Setup

## Prerequisites

- macOS
- Python 3.12
- Node.js 22.12 or newer
- Docker Desktop
- Ollama for local investigation inference

## Backend

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

Set the local owner, application, and investigation passwords in `.env`. The example
credentials are placeholders for development only. `DATABASE_URL` is the runtime role;
Alembic uses `MIGRATION_DATABASE_URL`; the investigation tool uses its separate
read-only `INVESTIGATION_DATABASE_URL`.

Start PostgreSQL:

```bash
docker compose up -d postgres
docker compose ps
```

Compose runs the role bootstrap script for a new PostgreSQL volume. If the volume already
exists, apply the role setup manually, and repeat it after migrations so the investigator
role receives its one table grant:

```bash
docker compose exec -T postgres sh /docker-entrypoint-initdb.d/10-opspilot-roles.sh
```

For an existing volume, keep the same `POSTGRES_USER` and `POSTGRES_PASSWORD` that
initialized it; changing those Compose values does not rename or reconfigure PostgreSQL
roles in an existing volume. Update `DATABASE_URL` to `opspilot_app`, add the new app and
investigator passwords, and set their URLs before starting the API.

Start the backend:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
alembic upgrade head
python scripts/create_admin.py
python scripts/verify_postgres_roles.py
uvicorn app.main:app --reload
```

Apply later schema changes with `alembic upgrade head`; the migration command uses
`MIGRATION_DATABASE_URL` while application runtime uses `DATABASE_URL`. Repeat the role
setup command after a schema upgrade, then run `alembic check` and the role verifier.
The bootstrap command interactively creates an administrator. Registration creates only
Engineer accounts. See [authentication and authorization](../security/SECURITY.md) and
[environment configuration](./CONFIGURATION.md) for the role matrix and production
requirements.

Seed only the clearly synthetic database evidence used by investigation examples:

```bash
python scripts/seed_investigation_demo.py
```

Check `OLLAMA_BASE_URL` and `OLLAMA_MODEL` in `.env` if the server is not using the defaults. The LLM service exposes a connection check, and inference failures are recorded as explicit stage errors. Do not start Ollama and heavyweight containers concurrently on an 8 GB machine unless needed for verification.

The first successful knowledge document upload downloads the configured Sentence Transformers model if it is not cached. This uses the local CPU and stores uploaded files in `data/uploads/` and persistent Chroma data in `data/chroma/`; neither service requires Docker. Keep the embedding model and dimension unchanged for an existing Chroma collection. To use a new model, configure a new `CHROMA_COLLECTION_NAME` rather than silently mixing vectors.

## Frontend

```bash
cd frontend
npm ci
npm run dev
```

The frontend health indicator calls `VITE_API_BASE_URL`, configured in `frontend/.env.local`. The backend allows only the local Vite development origins by default.

## Ollama

```bash
ollama pull qwen2.5:3b
ollama serve
```

Ollama and embedding model workloads should not run while large containers are active on an 8 GB Mac.

## Docker

PostgreSQL is the only service in the initial Compose stack. Its port is published on loopback only and its data is stored in the `postgres_data` named volume. Do not start PostgreSQL and Ollama concurrently unless required for integration testing.

## Verification

```bash
(cd backend && .venv/bin/python -m pytest)
(cd backend && .venv/bin/python -m pytest -m integration -s tests/test_investigation_real_model.py)
(cd frontend && npm test && npm run typecheck && npm run build && npm run lint)
```

The default pytest configuration excludes the opt-in live-Ollama test. The integration test uses real local Qwen inference, real sentence embeddings, a temporary Chroma collection, synthetic logs, and isolated SQLite. The readiness endpoint executes `SELECT 1` against the configured database. It returns HTTP 503 until the database is reachable.

Knowledge Base API routes are under `/api/v1/knowledge`. Uploads accept PDF, TXT, and Markdown files up to `MAX_UPLOAD_SIZE_BYTES` (10 MiB by default). Ingestion is synchronous: the upload response contains `indexed` or `failed` status and an error message when processing fails. Search input is sent as JSON to `POST /api/v1/knowledge/search`. Upload the synthetic runbooks in `docs/synthetic/` before expecting an investigation's RAG node to retrieve them; they are not auto-indexed.

Start an investigation from the incident details page or call `POST /api/v1/incidents/{incident_id}/investigations`, then poll `/api/v1/investigations/{investigation_id}/status` and fetch `/report`. The local worker is single-threaded and in-process.

The separate MCP server uses stdio. Configure an MCP client with the backend virtualenv Python executable, arguments `-m mcp_server.server`, and working directory `backend/`. A direct local smoke run is `cd backend && .venv/bin/python -m mcp_server.server`; it waits for an MCP client on stdin/stdout.

The `backend` test suite includes a real CPU embedding and temporary persistent Chroma retrieval test. The first run may download `sentence-transformers/all-MiniLM-L6-v2`; later runs use the model cache.

