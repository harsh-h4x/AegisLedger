# AegisLedger local API v1

Run `aegisledger-server --db aegisledger.sqlite --port 8086` and open
`http://127.0.0.1:8086/`. All requests use the same localhost service,
and the SQLite database is persisted at the selected path.

## Routes

| Method | Path | Purpose |
|---|---|---|
| GET | /api/v1/health | Local API liveness (not chain health) |
| GET | /api/v1/network/bitcoin | Fixed provider recent-block snapshot |
| GET | /api/v1/network/testnet4 | Fixed Testnet4 provider snapshot |
| GET | /api/v1/cases | Most recent 100 case records |
| POST | /api/v1/cases | Create redacted testnet or fictional observation |
| GET | /api/v1/cases/{id} | Retrieve reviewed case and audit (JSON export) |
| POST | /api/v1/cases/{id}/reviews | Append training disposition |

Status codes: 200 read success, 201 new case or review, 400 invalid fields,
403 non-local Host/Origin, 404 unknown path/network/case,
415 non-JSON POST, 503 unavailable provider, 500 local storage failure.
No arbitrary URL parameters, wallet lookups, address or transaction searches.

## Create a case

Example (fictional, no live transaction data):

```json
{"authorization":"fictional-fixture","network":"fixture","label":"fixture-example",
"observed_at":"2026-01-01T12:00:00Z","expected_height":100,"observed_height":101,
"transaction_count":12}
```

For explicitly authorized redacted owned-testnet observations, set
authorization to `owned-testnet`, network to `testnet4` or `signet`, label
to a local opaque identifier beginning `owned-`, and supply aggregate values.
The service does not verify the user's ownership declaration. Do not include real
addresses, account identifiers, transaction hashes, secrets or any personal data.
No free-text fields are accepted. Maximum 1,000 stored cases; 50 reviews per case.

Review using `{"decision":"context-needed"}`, `data-quality-issue` or
`closed-no-finding`. These are training dispositions, not certified decisions.
Retrieve the record to export its shared event schema and local checksum links.

## Provider snapshots

The source is the official Esplora `/blocks` route for one of two fixed networks.
For each of at most ten blocks, returned fields are block/previous block hashes,
height, timestamp, transaction count, block byte size and weight. The response
also reports sample-count, total transaction count, mean block byte size, whether
the consecutive provider-reported header links agree, and observation time.
This cannot prove global network health, chain finality or independent consensus.
Provider snapshots are not retained as case evidence unless the user supplies a
separate explicitly owned/testnet-redacted observation. No user record is sent
to the public provider. Failures return an explicit unavailable response; never
label synthetic data as live.

The service is single-workstation only. SQLite is not encrypted, and its hash
chain protects against accidental inconsistency, not an attacker capable of
rewriting all records and hashes. No account/authentication, multi-user access
control, external exposure or compliance certification.
