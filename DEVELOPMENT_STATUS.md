# Development Status

## Current Phase

Phase 7/7.1 - Security controls and operational role/deployment guidance are implemented
locally; production and infrastructure verification remain open.

## Last Verified

2026-12-15 - Phase 7 backend and frontend regression suites, frontend typecheck/build/lint,
and SQLite migration round-trip. See Phase 7 verification below for exact current results.

## Completed

### Phases 1-5

- Implemented the FastAPI/React application, incident and knowledge APIs, PostgreSQL models
  and migrations, document ingestion, persistent Chroma retrieval, and the Knowledge Base UI.
- Added local Ollama structured inference, the controlled LangGraph workflow, bounded JSONL
  log search, shared RAG retrieval, restricted read-only SQL, persisted investigation
  reports/status, and the separate stdio MCP server.
- Added the initial evidence/report UI and a Phase 5 real-Qwen integration test.

### Phase 6

- Added deterministic post-LLM grounding checks for reference existence, claim terms,
  contradictions, supported hypotheses, and explicit causal evidence before publishing a
  root cause. The Phase 5 unsupported upstream-service hypothesis now appears only as an
  explicitly unverified claim or is withheld; it cannot be accepted as a supported cause.
- Added stable finding IDs, evidence/source references and excerpts, classifications,
  verification state, qualitative confidence, unknown information, and contradictory
  evidence. Legacy reports are read conservatively and old root causes are withheld.
- Added ten synthetic evaluation cases and a runner for RAG precision/recall/ranking,
  classification, evidence extraction, root-cause accuracy, unsupported claim rate,
  abstention, source attribution, and report completeness. The runner requires supplied
  predictions and does not fabricate scores or invoke a model.
- Added bounded retry for selected transient model errors, asynchronous LangGraph node
  timeouts, terminal state transition guards, stale-run failure recovery, duplicate
  execution protection, and idempotent report persistence.
- Added correlated structured stage logs and a version-2 report timeline containing
  duration, retry count, error category, model identifier, evidence counts, and retrieved
  chunk IDs. The frontend displays evidence excerpts, claim classification, contradictions,
  missing information, stage diagnostics, and abstention.
- Kept Qwen, embedding model, vector collection, chunking, and retrieval configuration
  unchanged; existing indexed documents do not need re-embedding.

## Phase 6 Verification (Historical)

- **Backend default suite at Phase 6 completion:** `80 passed, 2 deselected` with
  `cd backend && .venv/bin/python -m pytest -q`.
- **Opt-in local-model integrations:** `2 skipped` with
  `cd backend && .venv/bin/python -m pytest -m integration -s`. Both skips report
  `LLMUnavailable` because Ollama was not running. No Phase 6 Qwen score or updated live
  investigation result is claimed.
- **Deterministic regressions:** Included in the passing backend suite: unsupported upstream
  claim, citation validation, abstention, contradictory evidence, no evidence, legacy
  report withholding, retries, node timeout/late result protection, persistence, and
  synthetic metric calculations.
- **Evaluation runner:** Emitted a valid machine-readable `not_evaluated` result with
  `metrics: null` when run without predictions. The metric unit tests use controlled inputs
  to verify formulas; those are not model/retriever performance results.
- **Frontend at Phase 6 completion:** `12 passed`; `npm run typecheck`, `npm run build`,
  and `npm run lint` passed.
- **Migrations:** SQLite upgrade, downgrade, re-upgrade, and `alembic check` passed with no
  model/schema drift.
- **Docker/PostgreSQL runtime:** Not verified; Docker CLI is unavailable.
- **Ruff:** Not available; no Ruff run is claimed.
- **Historical Qwen evidence:** The Phase 5 run documented in
  [AI integration](docs/architecture/AI.md) produced the unsupported hypothesis that
  motivated this change. It is historical raw-model output, not a Phase 6 report.

## Limitations and Open Phase 6 Work

- Grounding uses conservative deterministic lexical/causal checks, not a general
  semantic-entailment model. It can reject valid paraphrases and may miss subtle
  contradictions. Human review remains necessary.
- Ollama and retrieval quality were not benchmarked in this environment. No numeric
  acceptance threshold is claimed without real prediction baselines.
- The worker remains a single-process bounded in-memory thread pool, not durable background
  execution. A process restart can interrupt work; stale runs are marked failed on a later
  poll and are not resumed. A timed-out synchronous Python thread cannot be forcibly killed.
- PostgreSQL Compose operation and production database privileges remain unverified.
- Synthetic investigation database records and runbooks are demonstration data only;
  runbooks require explicit ingestion. OCR is not supported and uploads are processed
  synchronously.

## Phase 7 Implementation

- Added Argon2 password hashing, Pydantic credential validation, Engineer-only public
  registration, opaque random session cookies, token-hash persistence, session expiry,
  logout revocation, and an interactive administrator bootstrap script.
- Added Admin/Engineer/Viewer dependencies, administrator-only account and audit routes,
  session revocation after role/account changes, and owner-scoped incident, investigation,
  report, document, and RAG access. Legacy ownerless records are restricted to admins.
- Added audit actors/outcomes for security and sensitive operations, cookie CSRF Origin
  checks, explicit credentialed CORS, authentication and write rate limits, request-body
  limits, secure headers, and production configuration validation.
