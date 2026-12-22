import os

import pytest
from sqlalchemy.engine import make_url

from scripts.verify_postgres_roles import role_privilege_errors
from scripts.verify_postgres_roles import verify_connection


def _role() -> dict[str, object]:
    return {
        "role_name": "opspilot_app",
        "rolsuper": False,
        "rolcreatedb": False,
        "rolcreaterole": False,
        "rolreplication": False,
        "rolbypassrls": False,
        "database_create": False,
        "database_temp": False,
        "schema_usage": True,
        "schema_create": False,
        "memberships": [],
    }


def _table(name: str, **overrides: bool) -> dict[str, object]:
    privileges: dict[str, object] = {
        "table_name": name,
        "is_owner": False,
        "can_select": False,
        "can_insert": False,
        "can_update": False,
        "can_delete": False,
        "can_truncate": False,
        "can_references": False,
        "can_trigger": False,
    }
    privileges.update(overrides)
    return privileges


def _application_tables() -> list[dict[str, object]]:
    expected = {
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
    return [
        _table(name, **{privilege: True for privilege in privileges})
        for name, privileges in expected.items()
    ]


def test_application_role_must_not_modify_or_truncate_audit_records() -> None:
    tables = _application_tables()
    assert role_privilege_errors(_role(), tables, purpose="application") == []

    audit = next(table for table in tables if table["table_name"] == "audit_logs")
    audit["can_truncate"] = True
    errors = role_privilege_errors(_role(), tables, purpose="application")
    assert "application role has excess privileges on table audit_logs" in errors


def test_application_role_rejects_elevated_membership_and_table_ownership() -> None:
    role = _role()
    role["rolsuper"] = True
    role["memberships"] = ["opspilot_owner"]
    role["schema_create"] = True
    role["database_temp"] = True
    tables = _application_tables()
    incidents = next(table for table in tables if table["table_name"] == "incidents")
    incidents["is_owner"] = True
    incidents["can_truncate"] = True
    errors = role_privilege_errors(role, tables, purpose="application")

    assert "role has elevated PostgreSQL attributes" in errors
    assert "role inherits or can assume another PostgreSQL role" in errors
    assert "role has unnecessary database-level privileges" in errors
    assert "role has invalid public-schema privileges" in errors
    assert "application role owns table incidents" in errors
    assert "application role has excess privileges on table incidents" in errors


def test_investigation_role_is_read_only_and_limited_to_demo_table() -> None:
    role = _role()
    tables = [
        _table(
            "investigation_demo_records",
            can_select=True,
            can_insert=False,
            can_update=False,
            can_delete=False,
        ),
        _table(
            "audit_logs",
            can_select=False,
            can_insert=False,
            can_update=False,
            can_delete=False,
        ),
    ]
    assert role_privilege_errors(role, tables, purpose="investigator") == []

    tables[1]["can_select"] = True
    errors = role_privilege_errors(role, tables, purpose="investigator")
    assert "investigation role can read unapproved table audit_logs" in errors

    tables[1]["can_select"] = False
    tables[0]["can_delete"] = True
    errors = role_privilege_errors(role, tables, purpose="investigator")
    assert "investigation role can write table investigation_demo_records" in errors


@pytest.mark.postgres
def test_postgres_role_privileges_when_test_database_is_configured() -> None:
    application_url = os.getenv("OPSPILOT_ROLE_TEST_DATABASE_URL")
    investigation_url = os.getenv("OPSPILOT_ROLE_TEST_INVESTIGATION_URL")
    if not application_url or not investigation_url:
        pytest.skip("Set dedicated PostgreSQL role-test URLs to exercise live grants.")

    app_url = make_url(application_url)
    investigation_db_url = make_url(investigation_url)
    assert app_url.database == investigation_db_url.database
    assert app_url.username != investigation_db_url.username

    application_errors = verify_connection(app_url, purpose="application")
    investigation_errors = verify_connection(investigation_db_url, purpose="investigator")
    assert application_errors == [], "; ".join(application_errors)
    assert investigation_errors == [], "; ".join(investigation_errors)
