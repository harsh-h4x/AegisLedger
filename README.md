# AegisLedger

A training workspace for reviewing fictional ledger transactions, recording analyst decisions and checking the consistency of exported evidence with SHA-256 links. Includes a Python CLI and browser interface. Not a live blockchain monitor.

[Open the browser workspace](https://harsh-h4x.github.io/demos/aegis/)

## Local CLI demonstration

Python 3.10+; zero runtime dependencies. Install from the source directory:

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
anchoring, integrity verification proves only internal consistency. No private
keys, funds, tokens, payments, network calls, wallet identification, live
blockchain or real sanctions data. This lab is not an enterprise AML system;
it has no live ingestion, authenticated identity, access control or legal
decision authority.

```sh
python -m unittest discover -s tests -v
```

## Browser workspace

**[Open the interactive browser workspace](https://harsh-h4x.github.io/demos/aegis/).** No sign-in, account or hosted backend required.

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
