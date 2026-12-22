# Required Dependencies

## Backend

| Dependency | Purpose |
|---|---|
| FastAPI | REST API framework |
| Uvicorn | ASGI server |
| Pydantic Settings | Environment-based typed configuration |
| SQLAlchemy | Database engine and session management |
| psycopg | PostgreSQL driver |
| Alembic | Database schema migrations |
| structlog | Structured JSON application logging |
| httpx | FastAPI test client support |
| pytest | Backend tests |
| python-multipart | Multipart document uploads |
| pypdf | PDF text and page extraction |
| sentence-transformers | Local CPU text embeddings |
| chromadb | Persistent local vector search |
| langgraph | Controlled investigation workflow graph |
| mcp | Official Python SDK for the separate stdio tool server |
| sqlglot | Parsing and allowlisting investigation SQL before execution |

These are installed from `backend/requirements.txt`. The selected model, `sentence-transformers/all-MiniLM-L6-v2`, generates 384-dimensional embeddings and is downloaded lazily on the first indexing/search request. Ollama is a separately installed local inference server; `qwen2.5:3b` is configured by default. Authentication and authorization remain deferred.

## Frontend

| Dependency | Purpose |
|---|---|
| React | UI component model |
| TypeScript | Static typing |
| Vite | Fast local development and build tooling |
| Tailwind CSS | Styling utilities and base styles |
| React Router | Client-side navigation |
| Axios | Shared API client |
| Lucide React | Restrained interface icons |
| Vitest and Testing Library | Component and utility tests |

Recharts and shadcn/ui are deferred until the dashboard and reusable component system are implemented.

## DevOps

| Dependency | Purpose |
|---|---|
| Docker and Docker Compose | Reproducible local services |
| GitHub Actions | Build, test, and lint automation |
| PostgreSQL | Main application database |
| Ollama | Optional local model server |

