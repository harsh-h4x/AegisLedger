# AegisLedger architecture

Current v0.3 protected-service path, as implemented in the repository.

```mermaid
flowchart LR
    U["Reviewer / reader browser<br/>credential kept in page memory"] -->|Same-origin HTTP| A["FastAPI v1<br/>hosted_api.py"]
    A -->|Hashed token lookup| P["PostgreSQL<br/>active principals / roles"]
    A -->|Reviewer only: create & review| S["HostedStore<br/>validation + tenant-scoped SQL"]
    A -->|Reader or reviewer: list & get| S
    S -->|Restricted runtime role<br/>transaction-local tenant ID| C["PostgreSQL cases<br/>forced row-level security"]
    C -->|Observation + events + audit| S
    S -->|Audit consistency check| A
    A -->|Manual aggregate network request| N["SnapshotService<br/>fixed endpoints / per-process cache"]
    N -->|Public recent-block metadata only| E["Esplora Bitcoin / Testnet4"]
    O["Database operator<br/>migration / provisioning"] -.-> P
    O -.-> C
    D["GitHub Pages static demo<br/>fictional, client-side"] 
    L["Local Python API<br/>SQLite, single workstation"]
```

The public Pages demonstration and single-workstation SQLite API are **separate** from the protected FastAPI service, not connected to its PostgreSQL store. The hosted application serves its own browser from the same origin. It is deployable source, not a verified public deployment. See [deployment and role requirements](HOSTED.md) and [local API](API.md).

The protected API checks active individual bearer credentials using SHA-256 digests, limits mutations to reviewers, and queries case data by tenant. PostgreSQL enforces row-level security on cases; the runtime role must not own the case table or possess superuser/BYPASSRLS privileges. Review events are checked for audit-chain consistency. This is not immutable storage or proof of legal provenance.

Manual network snapshots provide recent-block metadata and aggregate counts only, not addresses, individual transfers, funds, identity attribution or transaction investigation. Provider availability is explicitly reported. The snapshot API does not send case observations to providers or automatically store snapshots in cases.

## Performance evidence

[Bounded local authenticated API benchmark](BENCHMARK.md), isolated and reproducible. The benchmark deliberately excludes provider requests and deployment latency.
