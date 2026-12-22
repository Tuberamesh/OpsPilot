# Development Status

## Current Phase

Phase 7 - Security, Authentication, Authorization and Production Hardening
(local implementation in place; production and operational verification remain open).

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

See [TASKS.md](TASKS.md) for open verification work. Phase 8 has not been started.

