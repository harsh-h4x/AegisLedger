"""Bounded loopback benchmark for the authenticated case API.

Run only against an empty, disposable local aegis_benchmark PostgreSQL database.
No network snapshot requests, externally supplied cases, or concurrent load.
"""
import json
import math
import os
import platform
import secrets
import socket
import statistics
import threading
import time
from importlib.metadata import version
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
import uvicorn

from aegisledger.hosted_api import create_app
from aegisledger.hosted_store import HostedStore, token_digest

ROOT = Path(__file__).resolve().parents[1]
WARMUP = 5
SAMPLES = 40

def summarize(values):
    ordered = sorted(values)
    return {"n": len(values), "mean_ms": round(statistics.mean(values), 3),
            "median_ms": round(statistics.median(values), 3),
            "p95_ms": round(ordered[math.ceil(.95 * len(values)) - 1], 3),
            "min_ms": round(ordered[0], 3), "max_ms": round(ordered[-1], 3)}

def main():
    admin = os.environ["AEGIS_BENCH_ADMIN_DSN"]
    config = conninfo_to_dict(admin)
    if config.get("host") != "127.0.0.1" or config.get("dbname") != "aegis_benchmark":
        raise SystemExit("Use a disposable local aegis_benchmark database on 127.0.0.1")
    if set(config) - {"host", "port", "dbname", "user", "password", "sslmode"}:
        raise SystemExit("Unsupported connection settings")
    role = "bench_" + uuid4().hex
    tenant, principal = uuid4(), uuid4()
    password, credential = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with psycopg.connect(admin, connect_timeout=5) as db:
        if db.execute("SELECT count(*) FROM pg_tables WHERE schemaname='public'").fetchone()[0]:
            raise SystemExit("Refusing nonempty database; use a new disposable database")
        pg_version = db.execute("SHOW server_version").fetchone()[0]
        db.execute((ROOT / "migrations/001_hosted.sql").read_text())
        db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS").format(sql.Identifier(role), sql.Literal(password)))
        for statement in ("GRANT USAGE ON SCHEMA public TO {}", "GRANT SELECT ON aegis_principals TO {}",
                          "GRANT SELECT, INSERT ON aegis_cases TO {}", "GRANT UPDATE(events,audit) ON aegis_cases TO {}"):
            db.execute(sql.SQL(statement).format(sql.Identifier(role)))
        db.execute("INSERT INTO aegis_tenants VALUES(%s)", (tenant,))
        db.execute("INSERT INTO aegis_principals(principal_id,tenant_id,token_sha256,role) VALUES(%s,%s,%s,'reviewer')",
                   (principal, tenant, token_digest(credential)))
    store = HostedStore(make_conninfo(admin, user=role, password=password))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(store=store), host="127.0.0.1",
                                           port=port, log_level="warning", access_log=False))
    worker = threading.Thread(target=server.run, daemon=True)
    worker.start()
    client = build_opener(ProxyHandler({}))
    samples = {key: [] for key in ("create", "read", "review", "list_45_cases")}
    def call(method, path, expected, payload=None):
        body = None if payload is None else json.dumps(payload).encode()
        request = Request(f"http://127.0.0.1:{port}/api/v1{path}", method=method, data=body,
                          headers={"Authorization": "Bearer " + credential, "Content-Type": "application/json"})
        start = time.perf_counter_ns()
        with client.open(request, timeout=10) as response:
            assert response.status == expected
            result = json.loads(response.read())
        return result, (time.perf_counter_ns() - start) / 1e6
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(.05)
        assert server.started, "local API did not start"
        assert call("GET", "/session", 200)[0]["role"] == "reviewer"
        for i in range(WARMUP + SAMPLES):
            fixture = {"authorization": "fictional-fixture", "network": "fixture",
                       "label": f"fixture-bench{i}", "observed_at": "2026-01-01T12:00:00Z",
                       "expected_height": 100, "observed_height": 101, "transaction_count": 12}
            made, create_ms = call("POST", "/cases", 201, fixture)
            case = "/cases/" + made["case_id"]
            read, read_ms = call("GET", case, 200)
            assert read["observation"] == fixture and read["audit_consistent"]
            review, review_ms = call("POST", case + "/reviews", 201, {"decision": "data-quality-issue"})
            assert review["audit_consistent"] and review["state"] == "reviewed"
            if i >= WARMUP:
                for key, value in (("create", create_ms), ("read", read_ms), ("review", review_ms)):
                    samples[key].append(value)
        for _ in range(SAMPLES):
            listed, elapsed = call("GET", "/cases", 200)
            assert len(listed["cases"]) == WARMUP + SAMPLES
            assert all(c["state"] == "reviewed" and c["audit_consistent"] for c in listed["cases"])
            samples["list_45_cases"].append(elapsed)
    finally:
        server.should_exit = True
        worker.join(10)
    report = {"method": "single sequential client, localhost HTTP request + response JSON decode",
              "environment": {"platform": platform.platform(), "python": platform.python_version(),
                              "logical_cpus": os.cpu_count(), "postgresql": pg_version,
                              "fastapi": version("fastapi"), "uvicorn": version("uvicorn"),
                              "psycopg": version("psycopg")},
              "warmup_case_workflows": WARMUP, "measured_case_workflows": SAMPLES,
              "requests_measured": sum(map(len, samples.values())), "all_assertions_passed": True,
              "metrics": {key: summarize(values) for key, values in samples.items()},
              "samples_ms": {key: [round(v, 6) for v in values] for key, values in samples.items()}}
    rendered = json.dumps(report, indent=2)
    print(rendered)
    Path("case-benchmark.json").write_text(rendered + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
