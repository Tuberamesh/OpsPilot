# OpsPilot Task Checklist

## Phase 1: Architecture and Planning

- [x] Inspect the empty workspace
- [x] Create architecture documentation
- [x] Define functional and non-functional requirements
- [x] Define database schema
- [x] Define API contracts
- [x] Create implementation roadmap
- [x] Create development setup documentation
- [x] Create initial project structure

## Phase 2: Project Foundation

- [x] Initialize frontend
- [x] Initialize FastAPI backend
- [x] Configure environment variables
- [x] Configure PostgreSQL
- [x] Configure Docker Compose
- [x] Establish frontend-backend connectivity
- [x] Add health endpoints, session management, and automated tests
- [ ] Run PostgreSQL with Docker Compose and verify live database readiness (Docker unavailable in the implementation environment)

Phase 2 implementation is in place. Phase 2 runtime verification remains open until the Compose-managed database can be started and checked.

## Phase 3: UI and Core Backend

- [x] Build application shell
- [x] Implement data-backed dashboard
- [x] Implement incident creation
- [x] Implement incident APIs
- [x] Add SQLAlchemy models and Alembic migrations
- [x] Implement investigation history and incident details
- [x] Add backend and frontend integration tests

Phase 3 implementation and local verification are complete. PostgreSQL Compose runtime remains unverified because Docker is unavailable.

## Phase 4: Document Ingestion and RAG Foundation

- [x] Add document and chunk metadata models with an Alembic migration
- [x] Implement bounded PDF, TXT, and Markdown upload and extraction
- [x] Add checksum duplicate detection, generated storage paths, and processing status
- [x] Implement configurable chunking with page/heading provenance
- [x] Add real CPU embeddings and persistent Chroma vector storage
- [x] Implement semantic retrieval, source metadata filtering, and vector consistency recovery
- [x] Add versioned knowledge document, chunk, search, and health endpoints
- [x] Build API-backed Knowledge Base upload, search, status, and delete UI
- [x] Add synthetic operations runbooks and document the RAG architecture
- [x] Verify backend/frontend suites, model retrieval, migrations, and local browser integration

Phase 4 implementation and verification are complete. Docker-managed PostgreSQL remains unverified because Docker is unavailable.

## Phase 5: MCP and Investigation

- [x] Integrate Ollama structured inference with configurable model, endpoint, timeout, and response validation
- [x] Implement the controlled LangGraph intake, parallel evidence branches, analysis, and report workflow
- [x] Reuse the Phase 4 RAG retriever for investigation and MCP queries
- [x] Add bounded synthetic JSONL log search and deterministic pattern detection
- [x] Add read-only, allowlisted, parameterized, audited SQL investigation
- [x] Implement and test the standalone stdio MCP server and its four read-only tools
- [x] Add investigation start/status/report APIs and persistent stage/report data
- [x] Add the investigation progress and evidence-backed report UI
- [x] Verify mocked scenarios, failure handling, MCP transport, migrations, frontend, and a real local Qwen investigation

Phase 5 implementation and verification are complete for the local development scope. PostgreSQL Compose runtime, authentication, and authorization remain unverified or unimplemented; see [Development Status](DEVELOPMENT_STATUS.md).

## Phase 6: AI Evaluation, Investigation Reliability and Observability

- [x] Add a versioned synthetic dataset covering ten investigation and retrieval scenarios
- [x] Add a runner for reproducible retrieval and investigation metrics from supplied predictions
- [x] Add deterministic citation, content-support, contradiction, causal-grounding, and abstention validation
- [x] Add regressions for the unsupported upstream-service hypothesis and legacy report recovery
- [x] Add bounded model retries, node timeouts, terminal state guards, duplicate protection, and idempotent report persistence
- [x] Add structured node timing, error categories, retry counts, model IDs, evidence counts, chunk IDs, and report timeline
- [x] Display evidence source excerpts, classifications, contradictions, unknowns, stage failures, and qualitative uncertainty
- [x] Document evaluation, observability, architecture decisions, and in-process execution limitations
- [ ] Run updated end-to-end Qwen evaluation and record metrics (Ollama server unavailable in this environment)
- [ ] Implement a persistent worker/queue for restart-surviving execution (not claimed or implemented in this phase)
- [ ] Establish numeric model acceptance thresholds from real baselines (no real prediction baseline is available)

## Phase 7: Security and Production Preparation

- [x] Inspect the existing security boundaries and preserve the enclosing Git repository
- [x] Add Argon2 password hashing, opaque expiring sessions, login, registration, and logout
- [x] Add Admin, Engineer, and Viewer role dependencies and administrator user management
- [x] Add owner-scoped incident, investigation, report, and knowledge access
- [x] Add audit actor/outcome fields, restricted read-only audit endpoints, and security events
- [x] Restrict MCP identity and preserve the SQL allowlist/read-only execution boundary
- [x] Add request-size caps, auth/write rate limits, exact-origin CORS/CSRF checks, and secure headers
- [x] Add authenticated frontend routes, role-aware controls, login/registration, and logout
- [x] Add migration `0004_auth_and_ownership`, auth/RBAC/isolation tests, and security documentation
- [ ] Prepare reviewed demonstration accounts and sample resources
- [ ] Verify Docker-managed PostgreSQL, reverse-proxy/TLS behavior, and production deployment
- [ ] Configure and verify production least-privilege database credentials and operational audit retention
- [ ] Add/verify deployment automation and external dependency/security scanning
- [ ] Complete an independent threat review before exposing the service to untrusted networks

Phase 7's local implementation is in place, but the open deployment and operational checks
mean production readiness is not established. Phase 8 has not been started.

## Phase 7.1: Operational Security and Deployment Verification

- [x] Inspect database roles, auth/RBAC, ownership, MCP/SQL restrictions, audit access,
  proxy assumptions, and in-process investigation recovery
- [x] Add separate runtime, investigation, and migration connection configuration
- [x] Add PostgreSQL role provisioning and live privilege-verification tooling
- [x] Enforce distinct production investigation credentials and reject DEBUG logging
- [x] Document TLS/proxy trust, one-process limits, role setup, audit retention, and
  deployment boundaries
- [x] Add focused configuration and role-policy tests
- [ ] Run PostgreSQL role provisioning and verifier against a live isolated PostgreSQL DB
- [ ] Verify Compose startup, migrations, TLS/reverse-proxy behavior, backups, and restore
- [ ] Select an audit retention/archive policy and verify operational access controls
- [ ] Perform independent threat review before exposing the service to untrusted networks

Phase 7.1 code and documentation are implemented locally. PostgreSQL, Docker, proxy/TLS,
and production deployment behavior remain unverified. Phase 8 has not been started.

## Phase 8: Final Release

- [ ] Complete documentation
- [ ] Run full test suite
- [ ] Verify local setup
- [ ] Prepare release notes

