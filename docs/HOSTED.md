# Protected hosted backend

The repository contains a FastAPI entry point (`app.py`) and PostgreSQL migration.
It is deployable source, **not a deployed service**. GitHub Pages remains a fictional,
local browser demo; no case data appears there.

## Run locally

Install the optional hosted dependencies:

```sh
python -m pip install -r requirements.txt
```

Use a PostgreSQL database you administer. Apply `migrations/001_hosted.sql` followed by `migrations/002_network_history.sql` as a migration owner. Existing installations need the new migration and grant as well. Create a distinct restricted login role `aegis_runtime` using
your database provider's controls; it must not be superuser, have BYPASSRLS,
own the schema/tables, inherit elevated roles, or possess role creation rights.
Grant only the required privileges as the migration operator:

```sql
GRANT USAGE ON SCHEMA public TO aegis_runtime;
GRANT SELECT ON aegis_principals TO aegis_runtime;
GRANT SELECT, INSERT ON aegis_cases TO aegis_runtime;
GRANT UPDATE(events,audit) ON aegis_cases TO aegis_runtime;
GRANT SELECT, INSERT, DELETE ON aegis_network_samples TO aegis_runtime;
```

Use a dedicated database without other applications. Protect the database
connection with TLS in hosted environments. Configure `AEGIS_DATABASE_URL`
with the restricted DSN via environment secret settings; do not commit it.
Configure `AEGIS_ADMIN_DATABASE_URL` only in the operator's local terminal
for provisioning, never in the web service.

Issue a unique, random credential per operator. Generate a tenant UUID and
retain it privately, then run:

```sh
aegisledger-hosted-admin create --tenant TENANT_UUID --role reviewer
aegisledger-hosted-admin create --tenant TENANT_UUID --role reader
aegisledger-hosted-admin revoke --principal PRINCIPAL_UUID
```

Only credential hashes are stored. Put the one-time credential into an
approved password manager; never share across operators, put in URLs or
send in chat. A revoked credential is rejected on subsequent API requests.

```sh
uvicorn app:app --host 127.0.0.1 --port 8087
```

Open http://127.0.0.1:8087 and enter your individual credential. Refresh
requires sign-in again; case records persist in PostgreSQL. The public shell
contains no records. All network and case API calls require authentication;
reader principals can only view case records in their tenant. Both roles may request the shared public network sample; the cache contains no user, case or tenant information. Reviewer principals can add
and review redacted observations in their tenant. Tenant boundaries apply in
the SQL query and row-level policy. A human review records an opaque principal
ID, not a person's name.

## Network summary API

Authenticated `GET /api/v1/network/{network}` retrieves a sample from the fixed public provider, or returns the shared cached sample while the 60-second cooldown is active. Failed lookups return 503 (not a fictional sample). A separate authenticated `GET /api/v1/network/{network}/history` reads saved aggregate attempts without contacting a provider. Both support only `bitcoin` and `testnet4`.

History includes sample size, aggregate transaction and byte counts, tip height, linked adjacent header timestamp gap summary and freshness. Negative gaps are valid reported-header ordering observations, not proof of delayed blocks; gap summaries are absent for a single or discontinuous sample. Failed attempts carry null measurements. Overlapping recent-block samples cannot be summed into unique transaction totals or treated as lifetime network throughput. The browser shows the last 12 attempts; the API retains up to 96 per network. These public aggregates are deliberately shared across authenticated operators, independently of tenant-isolated case records.

## Vercel-compatible entry point

The root `app.py` exports the FastAPI ASGI application; `requirements.txt`
lists runtime dependencies. Configure your own project for Python FastAPI,
a restricted PostgreSQL DSN secret, HTTPS, and appropriate provider limits.
Database migrations and credential provisioning stay out-of-band. The service
does not depend on writable serverless filesystem storage. No cloud account,
database or deployment is included or required for offline features.
For framework configuration see the [Vercel FastAPI guide](https://vercel.com/docs/frameworks/backend/fastapi).

## Boundaries

No live wallet addresses, personal identities, transaction lookup, balances,
funds, or compliance screening. Intake is limited to explicitly owned-testnet
redacted aggregates or fictional observations. Source snapshot requests
are manual; fixed public provider routes expose aggregate blocks only.
Provider availability is not guaranteed. A PostgreSQL transaction lock and shared 60-second cooldown per network cover concurrent service instances; failures are cached too. The protected service keeps the newest 96 attempts per network, including unavailable samples. No periodic collection or private/tenant data enters this cache. Production rollout requires identity lifecycle,
service-wide rate limits, monitoring, key rotation, retention, backups,
privacy review and independent penetration testing. The RLS prevents normal
cross-tenant reads but does not protect against database-owner compromise,
malicious administrators or a compromised application runtime. Hash linkage
checks consistency, not legal evidentiary admissibility or immutability.
