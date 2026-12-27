-- Run as a database migration owner, not the restricted runtime role.
CREATE TABLE IF NOT EXISTS aegis_tenants (
    tenant_id uuid PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS aegis_principals (
    principal_id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES aegis_tenants(tenant_id),
    token_sha256 char(64) UNIQUE NOT NULL,
    role text NOT NULL CHECK (role IN ('reader','reviewer')),
    active boolean NOT NULL DEFAULT true
);
CREATE TABLE IF NOT EXISTS aegis_cases (
    case_id text PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES aegis_tenants(tenant_id),
    observation jsonb NOT NULL,
    events jsonb NOT NULL,
    audit jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS aegis_cases_tenant_created ON aegis_cases(tenant_id,created_at DESC);
ALTER TABLE aegis_cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE aegis_cases FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS aegis_case_isolation ON aegis_cases;
CREATE POLICY aegis_case_isolation ON aegis_cases
    USING (tenant_id::text = current_setting('aegis.tenant_id', true))
    WITH CHECK (tenant_id::text = current_setting('aegis.tenant_id', true));
-- Grant the separate runtime role only the permissions shown in docs/HOSTED.md.
-- No production roles or credentials are created by this migration.
