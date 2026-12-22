# Architectural Decisions

## ADR-1: Local-first runtime

Use FastAPI, PostgreSQL, ChromaDB, Sentence Transformers, Ollama, and Qwen2.5:3b for the main local experience. External model providers are optional future integrations, not required for core functionality.

## ADR-2: LangGraph for bounded orchestration

LangGraph is used only to coordinate deterministic investigation nodes. It does not autonomously execute remediation or unrestricted database operations.

## ADR-3: PostgreSQL for application data

PostgreSQL is the source of truth for incidents, evidence, reports, users, and audit events. SQLite is limited to isolated test scenarios.

## ADR-4: ChromaDB for initial RAG

ChromaDB provides a lightweight embedded vector store. It can be replaced or externally hosted later without changing the ingestion API contract.

## ADR-5: Read-only SQL tool

Database investigation permits only a strict SELECT subset. The tool rejects mutations, multiple statements, disallowed tables, timeouts, and oversized result sets.

## ADR-6: Evidence classification

Every report finding has a stable ID, evidence references, source metadata and excerpt,
qualitative confidence class, claim classification, and verification status. Deterministic
post-model validation requires existing citations, lexical support, and no detected
contradiction. Root causes additionally require explicit causal language in cited evidence.
Unsupported claims are separated as unverified; legacy reports are conservatively withheld.
This intentionally trades recall for precision and is not a full semantic-entailment proof.

## ADR-7: React and Vite

React with TypeScript and Vite provides a maintainable local frontend without a monolithic framework.

## ADR-8: Stable local embedding model

Use `sentence-transformers/all-MiniLM-L6-v2` on CPU for initial semantic indexing. Its configured 384-dimensional normalized vectors are shared by ingestion and query; Chroma collection metadata records the model identifier and dimension, and configuration mismatch fails rather than mixing embeddings.

## ADR-9: Conservative root-cause gate

Do not treat a valid citation ID as evidence that the source supports a claim. Deterministic
validation runs outside the LLM, rejects unsupported causes, preserves contradictions, and
abstains when causal evidence is absent. No confidence percentage is exposed because the
qualitative classes are not calibrated probabilities.

## ADR-10: Lightweight local observability

Use investigation and incident UUIDs as correlation IDs, structured node-completion logs,
and persisted per-stage report metadata. Keep prompt and uploaded source contents out of
logs. This supports local diagnosis without introducing a metrics service or claiming
distributed tracing or durable work execution.

## ADR-11: Database-backed opaque browser sessions

Use Argon2 password hashes and random opaque `HttpOnly` session cookies. Persist only a
SHA-256 digest of each session token, with expiry and revocation timestamps. This avoids
returning bearer tokens to browser JavaScript while keeping logout and role-change
invalidation straightforward. Cookie-authenticated writes require an allowed origin;
production requires an explicit PostgreSQL URL, HTTPS CORS origins, and disabled public
registration.

## ADR-12: Owner-scoped access and conservative legacy visibility

Incidents, documents, and their derived investigations/reports are scoped by creator or
uploader in backend queries. Admins can access all records; other roles see only owned
resources. Existing records keep nullable owner IDs and are visible only to admins rather
than being silently assigned to an invented owner. MCP applies a configured active local
user identity; this is not remote identity federation or process isolation.

## ADR-13: Separate PostgreSQL runtime identities

Keep schema ownership and migrations out of the API process. Use a distinct runtime role
for application tables and a restricted read-only role for the investigation SQL tool.
The runtime role may append audit records but cannot update, delete, or truncate them; this
is not tamper-proof because the application can still insert events and database owners
can change the table. Grant defaults assume a dedicated OpsPilot database and are checked
by an operator-run verifier. Production credentials and grants require live deployment
verification.

## Trade-offs

- A 3B model has limited reasoning quality; schema validation and deterministic lexical checks can reject unsupported claims but do not prove general semantic entailment.
- ChromaDB's embedded mode is practical for local development but not a distributed production vector database.
- The embedding model is downloaded on first use and adds a local ML runtime dependency; inference is kept lazy and batch-limited for an 8 GB development machine.
- MCP adds a protocol boundary and operational complexity, but makes investigation tools reusable and auditable.

