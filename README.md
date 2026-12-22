# OpsPilot

OpsPilot is an AI-powered incident investigation and root cause analysis platform. It helps engineering teams correlate incident descriptions, application logs, technical documentation, and read-only database evidence.

The initial release is a local-first, source-grounded application designed to distinguish confirmed evidence, possible causes, and unknown information. It does not perform destructive remediation automatically.

## Documentation

- [Architecture](docs/architecture/ARCHITECTURE.md)
- [Technical decisions](docs/architecture/DECISIONS.md)
- [Database design](docs/architecture/DATABASE.md)
- [RAG architecture](docs/architecture/RAG.md)
- [AI integration](docs/architecture/AI.md)
- [LangGraph workflow](docs/architecture/LANGGRAPH.md)
- [MCP tools](docs/architecture/MCP.md)
- [Security and access control](docs/security/SECURITY.md)
- [Environment configuration](docs/development/CONFIGURATION.md)
- [Deployment and operational security](docs/development/DEPLOYMENT.md)
- [API contracts](docs/api/CONTRACTS.md)
- [Investigation API](docs/api/INVESTIGATIONS.md)
- [AI evaluation](docs/evaluation/AI_EVALUATION.md)
- [Observability](docs/observability/OBSERVABILITY.md)
- [Development setup](docs/development/SETUP.md)
- [Implementation roadmap](docs/development/ROADMAP.md)
- [Development status](DEVELOPMENT_STATUS.md)
- [Task checklist](TASKS.md)

## Core Principles

- Evidence before conclusions
- Read-only investigation tools
- Human approval for future actions
- Local-first AI with a configurable Ollama endpoint
- Real backend data instead of fabricated dashboard metrics
- Synthetic demonstration data clearly labeled as synthetic

## Current Foundation

Phase 7 builds on Phase 6's evidence-grounded investigation workflow with Argon2 password
hashing, revocable database-backed cookie sessions, backend role/ownership enforcement,
restricted audit access, protected MCP identity, request hardening, and authenticated UI.
Investigation execution remains an in-process local worker; this is not a production-ready
service.

### Local Setup

Prerequisites: Python 3.12, Node.js 22.12 or newer, npm, and Docker Compose for PostgreSQL. Docker is not required for ChromaDB or the embedding pipeline.

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

Edit `.env` and set local owner, application, and investigation passwords. `DATABASE_URL`
uses the application role, `MIGRATION_DATABASE_URL` is used only by Alembic, and
`INVESTIGATION_DATABASE_URL` uses the SQL tool's separate read-only role. The example
values are development placeholders, not production credentials.

Install and start Ollama separately from Docker:

```bash
ollama pull qwen2.5:3b
ollama serve
```

Ollama and the embedding model run locally. The first RAG indexing request may download `sentence-transformers/all-MiniLM-L6-v2`; keep the configured embedding model and dimension unchanged for an existing Chroma collection.

Embedding runs locally on CPU; the configured model and 384-dimensional vectors are fixed for the Chroma collection. Keep the same `EMBEDDING_MODEL` and `EMBEDDING_DIMENSION` for an existing collection. Uploads and Chroma data are stored under the ignored `data/` directory.

Start PostgreSQL in one terminal:

```bash
docker compose up -d postgres
docker compose ps
```

