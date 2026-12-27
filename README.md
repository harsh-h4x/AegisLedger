# AegisLedger

Local-only fictional ledger review and compliance education lab. Designed to
demonstrate data validation, analyst disposition, reproducible evidence records,
and audit integrity checks rather than live transaction monitoring.

## Recruiter demo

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