- Restricted MCP calls to a configured active local user and maintained read-only,
  row-limited SQL access to the synthetic investigation table.
- Added frontend login/registration, protected routes, role-aware controls, logout,
  session-expiration handling, and administrator user management.
- Added migration `0004_auth_and_ownership` and documented the role matrix, configuration,
  ownership rules, and known deployment limitations. See [security documentation](docs/security/SECURITY.md).

## Phase 7 Verification

- **Backend:** `94 passed, 2 deselected` with `cd backend && .venv/bin/python -m pytest -q`.
  This includes authentication, role escalation prevention, cross-user incident/report/
  document isolation, session expiry/revocation, rate limiting, request-size, CORS/security
  header checks, SQL/MCP restrictions, and existing RAG/LangGraph/grounding regressions.
- **Frontend:** `15 passed`; `npm run typecheck`, `npm run build`, and `npm run lint`
  completed successfully with no lint warnings. Frontend auth behavior is verified through
  mocked API/component tests; a live browser-to-API session was not separately exercised.
- **Migrations:** SQLite `upgrade head`, `downgrade -1`, `upgrade head`, and `alembic check`
  passed; no new model/schema operations were detected.
- **PostgreSQL/Docker and production ingress:** Not runtime-verified. Docker Compose,
  PostgreSQL privileges, reverse-proxy TLS, and production deployment are not claimed.
- **Live Qwen:** `1 skipped` with
  `cd backend && .venv/bin/python -m pytest -m integration -s tests/test_investigation_real_model.py`;
  the local Ollama server was unavailable (`LLMUnavailable`). No real-model result is claimed.

## Remaining Limitations

- Authentication is cookie-based and database-backed; password recovery, MFA, email
  verification, automatic expired-session cleanup, and a distributed rate limiter are
  not implemented.
- Rate limiting is in-process/per-worker. MCP trusts the local configured `MCP_USER_ID`
  and does not provide remote identity federation or protection from a hostile process
  running as the same OS user.
- Investigation execution remains an in-process bounded worker. It is not durable across
  process restarts.
- Security controls have not undergone an independent threat assessment. PostgreSQL
  least-privilege deployment, Docker/reverse-proxy operation, audit retention, backups,
  and production monitoring need deployment-specific verification.

## Phase 7.1 Operational Security Review

### Findings and changes

- The local Compose database's `POSTGRES_USER` was also used by application and migration
  connections. The investigation SQL tool fell back to the application URL when its
  separate URL was unset. Added separate runtime, investigation, and migration URLs,
  PostgreSQL role bootstrap, and an operator-run live privilege verifier.
- The provisioning script grants the runtime role access only to named OpsPilot tables,
  revokes access to `alembic_version`, and limits its `audit_logs` grant to SELECT/INSERT.
  The investigator role receives SELECT on the synthetic `investigation_demo_records`
  table only. The live verifier rejects ownership/elevated grants and future tables are
  not granted automatically; these controls have not yet been applied or verified against
  a live database.
- Production settings now require the explicit investigator URL to use a distinct role
  on the same PostgreSQL database and reject DEBUG logging. Production already rejected
  public registration and insecure cookies; regression tests now cover those existing
  controls. Alembic now prefers `MIGRATION_DATABASE_URL`, keeping migration credentials
  separable from runtime.
- Added deployment guidance for database role provisioning, reverse-proxy header trust,
  TLS termination, one-process limits, audit retention, and unsupported production claims.
  Audit retention remains an explicit operator decision; there is no automatic purge or
  tamper-proof archive.
- No implementation was added for durable worker execution, distributed rate limiting,
  TLS termination, or production hosting. The existing worker and request limiter remain
  process-local.

### Phase 7.1 verification

- **Backend:** `102 passed, 1 skipped, 2 deselected` with
  `cd backend && .venv/bin/python -m pytest -q`. The skipped test is the optional live
  PostgreSQL role check; the two deselected tests are opt-in integrations.
- **Frontend:** `15 passed`; TypeScript typecheck, production build, and lint passed.
- **Migrations:** SQLite upgrade, downgrade, re-upgrade, and `alembic check` passed.
  Offline PostgreSQL SQL generation also succeeded with a percent-encoded migration URL;
  no PostgreSQL connection was made by that check.
- **Configuration and tooling:** PostgreSQL role-policy and production config tests
  passed; provisioning shell syntax, Compose YAML parsing, and `git diff --check` passed.
- **Unavailable checks:** Docker is unavailable and `pg_isready` found no PostgreSQL
  server. Live role grants, Compose startup, migrations on PostgreSQL, reverse-proxy/TLS,
  backup/restore, production ingress, and audit retention behavior remain unverified.
  Ruff is not installed. No claim of production readiness is made.

### Remaining operational risks

- A PostgreSQL owner/superuser can still alter or delete audit events; a compromised app
  can append misleading events. Retention, archive, and restore policies are unset.
- Role provisioning is not applied to an existing database until an operator runs the
  script and checks grants. Existing role ownership or unexpected grants require live
  database review; the verifier intentionally fails for unapproved access.
- Deployment must keep migration credentials out of the API process and run one API
  process/worker. The app has no proxy configuration, durable queue, or distributed
  limiter, and the frontend still needs separate secured production hosting.
- Independent threat review and real infrastructure verification are outstanding.

See [TASKS.md](TASKS.md) for open verification work. Phase 8 has not been started.

