import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.memory import create_connected_server_and_client_session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import PROJECT_ROOT
from app.database.base import Base
from app.models.incident import Incident, IncidentSeverity, IncidentStatus
from app.models.investigation_demo_record import InvestigationDemoRecord
from app.models.user import User, UserRole
from app.tools.database import ReadOnlyDatabaseTool
from mcp_server.server import create_mcp_server


def test_mcp_lists_and_executes_only_the_registered_read_only_tools(tmp_path: Path) -> None:
    engine = create_engine(
        f"sqlite+pysqlite:///{tmp_path / 'mcp.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    incident_id = uuid.uuid4()
    session = sessions()
    user = User(
        email="mcp-engineer@example.test",
        password_hash="test-hash-not-used-for-mcp",
        role=UserRole.ENGINEER,
    )
    session.add(user)
    session.flush()
    session.add(
        Incident(
            id=incident_id,
            created_by=user.id,
            title="Synthetic authentication failure",
            description="Synthetic incident for MCP tool tests.",
            severity=IncidentSeverity.HIGH,
            status=IncidentStatus.OPEN,
            affected_service="auth-service",
        )
    )
    session.add(
        InvestigationDemoRecord(
            scenario_key="mcp-test",
            service="auth-service",
            record_type="synthetic_observation",
            observed_at=datetime.now(UTC),
            details={"synthetic": True},
        )
    )
    session.commit()
    user_id = user.id
    session.close()
    db_tool = ReadOnlyDatabaseTool(engine, sessions, timeout_seconds=2, max_rows=5)
    server = create_mcp_server(
        session_factory=sessions,
        database_tool=db_tool,
        knowledge_search=lambda _query, _session, top_k, owner_id=None: [],
        user_id=user_id,
    )

    async def verify_tools() -> None:
        async with create_connected_server_and_client_session(server) as client:
            await client.initialize()
            discovered = await client.list_tools()
            assert {tool.name for tool in discovered.tools} == {
                "search_application_logs",
                "search_technical_documentation",
                "get_incident_details",
                "query_incident_database",
            }

            logs = await client.call_tool(
                "search_application_logs",
                {"service": "auth-service", "severity": "error", "limit": 5},
            )
            assert logs.isError is False
            log_payload = json.loads(logs.content[0].text)
            assert log_payload["entries"][0]["service"] == "auth-service"

            invalid = await client.call_tool(
                "search_application_logs",
                {"limit": 500},
            )
            assert invalid.isError is True

            incident = await client.call_tool(
                "get_incident_details",
                {"incident_id": str(incident_id)},
            )
            assert incident.isError is False
            assert json.loads(incident.content[0].text)["incident"]["affected_service"] == "auth-service"

            documents = await client.call_tool(
                "search_technical_documentation",
                {"query": "authentication issuer errors", "top_k": 3},
            )
            assert documents.isError is False
            assert json.loads(documents.content[0].text)["results"] == []

            result = await client.call_tool(
                "query_incident_database",
                {
                    "query": "SELECT service FROM investigation_demo_records",
                    "parameters": {},
                },
            )
            assert result.isError is False
            assert json.loads(result.content[0].text)["rows"][0]["service"] == "auth-service"

            rejected = await client.call_tool(
                "query_incident_database",
                {"query": "DELETE FROM incidents", "parameters": {}},
            )
            assert rejected.isError is True
            session = sessions()
            assert session.query(Incident).count() == 1
            session.close()

    try:
        asyncio.run(verify_tools())
    finally:
        engine.dispose()


def test_mcp_stdio_transport_discovers_and_executes_tools(tmp_path: Path) -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    database_path = tmp_path / "mcp-stdio.sqlite"
    engine = create_engine(f"sqlite+pysqlite:///{database_path}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    user = User(
        email="stdio-engineer@example.test",
        password_hash="test-hash-not-used-for-mcp",
        role=UserRole.ENGINEER,
    )
    session.add(user)
    session.commit()
    user_id = user.id
    session.close()
    engine.dispose()
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server"],
        cwd=backend_dir,
        env={
            "DATABASE_URL": f"sqlite+pysqlite:///{database_path}",
            "INVESTIGATION_LOG_DIRECTORY": str(PROJECT_ROOT / "data" / "sample_logs"),
            "MCP_USER_ID": str(user_id),
        },
    )

    async def verify_transport() -> None:
        async with stdio_client(parameters) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as client:
                await client.initialize()
                discovered = await client.list_tools()
                assert {tool.name for tool in discovered.tools} == {
                    "search_application_logs",
                    "search_technical_documentation",
                    "get_incident_details",
                    "query_incident_database",
                }
                response = await client.call_tool(
                    "search_application_logs",
                    {"service": "payments-api", "severity": "error", "limit": 5},
                )
                assert response.isError is False
                entries = json.loads(response.content[0].text)["entries"]
                assert entries
                assert entries[0]["service"] == "payments-api"

    asyncio.run(verify_transport())
