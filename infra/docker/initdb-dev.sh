#!/bin/bash
# Development bootstrap for the postgres container (first boot only).
# Creates the application role (RLS-enforced, non-owner) and the test
# database used by packages/db integration tests and CI.
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'emporion_app') THEN
    CREATE ROLE emporion_app LOGIN;
  END IF;
END
$$;

SELECT 'CREATE DATABASE emporion_test OWNER emporion'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'emporion_test')\gexec
SQL
