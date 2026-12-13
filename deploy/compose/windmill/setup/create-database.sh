#!/usr/bin/env bash
# Creates Windmill's user and database, and those for the answers of agents. Every step is safe to repeat, so a start that was
# cut off halfway is finished by the next one.
set -euo pipefail

export PGHOST=database PGUSER=fin_kit PGOPTIONS="-c client_min_messages=warning"
PGPASSWORD="$(cat /run/database-secrets/db_password)"
WINDMILL_PASSWORD="$(sed -E 's#^postgres://windmill:([^@]+)@.*#\1#' /run/secrets/database_url)"
AGENTS_PASSWORD="$(cat /run/secrets/agents_password)"
export PGPASSWORD WINDMILL_PASSWORD AGENTS_PASSWORD

PGDATABASE=fin_kit psql -q -v ON_ERROR_STOP=1 <<'SQL'
\getenv password WINDMILL_PASSWORD
SELECT format('CREATE ROLE %I', name) FROM unnest(ARRAY['windmill', 'windmill_user', 'windmill_admin']) name
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = name) \gexec
ALTER ROLE windmill LOGIN PASSWORD :'password';
-- Windmill switches to the other two to apply its permissions; only a superuser can grant BYPASSRLS
ALTER ROLE windmill_admin BYPASSRLS;
GRANT windmill_user TO windmill_admin;
GRANT windmill_user, windmill_admin TO windmill;
SELECT 'CREATE DATABASE windmill OWNER windmill'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'windmill') \gexec
SQL

PGDATABASE=windmill psql -q -v ON_ERROR_STOP=1 <<'SQL'
GRANT USAGE ON SCHEMA public TO windmill_user, windmill_admin;
ALTER DEFAULT PRIVILEGES FOR ROLE windmill IN SCHEMA public GRANT ALL ON TABLES TO windmill_user;
ALTER DEFAULT PRIVILEGES FOR ROLE windmill IN SCHEMA public GRANT ALL ON SEQUENCES TO windmill_user;
SQL

PGDATABASE=fin_kit psql -q -v ON_ERROR_STOP=1 <<'SQL'
\getenv password AGENTS_PASSWORD
SELECT 'CREATE ROLE agents' WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agents') \gexec
ALTER ROLE agents LOGIN PASSWORD :'password';
SELECT 'CREATE DATABASE agents OWNER agents'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'agents') \gexec
SQL

PGDATABASE=agents psql -q -v ON_ERROR_STOP=1 <<'SQL'
SET ROLE agents;
CREATE TABLE IF NOT EXISTS results (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job text NOT NULL,
    run_id uuid NOT NULL UNIQUE,
    agent text NOT NULL,
    agent_version integer NOT NULL,
    model text NOT NULL,
    answer text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
SQL
echo "Databases windmill and agents are ready"
