# AegisLedger

A blockchain network-metadata and ledger-review workspace with two backend paths: an authenticated FastAPI/PostgreSQL adapter for tenant-scoped cases and reviewers, and a loopback SQLite service for local development. It can retrieve a bounded recent-block sample for Bitcoin or Testnet4, then store explicitly redacted owned-testnet or fictional aggregate observations, review decisions and exports. The protected adapter also retains bounded public network sample history and reports per-sample transaction, byte and header timing aggregates. No wallet or transaction lookups, identity tracing, balances or automated compliance decisions.

[Protected service setup](docs/HOSTED.md) · [Local API contract](docs/API.md) · [Fictional static browser demo](https://harsh-h4x.github.io/demos/aegis/)

[Architecture diagram](docs/ARCHITECTURE.md) · [Local benchmark and reproducibility](docs/BENCHMARK.md)

No public authenticated backend has been deployed. The network metadata adapter was checked against Bitcoin (10 recent blocks with consistent reported links); Testnet4 was unavailable during that check. This is a provider snapshot, not independent consensus or whole-network verification.

## Release verification and deployment acceptance

**Verified source baseline (27 December 2026):** [f7973fb0](https://github.com/harsh-h4x/AegisLedger/commit/f7973fb07e223ad40f9c9db5c56044514bb3fc3e) · [CI run 52124365684](https://github.com/harsh-h4x/AegisLedger/actions/runs/52124365684). 6/6 jobs passed: four Python OS/version jobs, browser and protected-hosted PostgreSQL integration.

**Hosted acceptance gate:** Select an owner-authorized host with the PostgreSQL migrations and scoped runtime role/grants described in [the protected-service guide](docs/HOSTED.md). Verify HTTPS, synthetic case creation, reader/reviewer separation, persistence after re-authentication and bounded aggregate history. Testnet4 provider availability remains separately unverified; do not count an unavailable sample as successful network coverage.

Source verification, static demonstration and a deployed authenticated backend are different milestones. The successful CI used ephemeral test infrastructure, not a production tenant.

## Protected hosted adapter (optional)

The FastAPI/PostgreSQL adapter adds individual random credentials, reader and reviewer roles, tenant-scoped case records, row-level security and revocation. Browser reload requires signing in again; cases and public provider sample history persist in PostgreSQL. A shared 60-second cooldown and 96-attempt per-network retention limit cover hosted instances; history retrieval does not contact providers. The public demo exposes no case data. See [hosted setup, public aggregate history API and security boundaries](docs/HOSTED.md). No hosted backend has been deployed.

### Earlier local-backend browser captures

Actual v0.2 local SQLite backend workflow (fictional observation, durable review and export); these captures are not of the protected adapter:

![Local backend browser case workflow](docs/aegisledger-backend.png)

![Actual browser workflow snapshots](docs/aegisledger-backend.gif)

[Successful v0.2 test run and original artifact](https://github.com/harsh-h4x/AegisLedger/actions/runs/52101705497).

### Protected hosted browser test

Actual Chromium on an isolated PostgreSQL test service, after reload and re-authentication; only synthetic records and ephemeral test principal IDs. The [six-job v0.3 CI run](https://github.com/harsh-h4x/AegisLedger/actions/runs/52102585720) passed, including the hosted isolation, role checks, revocation, review persistence and browser workflow. This is not a public deployment.

![Hosted console with persisted fixture case](docs/aegisledger-hosted.png)

---

## Local development and earlier demonstrations

The following SQLite backend and fictional CLI/browser demos are separate from the protected PostgreSQL service.

## Start the backend

**Local SQLite development backend.** No production authentication; bind to loopback only.

```sh
python -m pip install .
aegisledger-server --db aegisledger.sqlite --port 8086
```

Open `http://127.0.0.1:8086/`. The console can fetch a bounded recent-block sample, create a case from explicitly redacted owned-testnet or fictional counts, record a human training disposition, and export the reviewed record. Cases survive server restarts. The local API has a fixed loopback listen address and rejects foreign Host/Origin values. It does not contain production authentication; do not expose it to the internet. API contracts and examples: [docs/API.md](docs/API.md).

Network requests use the [documented Blockstream Esplora API](https://github.com/Blockstream/esplora/blob/master/API.md), only `/blocks` for Bitcoin or Testnet4. Requests occur on demand and are cached for 60 seconds, with fixed destinations, no redirects and bounded response size. Unavailable or invalid samples are labeled unavailable. The sample shows header links, height/time and aggregate transaction and byte counts; it is not independent verification of blockchain consensus or network-wide availability. Actual local check on 27 December 2026 returned 10 recent Bitcoin blocks with consistent links; Testnet4 was unavailable during that check. Automated tests substitute a controlled provider response, so CI does not depend on external network access.

## Local CLI demonstration

**Earlier fictional offline workflow.** Python 3.10+; zero runtime dependencies. Install from the source directory:

```sh
python -m pip install .
aegisledger analyze demo/fictional.json --html dashboard.html > report.json
aegisledger review report.json fictional-tx-c context-needed --observed 2026-01-01T13:00:00Z > reviewed.json
aegisledger verify reviewed.json
```

Open dashboard.html locally, filter three fictional chain labels, and explore the
wallet relationship graph. Each edge represents a recorded synthetic transaction.
The CLI report contains exact records, explanatory review events and a SHA-256
linked local audit trail. JSON may serve as a training handoff into other systems.

## Design

Explicit fictional schema -> validate/normalize -> transparent toy review markers
-> shared event JSON -> checksum chain -> local HTML dashboard and analyst
disposition. Events include schema_version "1", source "aegis-ledger", stable
event_id, observed_at (UTC), event_type, severity, summary, and opaque local
evidence_refs. Only fictional wallet/transaction labels are accepted, no actual
network addresses. Three fixture chain labels illustrate data normalization, not
live blockchain interoperability.

The review cues are artificial classroom markers; a self-transfer raises a
data-quality question and a toy marker value merely asks for context. They are
not real AML thresholds, sanctions findings, investment advice or evidence of
illicit behavior. Human decisions are illustrative, not actual clearances or
compliance certification.

The output is inspectable but not immutable: anyone with write access could
rewrite the entire chain and recompute hashes; without trusted external
anchoring, integrity verification proves only internal consistency. No private keys, funds, tokens, payments, wallet identification or real sanctions data. The original fictional CLI does not make network calls; the separate backend has only the bounded aggregate provider adapter described above. This is not an enterprise AML system or legal decision authority.

```sh
python -m unittest discover -s tests -v
```

## Browser workspace

**Earlier fictional static demo.** **[Open the interactive browser workspace](https://harsh-h4x.github.io/demos/aegis/).** No sign-in, account or hosted backend required.

Open [web/index.html](web/index.html) from a local directory in a modern browser
or serve it through any free static HTTPS host. Filter fixture networks and
review states, inspect directed relationships and transaction details, record a
training disposition, verify the local SHA-256 chain and download JSON. Data stays
in browser memory; the app makes no network calls and has no third-party assets.
This is a usable fictional-ledger workshop workspace, not a live-chain service.
The prior command-line entry point provides the same synthetic event schema
and can independently verify the exported report audit.


Optional browser acceptance test: install Playwright, Pillow and Chromium in
your local development environment, set `CHROMIUM` to an alternate Chromium executable if needed, then run `python tests/browser_smoke.py`. It captures the actual workflow
after validating filter, inspect, review, export, reset and mobile layout.

Browser CI runs the actual Chromium interaction and uploads captures as workflow artifacts. The DOM-mock check and independent Python verification can also be run without a browser: `node tests/web_smoke.cjs report.json && python -m aegisledger verify report.json`.

## Verified browser walkthrough

Actual Chromium captures from the fictional workflow: filter fixture-beta, inspect a transaction, record a training disposition, check the checksum chain and download the report. All four Python matrix jobs and the real-browser job passed in [this CI run](https://github.com/harsh-h4x/AegisLedger/actions/runs/52096090815); the downloadable browser artifact is linked on that run. No live blockchain data was used.

![Actual Chromium view of fictional reviewed transaction](docs/aegisledger-browser.png)

![Actual Chromium workflow screenshots animated as a four-frame GIF](docs/aegisledger-workflow.gif)
