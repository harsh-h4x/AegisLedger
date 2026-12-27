# Bounded case API benchmark

The benchmark runs against a disposable loopback PostgreSQL 16 service and actual FastAPI/Uvicorn HTTP server. Only synthetic fictional observations are used. No remote service calls, external data, real wallet records, production credentials or parallel loading.

## Reproduce

Provision an **empty, disposable local PostgreSQL database** named `aegis_benchmark`. The operator must have permission to run its schema migration, create a restricted temporary login, and insert a synthetic tenant/principal. Never run this against an existing service database. Destroy the disposable database/instance afterwards.

```sh
python -m pip install -r requirements.txt
# Set AEGIS_BENCH_ADMIN_DSN privately to the disposable 127.0.0.1 database.
python tests/case_benchmark.py
```

The isolated GitHub Actions workflow provisions this disposable service automatically. It publishes a JSON artifact and logs the measured output. The script uses one sequential HTTP client on loopback, excludes five warm-up case workflows, then measures 40 create/read/review workflows and 40 lists of 45 reviewed cases (160 measured requests). Each operation asserts expected HTTP status, audit consistency, and correct state. It captures elapsed time through JSON decoding in milliseconds, reports mean, median, nearest-rank p95 and min/max, and records individual observations plus runtime versions.

Do not treat these measurements as cloud latency, a capacity claim, a production SLA, stress-test results or a comparison against other implementations. The dataset is small and fully synthetic. PostgreSQL connection setup is included in the path. Host scheduling, database caches, dependency versions, hardware and TLS configuration impact results; this single-user workload does not establish concurrency, long-run retention, provider response, or Vercel behavior.

## Verified result — 27 December 2026

[Successful isolated benchmark run](https://github.com/harsh-h4x/AegisLedger/actions/runs/52111701159), source commit `7d13536b0c26426b313b7fe64234598ccc48df45`. All correctness assertions passed. [Raw timing samples and environment](benchmark-results.json).

Runner: GitHub-hosted Ubuntu x86_64, Linux 7.0.0-1024-azure, 4 logical CPUs, Python 3.12.16, PostgreSQL 16.16, FastAPI 0.169.0, Uvicorn 0.58.0, psycopg 3.3.11. Each response is decoded before the elapsed timer stops.

| Operation | n | mean ms | median ms | p95 ms | min ms | max ms |
|---|---:|---:|---:|---:|---:|---:|
| Create | 40 | 29.622 | 29.437 | 32.096 | 27.912 | 34.272 |
| Read | 40 | 19.151 | 18.923 | 20.500 | 17.991 | 21.894 |
| Review | 40 | 29.613 | 29.306 | 32.139 | 27.773 | 33.040 |
| List 45 reviewed cases | 40 | 28.463 | 28.466 | 29.551 | 27.395 | 30.438 |

These are measurements from one bounded run, not a throughput or enterprise-scale claim.
