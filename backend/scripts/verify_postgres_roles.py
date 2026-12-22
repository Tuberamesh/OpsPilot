from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings

ROLE_SQL = text(
    """
    SELECT current_user AS role_name,
           role.rolsuper,
           role.rolcreatedb,
           role.rolcreaterole,
           role.rolreplication,
           role.rolbypassrls,
           has_database_privilege(current_user, current_database(), 'CREATE') AS database_create,
           has_database_privilege(current_user, current_database(), 'TEMP') AS database_temp,
           has_schema_privilege(current_user, 'public', 'USAGE') AS schema_usage,
           has_schema_privilege(current_user, 'public', 'CREATE') AS schema_create,
           COALESCE(
               (SELECT array_agg(granted.rolname)
                FROM pg_auth_members membership
                JOIN pg_roles granted ON granted.oid = membership.roleid
                WHERE membership.member = role.oid),
               ARRAY[]::name[]
           ) AS memberships
    FROM pg_roles role
    WHERE role.rolname = current_user
    """
)
TABLES_SQL = text(
    """
    SELECT tbl.relname AS table_name,
           pg_get_userbyid(tbl.relowner) = current_user AS is_owner,
           has_table_privilege(current_user, tbl.oid, 'SELECT') AS can_select,
           has_table_privilege(current_user, tbl.oid, 'INSERT') AS can_insert,
           has_table_privilege(current_user, tbl.oid, 'UPDATE') AS can_update,
           has_table_privilege(current_user, tbl.oid, 'DELETE') AS can_delete,
           has_table_privilege(current_user, tbl.oid, 'TRUNCATE') AS can_truncate,
           has_table_privilege(current_user, tbl.oid, 'REFERENCES') AS can_references,
           has_table_privilege(current_user, tbl.oid, 'TRIGGER') AS can_trigger
    FROM pg_class tbl
    JOIN pg_namespace nsp ON nsp.oid = tbl.relnamespace
    WHERE nsp.nspname = 'public'
      AND tbl.relkind IN ('r', 'p')
    ORDER BY tbl.relname
    """
)
APPLICATION_TABLE_PRIVILEGES = {
    "users": {"can_select", "can_insert", "can_update"},
    "auth_sessions": {"can_select", "can_insert", "can_update"},
    "incidents": {"can_select", "can_insert", "can_update", "can_delete"},
    "audit_logs": {"can_select", "can_insert"},
    "investigations": {"can_select", "can_insert", "can_update"},
    "investigation_reports": {"can_select", "can_insert", "can_update"},
    "documents": {"can_select", "can_insert", "can_update", "can_delete"},
    "document_chunks": {"can_select", "can_insert", "can_delete"},
    "investigation_demo_records": {"can_select", "can_insert", "can_update"},
}
ELEVATED_ROLE_FLAGS = (
    "rolsuper",
    "rolcreatedb",
    "rolcreaterole",
    "rolreplication",
    "rolbypassrls",
)


def role_privilege_errors(
    role: Mapping[str, Any],
    tables: Sequence[Mapping[str, Any]],
    *,
    purpose: str,
) -> list[str]:
    errors: list[str] = []
    if any(role[key] for key in ELEVATED_ROLE_FLAGS):
        errors.append("role has elevated PostgreSQL attributes")
    if role["memberships"]:
        errors.append("role inherits or can assume another PostgreSQL role")
    if role["database_create"] or role["database_temp"]:
        errors.append("role has unnecessary database-level privileges")
    if not role["schema_usage"] or role["schema_create"]:
        errors.append("role has invalid public-schema privileges")

    if purpose == "application":
        existing_tables = {table["table_name"] for table in tables}
        for missing in sorted(APPLICATION_TABLE_PRIVILEGES.keys() - existing_tables):
            errors.append(f"application table is missing: {missing}")
        for table in tables:
            name = table["table_name"]
            if name == "alembic_version":
                if any(
                    table[key]
                    for key in (
                        "can_select", "can_insert", "can_update", "can_delete",
                        "can_truncate", "can_references", "can_trigger",
                    )
                ):
                    errors.append("application role can access alembic_version")
                continue
            expected = APPLICATION_TABLE_PRIVILEGES.get(name)
            if expected is None:
                if any(
                    table[key]
                    for key in (
                        "can_select", "can_insert", "can_update", "can_delete",
                        "can_truncate", "can_references", "can_trigger",
                    )
                ):
                    errors.append(f"application role can access unapproved table {name}")
                continue
            if table["is_owner"]:
                errors.append(f"application role owns table {name}")
            table_privileges = {
                "can_select",
                "can_insert",
                "can_update",
                "can_delete",
                "can_truncate",
                "can_references",
                "can_trigger",
            }
            missing = expected - {
                privilege for privilege in table_privileges if table[privilege]
            }
            unexpected = {
                privilege for privilege in table_privileges if table[privilege]
            } - expected
            if missing:
                errors.append(f"application role lacks required access to table {name}")
            if unexpected:
                errors.append(f"application role has excess privileges on table {name}")
    elif purpose == "investigator":
        if not any(table["table_name"] == "investigation_demo_records" for table in tables):
            errors.append("investigation_demo_records table is missing")
        for table in tables:
            name = table["table_name"]
            if table["is_owner"]:
                errors.append(f"investigation role owns table {name}")
            if name == "investigation_demo_records":
                if not table["can_select"]:
                    errors.append("investigation role cannot read investigation_demo_records")
            elif table["can_select"]:
                errors.append(f"investigation role can read unapproved table {name}")
            if any(
                table[key]
                for key in (
                    "can_insert", "can_update", "can_delete", "can_truncate",
                    "can_references", "can_trigger",
                )
            ):
                errors.append(f"investigation role can write table {name}")
    else:
        raise ValueError(f"Unknown database role purpose: {purpose}")
    return errors


def verify_connection(url: URL, *, purpose: str) -> list[str]:
    if not url.drivername.startswith("postgresql"):
        return ["connection URL is not PostgreSQL"]
    if not url.username:
        return ["connection URL does not specify a role"]

    engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    try:
        with engine.connect() as connection:
            role = connection.execute(ROLE_SQL).mappings().one()
            tables = connection.execute(TABLES_SQL).mappings().all()
            errors = role_privilege_errors(role, tables, purpose=purpose)
            if role["role_name"] != url.username:
                errors.append("connected PostgreSQL role does not match the URL role")
            return errors
    except SQLAlchemyError as error:
        return [f"database check failed ({type(error).__name__})"]
    finally:
        engine.dispose()


def main() -> int:
    settings = get_settings()
    if not settings.investigation_database_url:
        print("FAIL: INVESTIGATION_DATABASE_URL is not configured.")
        return 1

    application_url = make_url(settings.database_url)
    investigation_url = make_url(settings.investigation_database_url)
    if application_url.database != investigation_url.database:
        print("FAIL: application and investigation URLs must target the same database.")
        return 1
    if application_url.username == investigation_url.username:
        print("FAIL: application and investigation URLs must use different roles.")
        return 1

    checks = (
        ("application", application_url),
        ("investigator", investigation_url),
    )
    failed = False
    for purpose, url in checks:
        errors = verify_connection(url, purpose=purpose)
        if errors:
            failed = True
            for error in errors:
                print(f"FAIL: {purpose} role: {error}")
        else:
            print(f"PASS: {purpose} role privileges are restricted as expected.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
