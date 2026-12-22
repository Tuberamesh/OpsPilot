import hashlib
import math
import re
import time
import uuid
from collections.abc import Callable
from functools import lru_cache
from typing import Any

import sqlglot
import structlog
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlglot import exp

from app.core.config import get_settings
from app.database.connection import get_session_factory
from app.models.audit_log import AuditLog

logger = structlog.get_logger(__name__)

ALLOWED_COLUMNS = {
    "id",
    "created_at",
    "scenario_key",
    "service",
    "record_type",
    "observed_at",
    "details",
}
ALLOWED_TABLES = {"investigation_demo_records"}
ALLOWED_FUNCTIONS = {
    "AVG",
    "COALESCE",
    "COUNT",
    "LOWER",
    "MAX",
    "MIN",
    "NULLIF",
    "SUM",
    "UPPER",
}


class QueryRejected(ValueError):
    pass


class DatabaseToolError(RuntimeError):
    pass


class DatabaseAuditError(DatabaseToolError):
    pass


class ReadOnlyDatabaseTool:
    def __init__(
        self,
        engine: Engine,
        audit_session_factory: Callable[[], Session],
        *,
        timeout_seconds: int,
        max_rows: int,
    ) -> None:
        self._engine = engine
        self._audit_session_factory = audit_session_factory
        self._timeout_seconds = timeout_seconds
        self._max_rows = max_rows

    def execute(
        self,
        query: str,
        parameters: dict[str, str | int | float | bool | None],
        *,
        investigation_id: uuid.UUID | None = None,
        incident_id: uuid.UUID | None = None,
        actor_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        normalized_query = query.strip().removesuffix(";").strip()
        query_hash = hashlib.sha256(normalized_query.encode("utf-8")).hexdigest()
        started = time.monotonic()
        tables: list[str] = []
        row_count = 0
        outcome = "rejected"
        detail: dict[str, Any] = {}
        try:
            tables = validate_read_only_query(query, parameters)
            outcome = "error"
            bounded_query = (
                "SELECT * FROM ("
                + normalized_query
                + ") AS _opspilot_read_only_result LIMIT :_opspilot_row_limit"
            )
            params = {**parameters, "_opspilot_row_limit": self._max_rows}
            with self._engine.connect() as connection:
                transaction = connection.begin()
                sqlite_connection = None
                try:
                    if connection.dialect.name == "postgresql":
                        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                        connection.exec_driver_sql("SET LOCAL search_path TO public")
                        connection.exec_driver_sql(
                            f"SET LOCAL statement_timeout = '{self._timeout_seconds}s'"
                        )
                    elif connection.dialect.name == "sqlite":
                        connection.exec_driver_sql("PRAGMA query_only=ON")
                        sqlite_connection = connection.connection.driver_connection
                        deadline = time.monotonic() + self._timeout_seconds
                        sqlite_connection.set_progress_handler(
                            lambda: int(time.monotonic() >= deadline),
                            1000,
                        )
                    else:
                        raise DatabaseToolError("Investigation SQL is unsupported for this database.")

                    result = connection.execute(text(bounded_query), params)
                    rows = [dict(row) for row in result.mappings().fetchmany(self._max_rows)]
                    row_count = len(rows)
                    outcome = "success"
                    detail = {"columns": list(result.keys()), "rows": rows}
                finally:
                    try:
                        transaction.rollback()
                    finally:
                        if connection.dialect.name == "sqlite":
                            if sqlite_connection is not None:
                                sqlite_connection.set_progress_handler(None, 0)
                            connection.exec_driver_sql("PRAGMA query_only=OFF")
        except QueryRejected:
            outcome = "rejected"
            raise
        except DatabaseToolError:
            raise
        except SQLAlchemyError as error:
            logger.warning(
                "read-only investigation query failed",
                query_hash=query_hash,
                error_type=type(error).__name__,
            )
            raise DatabaseToolError("Read-only database query failed or exceeded its time limit.") from error
        finally:
            self._write_audit(
                query_hash=query_hash,
                tables=tables,
                row_count=row_count,
                outcome=outcome,
                duration_ms=round((time.monotonic() - started) * 1000),
                investigation_id=investigation_id,
                incident_id=incident_id,
                actor_id=actor_id,
            )
        return detail

    def _write_audit(
        self,
        *,
        query_hash: str,
        tables: list[str],
        row_count: int,
        outcome: str,
        duration_ms: int,
        investigation_id: uuid.UUID | None,
        incident_id: uuid.UUID | None,
        actor_id: uuid.UUID | None,
    ) -> None:
        session = self._audit_session_factory()
        try:
            session.add(
                AuditLog(
                    actor_id=actor_id,
                    incident_id=incident_id,
                    action="database.read_only_query",
                    resource_type="investigation_database",
                    resource_id=str(investigation_id or "mcp"),
                    outcome=outcome,
                    details={
                        "query_hash": query_hash,
                        "tables": tables,
                        "row_count": row_count,
                        "outcome": outcome,
                        "duration_ms": duration_ms,
                    },
                )
            )
            session.commit()
        except Exception as error:
            session.rollback()
            raise DatabaseAuditError("Investigation query audit could not be persisted.") from error
        finally:
            session.close()


def validate_read_only_query(
    query: str,
    parameters: dict[str, str | int | float | bool | None],
) -> list[str]:
    if not isinstance(query, str) or not query.strip() or len(query) > 4000:
        raise QueryRejected("Query must contain 1 to 4000 characters.")
    if not isinstance(parameters, dict):
        raise QueryRejected("Query parameters must be a named object.")
    if "_opspilot_row_limit" in parameters:
        raise QueryRejected("The reserved row-limit parameter cannot be supplied.")
    if len(parameters) > 30:
        raise QueryRejected("Too many query parameters.")
    for name, value in parameters.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise QueryRejected("Query parameter names must be valid identifiers.")
        if value is not None and type(value) not in {str, int, float, bool}:
            raise QueryRejected("Query parameters must use simple scalar values.")
        if isinstance(value, str) and len(value) > 500:
            raise QueryRejected("String query parameters are limited to 500 characters.")
        if type(value) is float and not math.isfinite(value):
            raise QueryRejected("Floating point query parameters must be finite.")
        if type(value) is int and abs(value) > 10**15:
            raise QueryRejected("Integer query parameters are outside the allowed range.")
        if name.casefold() == "limit" and type(value) is int and not 1 <= value <= 10_000:
            raise QueryRejected("Limit parameters must be between 1 and 10000.")
        if name.casefold() == "offset" and type(value) is int and not 0 <= value <= 10_000:
            raise QueryRejected("Offset parameters must be between 0 and 10000.")
    try:
        statements = sqlglot.parse(query, read="postgres")
    except sqlglot.errors.ParseError as error:
        raise QueryRejected("Query could not be parsed safely.") from error
    if len(statements) != 1 or not isinstance(statements[0], exp.Select):
        raise QueryRejected("Only one read-only SELECT statement is allowed.")

    statement = statements[0]
    tables = sorted(
        {
            table.name.lower()
            for table in statement.find_all(exp.Table)
        }
    )
    if not tables or any(table not in ALLOWED_TABLES for table in tables):
        raise QueryRejected("Query references a table outside the investigation allowlist.")
    for table in statement.find_all(exp.Table):
        if table.db and table.db.lower() != "public":
            raise QueryRejected("Only the public schema is available to investigations.")
        if table.catalog:
            raise QueryRejected("Cross-database queries are not allowed.")

    for column in statement.find_all(exp.Column):
        if column.name != "*" and column.name.lower() not in ALLOWED_COLUMNS:
            raise QueryRejected("Query references a column outside the investigation allowlist.")
    for function in statement.find_all(exp.Func):
        if function.sql_name().upper() not in ALLOWED_FUNCTIONS:
            raise QueryRejected("Query contains a function outside the safe function allowlist.")
    if statement.args.get("into") is not None:
        raise QueryRejected("SELECT INTO is not allowed.")
    if statement.args.get("locks"):
        raise QueryRejected("Locking SELECT statements are not allowed.")

    supplied = set(parameters)
    required = {
        str(placeholder.this)
        for placeholder in statement.find_all(exp.Placeholder)
        if placeholder.this is not None
    }
    if required != supplied:
        raise QueryRejected("Query placeholders and supplied parameter names must match exactly.")
    return tables


@lru_cache
def get_read_only_database_tool() -> ReadOnlyDatabaseTool:
    settings = get_settings()
    engine = create_engine(
        settings.investigation_database_url or settings.database_url,
        pool_pre_ping=True,
    )
    return ReadOnlyDatabaseTool(
        engine,
        get_session_factory(),
        timeout_seconds=settings.investigation_sql_timeout_seconds,
        max_rows=settings.investigation_sql_max_rows,
    )
