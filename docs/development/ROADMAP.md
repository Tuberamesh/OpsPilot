# Implementation Roadmap

## Phase 1: Architecture and Planning

Produce architecture, data model, API, setup, requirements, and project structure.

## Phase 2: Project Foundation

Initialize Vite/React and FastAPI. Add base configuration, health endpoints, Docker Compose, and frontend-backend connectivity.

## Phase 3: UI and Core Backend

Implement the shell, dashboard, incident creation, incident persistence, migrations, and audit foundations.

## Phase 4: Document Ingestion and RAG Foundation

Implement PDF/TXT/Markdown ingestion, source-aware chunking, local embeddings, persistent vector storage, semantic retrieval, and the Knowledge Base UI. Keep Ollama and agent workflows out of this phase.

## Phase 5: AI Investigation Agents and MCP Integration

Implement the local Ollama/LangGraph investigation workflow, shared RAG and log evidence, restricted read-only SQL, persisted reports/status, and the separate stdio MCP server. This phase is implemented for local development; see [Development Status](../../DEVELOPMENT_STATUS.md) for actual verification and limitations.

## Phase 6: AI Evaluation, Investigation Reliability and Observability

Build a synthetic evaluation dataset and a runner for supplied model/retriever predictions; add deterministic citation grounding, abstention, bounded retries/timeouts, stage diagnostics, and evidence-aware reporting. The current worker remains in-process and is not durable; live-Qwen baselines and production acceptance thresholds remain unverified.

## Phase 7: Security and Production Preparation

Implement authentication and authorization, verify least-privilege database roles and audit controls, then add Dockerfiles, CI, deployment documentation, and production readiness checks.

## Phase 8: Final Release

Complete README, API documentation, screenshots, limitations, tests, and release instructions.

## 8 GB Mac Execution Strategy

1. Develop backend and frontend without Docker.
2. Use SQLite for isolated unit tests.
3. Start PostgreSQL only for integration work.
4. Start Ollama only for AI integration checks.
5. Keep ChromaDB embedded initially.
6. Run the smallest test scope first, then the complete suite.
7. Avoid unnecessary hosted services and background containers.

