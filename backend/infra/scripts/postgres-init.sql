-- Extensions the app expects to exist on first Alembic migration.
-- Runs once when the postgres data volume is empty.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
