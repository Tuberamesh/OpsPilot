# OpsPilot Architecture

## Problem Statement

Incident responders need to correlate incident descriptions, logs, documentation, database records, and operational context without inventing conclusions or performing unsafe changes.

## Solution

OpsPilot separates deterministic investigation tools from the language-model workflow. Logs and databases provide evidence; RAG retrieves source context; a LangGraph workflow coordinates steps; a deterministic grounding layer validates claims before reports distinguish confirmed findings, supported and unverified hypotheses, contradictions, and unknowns.

## Implemented Local Architecture

```text
React/Vite
  -> FastAPI REST API
       -> opaque cookie-session authentication and centralized RBAC
       -> owner-scoped incidents, investigations, reports, and knowledge access
       -> administrator-only user and audit APIs
       -> incident, knowledge, and investigation APIs
       -> bounded local investigation runner
            -> LangGraph workflow
                 -> incident intake
                 -> parallel log / RAG / read-only SQL branches
                 -> evidence correlation and report
       -> PostgreSQL metadata, incident data, reports, and stage state
       -> shared retrieval service -> ChromaDB + Sentence Transformers
       -> Ollama structured inference (Qwen2.5:3b by default)

Separate MCP stdio process
  -> the same configured log, RAG, incident, and read-only SQL services
```

## Module Responsibilities

- `frontend`: Dashboard, investigations, evidence, knowledge base, reports, and settings.
- `backend/app/api`: HTTP routes and request/response validation.
- `backend/app/models`: SQLAlchemy persistence models.
- `backend/app/schemas`: Pydantic API schemas.
- `backend/app/services`: Application use cases and orchestration.
- `backend/app/agents`: LangGraph nodes and workflow definitions.
- `backend/app/tools`: Log, documentation, metadata, and SQL tools.
- `backend/app/rag`: Ingestion, chunking, embeddings, and retrieval.
- `backend/app/database`: Session and migration configuration.
- `backend/app/core`: Environment validation, password/session security, errors, and request hardening.
- `backend/mcp_server`: Separate stdio MCP server exposing selected read-only tools.
- `data`: Synthetic logs, documents, scenarios, uploads, and local vector data.

## Workflow

The incident workflow is deterministic and bounded:

1. Create or ingest an incident.
2. Validate and classify incident metadata.
3. Analyze uploaded logs.
4. Retrieve relevant technical documentation.
5. Execute approved, SELECT-only database queries against the demonstration database.
6. Validate citations, claim support, contradictions, and causal language outside the model.
7. Abstain when evidence does not establish a cause; keep unverified claims separate.
8. Generate a report with source excerpts, qualitative confidence and a stage timeline.
9. Persist investigation state, report and audit events.

## Non-Functional Requirements

- API validation and structured errors
- Role-based access control
- SQL allowlisting and SELECT-only enforcement
- Query timeout and maximum row count
- Audit trail for reads and approvals
- Responsive and accessible UI
- Structured logs and trace identifiers
- Testable local setup using SQLite where appropriate
- Docker Compose for PostgreSQL and application services
- No secret values in frontend code or application logs

## Implemented Knowledge and Investigation

The Knowledge Base ingests PDF, TXT, and Markdown documents into PostgreSQL metadata/chunk records and a local persistent Chroma collection. The Knowledge API, LangGraph workflow, and MCP documentation search share the same retrieval implementation; there is no second indexing pipeline.

The investigation graph persists its stage state and versioned structured report in PostgreSQL. Logs are read from the configured JSONL directory. Database investigations run through the restricted SQL tool; recommendations are informational only and are never executed. Deterministic grounding validation is conservative lexical/causal checking, not general semantic entailment. The worker remains bounded and in-process rather than durable. See [AI integration](./AI.md), [LangGraph workflow](./LANGGRAPH.md), [MCP tools](./MCP.md), [RAG architecture](./RAG.md), [AI evaluation](../evaluation/AI_EVALUATION.md), and [observability](../observability/OBSERVABILITY.md).

Authentication uses opaque database-backed cookie sessions; backend dependencies enforce
the Admin, Engineer, and Viewer role matrix, and data queries enforce ownership. MCP uses
an explicitly configured local user identity and remains a trusted-process interface.
This is a local security baseline, not a production deployment certification. See
[security and access control](../security/SECURITY.md).

