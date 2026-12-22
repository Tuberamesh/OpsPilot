#!/bin/sh
set -eu

: "${POSTGRES_DB:?POSTGRES_DB is required}"
: "${POSTGRES_USER:?POSTGRES_USER is required}"
: "${OPSPILOT_APP_PASSWORD:?OPSPILOT_APP_PASSWORD is required}"
: "${OPSPILOT_INVESTIGATOR_PASSWORD:?OPSPILOT_INVESTIGATOR_PASSWORD is required}"

psql \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=database_name="$POSTGRES_DB" \
  --set=owner_role="$POSTGRES_USER" <<'SQL'
\getenv app_password OPSPILOT_APP_PASSWORD
\getenv investigator_password OPSPILOT_INVESTIGATOR_PASSWORD

SELECT format('CREATE ROLE opspilot_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'opspilot_app')
\gexec
SELECT format('CREATE ROLE opspilot_investigator LOGIN PASSWORD %L', :'investigator_password')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'opspilot_investigator')
\gexec

SELECT format('REVOKE %I FROM %I', granted.rolname, member.rolname)
FROM pg_auth_members membership
JOIN pg_roles granted ON granted.oid = membership.roleid
JOIN pg_roles member ON member.oid = membership.member
WHERE member.rolname IN ('opspilot_app', 'opspilot_investigator')
\gexec

ALTER ROLE opspilot_app WITH
  LOGIN PASSWORD :'app_password'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
ALTER ROLE opspilot_investigator WITH
  LOGIN PASSWORD :'investigator_password'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;

REVOKE CONNECT, CREATE, TEMPORARY ON DATABASE :"database_name" FROM PUBLIC;
REVOKE CREATE, TEMPORARY ON DATABASE :"database_name" FROM
  opspilot_app, opspilot_investigator;
GRANT CONNECT ON DATABASE :"database_name" TO opspilot_app, opspilot_investigator;
REVOKE ALL PRIVILEGES ON SCHEMA public FROM PUBLIC, opspilot_app, opspilot_investigator;
GRANT USAGE ON SCHEMA public TO opspilot_app, opspilot_investigator;

ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_role" IN SCHEMA public
  REVOKE ALL PRIVILEGES ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_role" IN SCHEMA public
  REVOKE ALL PRIVILEGES ON TABLES FROM opspilot_app;
ALTER DEFAULT PRIVILEGES FOR ROLE :"owner_role" IN SCHEMA public
  REVOKE ALL PRIVILEGES ON TABLES FROM opspilot_investigator;

REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public
  FROM opspilot_app, opspilot_investigator;
REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public
  FROM opspilot_app, opspilot_investigator;
SELECT format('GRANT %s ON TABLE %I.%I TO opspilot_app',
              approved.privileges, tables.schemaname, tables.tablename)
FROM (
    VALUES
      ('users', 'SELECT, INSERT, UPDATE'),
      ('auth_sessions', 'SELECT, INSERT, UPDATE'),
      ('incidents', 'SELECT, INSERT, UPDATE, DELETE'),
      ('audit_logs', 'SELECT, INSERT'),
      ('investigations', 'SELECT, INSERT, UPDATE'),
      ('investigation_reports', 'SELECT, INSERT, UPDATE'),
      ('documents', 'SELECT, INSERT, UPDATE, DELETE'),
      ('document_chunks', 'SELECT, INSERT, DELETE'),
      ('investigation_demo_records', 'SELECT, INSERT, UPDATE')
) AS approved(tablename, privileges)
JOIN pg_tables tables
  ON tables.schemaname = 'public'
 AND tables.tablename = approved.tablename
\gexec

SELECT 'GRANT SELECT, INSERT ON TABLE public.audit_logs TO opspilot_app'
WHERE to_regclass('public.audit_logs') IS NOT NULL
\gexec
SELECT 'REVOKE UPDATE, DELETE, TRUNCATE ON TABLE public.audit_logs FROM opspilot_app'
WHERE to_regclass('public.audit_logs') IS NOT NULL
\gexec
SELECT 'REVOKE ALL PRIVILEGES ON TABLE public.alembic_version FROM opspilot_app'
WHERE to_regclass('public.alembic_version') IS NOT NULL
\gexec
SELECT 'GRANT SELECT ON TABLE public.investigation_demo_records TO opspilot_investigator'
WHERE to_regclass('public.investigation_demo_records') IS NOT NULL
\gexec
SQL
