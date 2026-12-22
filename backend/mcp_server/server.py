from collections.abc import Callable
from datetime import datetime
from typing import Literal
import uuid

from mcp.server.fastmcp import FastMCP
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.connection import get_session_factory
from app.models.incident import Incident
from app.models.investigation import Investigation
from app.models.user import User, UserRole
from app.rag.retrieval import retrieve_knowledge
from app.services.audit import add_audit_event
from app.tools.database import ReadOnlyDatabaseTool, get_read_only_database_tool
from app.tools.log_search import LogSearchRequest, search_application_logs as search_logs


def create_mcp_server(
    *,
    session_factory: Callable[[], Session] | None = None,
    database_tool: ReadOnlyDatabaseTool | None = None,
    log_search: Callable[..., object] = search_logs,
    knowledge_search: Callable[..., list[object]] = retrieve_knowledge,
    user_id: uuid.UUID | None = None,
) -> FastMCP:
    sessions = session_factory or get_session_factory()
    db_tool = database_tool or get_read_only_database_tool()
    mcp_user_id = user_id or get_settings().mcp_user_id
    if mcp_user_id is None:
        raise RuntimeError("MCP_USER_ID must identify an existing OpsPilot user.")

    def authenticated_user(session: Session) -> User:
        user = session.get(User, mcp_user_id)
        if user is None or not user.is_active:
            add_audit_event(
                session,
                actor_id=user.id if user is not None else None,
                action="mcp.authentication_denied",
                resource_type="mcp_server",
                resource_id="stdio",
                outcome="denied",
                details={"reason": "inactive_user" if user is not None else "unknown_user"},
            )
            session.commit()
            raise PermissionError("MCP user is not active.")
        return user

    def require_role(session: Session, user: User, *roles: UserRole) -> None:
        if user.role not in roles:
            add_audit_event(
                session,
                actor_id=user.id,
                action="authorization.mcp_tool_denied",
                resource_type="mcp_tool",
                resource_id="search_application_logs",
                outcome="denied",
            )
            session.commit()
            raise PermissionError("MCP user is not permitted to use this tool.")

    server = FastMCP(
        name="OpsPilot Investigation Tools",
        instructions=(
            "Read-only local investigation tools. Search only configured JSONL logs, "
            "indexed technical documentation, incident metadata, and the explicit SQL "
            "allowlist. No tool performs remediation or arbitrary filesystem access."
        ),
    )

    @server.tool()
    def search_application_logs(
        service: str | None = None,
        severity: Literal["debug", "info", "warning", "error", "critical"] | None = None,
        query: str | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        limit: int = 20,
    ) -> dict[str, object]:
        """Search configured application JSONL logs by service, severity, time, or message."""
        session = sessions()
        try:
            user = authenticated_user(session)
            require_role(session, user, UserRole.ADMIN, UserRole.ENGINEER)
            filters = LogSearchRequest(
                service=service,
                severity=severity,
                query=query,
                start_time=start_time,
                end_time=end_time,
                limit=limit,
            )
            response = log_search(filters)
            add_audit_event(
                session,
                actor_id=user.id,
                action="mcp.logs_searched",
                resource_type="application_logs",
                resource_id="search",
                details={"result_count": response.total_matches},
            )
            session.commit()
            return response.model_dump(mode="json")
        finally:
            session.close()

    @server.tool()
    def search_technical_documentation(query: str, top_k: int = 5) -> dict[str, object]:
        """Retrieve semantically relevant chunks from indexed OpsPilot runbooks."""
        if not query.strip() or len(query) > 2000:
            raise ValueError("Query must contain 1 to 2000 non-whitespace characters.")
        if top_k < 1 or top_k > 20:
            raise ValueError("top_k must be between 1 and 20.")
        session = sessions()
        try:
            user = authenticated_user(session)
            owner_id = None if user.role == UserRole.ADMIN else user.id
            matches = knowledge_search(
                query,
                session,
                top_k=top_k,
                **({"owner_id": owner_id} if owner_id else {}),
            )
            add_audit_event(
                session,
                actor_id=user.id,
                action="mcp.knowledge_searched",
                resource_type="knowledge_base",
                resource_id="search",
                details={"result_count": len(matches)},
            )
            session.commit()
            return {
                "query": query,
                "results": [item.model_dump(mode="json") for item in matches],
            }
        finally:
            session.close()

    @server.tool()
    def get_incident_details(incident_id: str) -> dict[str, object]:
        """Read an incident and its persisted investigation status; no updates are performed."""
        try:
            identifier = uuid.UUID(incident_id)
        except ValueError as error:
            raise ValueError("incident_id must be a UUID.") from error
        session = sessions()
        try:
            user = authenticated_user(session)
            query = select(Incident).where(Incident.id == identifier)
            if user.role != UserRole.ADMIN:
                query = query.where(Incident.created_by == user.id)
            incident = session.scalar(query)
            if incident is None:
                add_audit_event(
                    session,
                    actor_id=user.id,
                    action="authorization.resource_access_denied",
                    resource_type="incident",
                    resource_id=str(identifier),
                    outcome="denied",
                )
                session.commit()
                raise LookupError("Incident not found.")
            investigations = session.scalars(
                select(Investigation)
                .where(Investigation.incident_id == identifier)
                .order_by(Investigation.started_at.desc())
            ).all()
            add_audit_event(
                session,
                actor_id=user.id,
                action="mcp.incident_read",
                resource_type="incident",
                resource_id=str(identifier),
            )
            session.commit()
            return {
                "incident": {
                    "id": str(incident.id),
                    "title": incident.title,
                    "description": incident.description,
                    "severity": incident.severity.value,
                    "status": incident.status.value,
                    "affected_service": incident.affected_service,
                    "created_at": incident.created_at.isoformat(),
                    "updated_at": incident.updated_at.isoformat(),
                },
                "investigations": [
                    {
                        "id": str(item.id),
                        "status": item.status.value,
                        "current_stage": item.current_stage,
                        "started_at": item.started_at.isoformat(),
                        "completed_at": item.completed_at.isoformat()
                        if item.completed_at
                        else None,
                    }
                    for item in investigations
                ],
            }
        finally:
            session.close()

    @server.tool()
    def query_incident_database(
        query: str,
        parameters: dict[str, str | int | float | bool | None],
    ) -> dict[str, object]:
        """Run one audited, row-limited SELECT against the explicit investigation table allowlist."""
        session = sessions()
        try:
            user = authenticated_user(session)
            return db_tool.execute(query, parameters, actor_id=user.id)
        finally:
            session.close()

    return server


def main() -> None:
    create_mcp_server().run(transport="stdio")


if __name__ == "__main__":
    main()
