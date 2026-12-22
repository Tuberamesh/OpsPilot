# MCP Investigation Server

## Responsibilities and transport

The MCP server is a standalone Python process at `backend/mcp_server/server.py`; it is not embedded in FastAPI and does not orchestrate the LangGraph workflow. It uses the official Python MCP SDK with stdio transport. A host starts it from the `backend/` directory:

```bash
cd backend
source .venv/bin/activate
python -m mcp_server.server
```

Configure an MCP host with command `<project>/backend/.venv/bin/python`, arguments `["-m", "mcp_server.server"]`, and working directory `<project>/backend`. The host performs normal MCP initialization and `tools/list` discovery. `backend/tests/test_mcp_server.py::test_mcp_stdio_transport_discovers_and_executes_tools` verifies actual stdio initialization, discovery, and a log-search call; the same module also tests calls and rejection behavior using an in-process MCP client.

Set `MCP_USER_ID` in the backend process environment to an existing active OpsPilot user
UUID. Every invocation resolves that user and applies role/ownership checks. This is a
local process identity setting rather than remote authentication; only trusted local MCP
hosts should be allowed to launch the server.

## Exposed tools

| Tool | Purpose and restrictions |
|---|---|
| `search_application_logs` | Search configured JSONL logs by optional service, severity, message query, start/end timestamps, and bounded result limit. |
| `search_technical_documentation` | Call the shared RAG retriever for indexed runbook chunks; query length and `top_k` are bounded. |
| `get_incident_details` | Read one incident and its persisted investigation status by UUID. |
| `query_incident_database` | Execute one audited, parameterized, row-limited SELECT using the same investigation SQL tool as LangGraph. |

Tool input types and descriptions are declared in `create_mcp_server`. Invalid tool input returns an MCP tool error; it does not silently return an empty success.

## SQL and data boundaries

`query_incident_database` accepts only one parsed SELECT statement. SQLGlot parsing and
explicit allowlists restrict access to the synthetic `investigation_demo_records` table,
its approved columns, and permitted functions; locking SELECT, `SELECT INTO`, mutations,
cross-database references, unsupported functions, unbound/extra parameters, and reserved
row-limit overrides are rejected. The execution layer enables a read-only transaction,
applies a query timeout and maximum row count, and writes an audit entry containing query
hash, table names, result count, duration, actor, and outcome, but not SQL text or
parameter values. Operational incidents, reports, users, and audit records are not
available to this SQL tool.

The database URL is separated with `INVESTIGATION_DATABASE_URL` in production and is
required to use a different PostgreSQL role from the application runtime. The role
bootstrap grants that identity SELECT on the synthetic table only. The local development
setting may still fall back to `DATABASE_URL`; production configuration rejects that
fallback. The MCP server has no arbitrary filesystem tool and exposes no remediation
actions. The configured user identity does not protect against a hostile process running
with the same OS account.

## Verification

The tests discover exactly the four tools, invoke log/document/incident/SQL tools, validate invalid inputs, reject DELETE, and exercise the stdio transport. They use isolated SQLite and synthetic logs; Docker-managed PostgreSQL/MCP access was not verified. See [AI integration](./AI.md) for the shared-model boundaries and [database design](./DATABASE.md) for schema/audit details.
