-- SRS §9.3: "Database permissions restricting update and delete."
-- SRS §9.3: "Append-only at the application level" + DB-level enforcement.
-- Run this after Alembic migrations complete. Idempotent.

DO $$ BEGIN
  CREATE ROLE cdap_app LOGIN PASSWORD 'CHANGE_ME_USE_SECRET_MANAGER';
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

GRANT USAGE ON SCHEMA public TO cdap_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cdap_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO cdap_app;

-- Remove UPDATE/DELETE on the audit table (defense-in-depth alongside the trigger).
REVOKE UPDATE, DELETE ON TABLE audit_logs FROM cdap_app;
GRANT SELECT, INSERT ON TABLE audit_logs TO cdap_app;

-- Sessions may be revoked (UPDATE) but never deleted while active; leave DELETE revoke optional.
-- The application never deletes audit rows; the triggers from migration 0001 backstop this.

ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO cdap_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO cdap_app;