Run database migrations from another terminal:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
docker compose exec -T postgres sh /docker-entrypoint-initdb.d/10-opspilot-roles.sh
python scripts/verify_postgres_roles.py
python scripts/create_admin.py
uvicorn app.main:app --reload
```

The bootstrap command prompts for an administrator email and password. Sign in at the
frontend or register an Engineer account if local self-registration is enabled. Public
registration cannot create privileged roles. Keep API and frontend on the same host
(`localhost` or `127.0.0.1`) for the host-only authentication cookie.

Start the frontend in a third terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the Vite URL printed in the terminal. The header health indicator calls the FastAPI `/api/v1/health` endpoint. PostgreSQL is bound to `127.0.0.1:54329` by default and is not exposed on non-loopback interfaces. Dashboard metrics and pages query the backend; they do not use seeded or hardcoded incident data.

### Health Endpoints

- `GET http://127.0.0.1:8000/api/v1/health` — application health and version
- `GET http://127.0.0.1:8000/api/v1/health/live` — process liveness
- `GET http://127.0.0.1:8000/api/v1/health/ready` — database readiness (`503` when unavailable)
- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`,
  `GET /api/v1/auth/me` — account and session endpoints
- `GET/POST/PATCH /api/v1/admin/users` — administrator-only user management
- `GET /api/v1/audit-events` — administrator-only, read-only audit access
- `GET/POST/PATCH/DELETE /api/v1/incidents` — incident CRUD
- `GET /api/v1/dashboard/summary` and `/api/v1/dashboard/activity` — data-backed dashboard
- `GET /api/v1/investigations` and `/api/v1/investigations/{id}` — investigation history
- `POST /api/v1/incidents/{incident_id}/investigations` — queue one local read-only incident investigation (HTTP 202)
- `GET /api/v1/investigations/{id}/status` and `/report` — persisted progress and structured report
- `POST /api/v1/knowledge/documents` — upload a PDF, TXT, or Markdown document
- `GET /api/v1/knowledge/documents` and `/api/v1/knowledge/documents/{id}` — list and inspect documents
- `GET /api/v1/knowledge/documents/{id}/chunks` — inspect extracted, indexed chunks
- `DELETE /api/v1/knowledge/documents/{id}` — remove document metadata, chunks, vectors, and stored file
- `POST /api/v1/knowledge/search` — retrieve semantically relevant chunks and their source references
- `GET /api/v1/knowledge/health` — administrator-only database and vector collection health

See [API contracts](docs/api/CONTRACTS.md) and [database design](docs/architecture/DATABASE.md) for request, response, and schema details.

The synthetic operational runbooks in [docs/synthetic/](docs/synthetic/) and JSONL logs in `data/sample_logs/` are demonstration-only. Run `python scripts/seed_investigation_demo.py` from `backend/` to seed synthetic database evidence. Runbooks are not ingested automatically; upload them from the Knowledge Base page before starting an investigation that should use technical-document retrieval.

Start a read-only investigation from an incident details page or call `POST /api/v1/incidents/{incident_id}/investigations`. Runs execute in a single-worker, bounded in-process queue; poll the status endpoint and then fetch the report. Investigations do not restart services, modify databases, or apply recommendations.

### MCP Server

The stdio MCP server is separate from FastAPI. Set `MCP_USER_ID` to an existing active user
UUID in the backend environment, then from `backend/`, activate the virtual environment and run:

```bash
source .venv/bin/activate
python -m mcp_server.server
```

Configure an MCP host to launch that command from the `backend/` directory. It exposes only application-log search, indexed-document search, incident details, and allowlisted read-only database queries. The stdio protocol, tool discovery, and a tool invocation are covered by `backend/tests/test_mcp_server.py`.

### Tests and Build

```bash
(cd backend && .venv/bin/python -m pytest -q)
(cd backend && .venv/bin/python -m pytest -m integration -s tests/test_investigation_real_model.py)
(cd backend && .venv/bin/python -m app.evaluation.runner --output /tmp/opspilot-evaluation.json)
(cd backend && MIGRATION_DATABASE_URL=sqlite+pysqlite:////tmp/opspilot-migration-check.sqlite .venv/bin/alembic upgrade head)
(cd backend && MIGRATION_DATABASE_URL=sqlite+pysqlite:////tmp/opspilot-migration-check.sqlite .venv/bin/alembic check)
(cd frontend && npm test)
(cd frontend && npm run typecheck)
(cd frontend && npm run build)
(cd frontend && npm run lint)
```

Compose stores database state in the named `postgres_data` volume. Use `docker compose down` to stop services without removing that data.

The evaluation runner writes `metrics: null` when no prediction file is supplied; this avoids inventing model or retrieval scores. A real prediction file can be evaluated with `python -m app.evaluation.runner --predictions <file> --output <result.json>`. The live Qwen test is separate and runs only when Ollama and `qwen2.5:3b` are available. See [AI evaluation](docs/evaluation/AI_EVALUATION.md), [observability](docs/observability/OBSERVABILITY.md), and [Development Status](DEVELOPMENT_STATUS.md) for verified results and limitations.

## Known Limitations

- Investigation execution is local and in-process; a process restart can interrupt a run. Orphaned queued/running runs are marked failed when polled after the stale-worker grace period and are not resumed.
- Deterministic lexical/causal checks reject unsupported claims and abstain without causal evidence, but are not general semantic entailment and can miss paraphrases or subtle contradictions.
- The MCP SQL tool has an explicit table/column/function allowlist, row cap, timeout, read-only transaction, and query audit record. It is not a substitute for production database credentials and authorization.
- Scanned/image-only PDFs are rejected because OCR is not enabled. Supported document processing currently runs synchronously in the upload request.
- Authentication uses database-backed opaque cookie sessions, Argon2 password hashes,
  backend role dependencies, and owner-scoped resource queries. See
  [Security and access control](docs/security/SECURITY.md).
- Security controls are not a production-readiness claim: rate limits are process-local,
  MCP identity comes from local process configuration, and TLS/reverse-proxy behavior,
  PostgreSQL role grants, audit retention, backups, and deployment hardening still
  require verification. The local role bootstrap and verifier are implementation aids,
  not live PostgreSQL verification.
- Backend tests use isolated SQLite databases. Docker-managed PostgreSQL runtime remains unverified in this environment.
- Incident deletion cascades investigation runs; audit history is retained with the deleted resource ID and no incident foreign key.

## Current Phase

Phase 7 and Phase 7.1 — security controls and operational role/deployment guidance are
implemented locally; production infrastructure remains unverified. See
[Development Status](DEVELOPMENT_STATUS.md) for exact results and limitations. Phase 8
has not been started.

