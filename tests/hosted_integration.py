"""Integration test against an isolated CI PostgreSQL service; no production credentials."""
import os
from pathlib import Path
import secrets
import socket
import threading
import time
from uuid import uuid4
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
import uvicorn
from aegisledger.hosted_api import create_app
from aegisledger.hosted_store import HostedStore, token_digest
from aegisledger.network import SnapshotService, NetworkError

ROOT = Path(__file__).resolve().parents[1]
ADMIN = os.environ["AEGIS_TEST_ADMIN_DSN"]
role = "runtime_" + uuid4().hex
password = secrets.token_urlsafe(32)
tenant_a, tenant_b = uuid4(), uuid4()
principals = [(uuid4(), tenant_a, "reviewer"), (uuid4(), tenant_a, "reader"), (uuid4(), tenant_b, "reviewer")]
tokens = {p[0]: secrets.token_urlsafe(32) for p in principals}
with psycopg.connect(ADMIN) as db:
    db.execute((ROOT / "migrations/001_hosted.sql").read_text())
    db.execute((ROOT / "migrations/002_network_history.sql").read_text())
    db.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} NOSUPERUSER NOBYPASSRLS").format(sql.Identifier(role), sql.Literal(password)))
    for statement in ("GRANT USAGE ON SCHEMA public TO {}", "GRANT SELECT ON aegis_principals TO {}",
                      "GRANT SELECT, INSERT ON aegis_cases TO {}", "GRANT UPDATE(events,audit) ON aegis_cases TO {}",
                      "GRANT SELECT, INSERT, DELETE ON aegis_network_samples TO {}"):
        db.execute(sql.SQL(statement).format(sql.Identifier(role)))
    for tenant in (tenant_a, tenant_b):
        db.execute("INSERT INTO aegis_tenants VALUES(%s)", (tenant,))
    for pid, tenant, access in principals:
        db.execute("INSERT INTO aegis_principals(principal_id,tenant_id,token_sha256,role) VALUES(%s,%s,%s,%s)",
                   (pid, tenant, token_digest(tokens[pid]), access))
dsn = make_conninfo(ADMIN, user=role, password=password)
store = HostedStore(dsn)
provider_calls=[]
def fixture_provider(network):
    provider_calls.append(network)
    if network=="testnet4":
        raise NetworkError("fixture unavailable")
    return [{"id":"a"*64,"previousblockhash":"b"*64,"height":102,"timestamp":1700000000,"tx_count":12,"size":1000,"weight":4000},
            {"id":"b"*64,"previousblockhash":"c"*64,"height":101,"timestamp":1699999000,"tx_count":5,"size":600,"weight":2400}]
app = create_app(store=store,snapshots=SnapshotService(fixture_provider))
auth = lambda i: {"Authorization": "Bearer " + tokens[principals[i][0]]}
fixture = {"authorization":"fictional-fixture","network":"fixture","label":"fixture-apicase","observed_at":"2026-01-01T12:00:00Z","expected_height":100,"observed_height":101,"transaction_count":12}
with TestClient(app) as api:
    assert api.get("/api/v1/cases").status_code == 401
    assert api.get("/api/v1/cases", headers={"Authorization":"Bearer " + secrets.token_urlsafe(32)}).status_code == 401
    assert api.get("/api/v1/session", headers=auth(0)).json()["role"] == "reviewer"
    assert api.get("/api/v1/network/bitcoin").status_code == 401
    assert api.get("/api/v1/network/bitcoin/history").status_code == 401
    assert api.get("/api/v1/network/no-such-chain/history", headers=auth(0)).status_code == 404
    assert api.get("/api/v1/network/bitcoin/history", headers=auth(1)).json()["history"] == []
    assert provider_calls == []
    snap=api.get("/api/v1/network/bitcoin",headers=auth(0))
    assert snap.status_code==200,snap.text
    assert snap.json()["sample_total_bytes"]==1600 and snap.json()["median_header_gap_seconds"]==1000
    assert snap.json()["cached"] is False
    other_app=create_app(store=HostedStore(dsn),snapshots=SnapshotService(fixture_provider))
    with TestClient(other_app) as other:
        cached=other.get("/api/v1/network/bitcoin",headers=auth(2)).json()
        assert cached["cached"] and cached["sample_total_transactions"]==17
        rows=other.get("/api/v1/network/bitcoin/history",headers=auth(2)).json()["history"]
        assert len(rows)==1 and rows[0]["sample_total_transactions"]==17
        assert "blocks" not in rows[0] and "tenant_id" not in rows[0]
        assert provider_calls==["bitcoin"]
        unavailable=other.get("/api/v1/network/testnet4",headers=auth(1))
        assert unavailable.status_code==503
        failed=other.get("/api/v1/network/testnet4/history",headers=auth(1)).json()["history"]
        assert len(failed)==1 and failed[0]["provider_status"]=="unavailable"
        assert failed[0]["sample_total_transactions"] is None
        assert other.get("/api/v1/network/testnet4",headers=auth(0)).status_code==503
        assert provider_calls==["bitcoin","testnet4"]
    # Insert bounded, old public samples to exercise persistence and pruning.
    with psycopg.connect(ADMIN) as db:
        db.execute("""INSERT INTO aegis_network_samples(network,recorded_at,snapshot)
                      SELECT 'bitcoin',clock_timestamp() - (n * interval '2 minutes'),snapshot
                        FROM aegis_network_samples CROSS JOIN generate_series(1,100) n
                       WHERE network='bitcoin'""")
        db.execute("UPDATE aegis_network_samples SET recorded_at=recorded_at-interval '61 seconds' WHERE network='bitcoin'")
    with TestClient(create_app(store=HostedStore(dsn),snapshots=SnapshotService(fixture_provider))) as other:
        assert other.get("/api/v1/network/bitcoin",headers=auth(0)).status_code==200
        h=other.get("/api/v1/network/bitcoin/history",headers=auth(0)).json()
        assert len(h["history"])==h["retention_limit"]==96
        with psycopg.connect(ADMIN) as db:
            assert db.execute("SELECT count(*) FROM aegis_network_samples WHERE network='bitcoin'").fetchone()[0]==96
    assert provider_calls==["bitcoin","testnet4","bitcoin"]
    created = api.post("/api/v1/cases", json=fixture, headers=auth(0))
    assert created.status_code == 201, created.text
    case = created.json()["case_id"]
    assert api.get("/api/v1/cases/"+case, headers=auth(1)).status_code == 200
    assert api.post("/api/v1/cases", json=fixture, headers=auth(1)).status_code == 403
    assert api.post("/api/v1/cases/"+case+"/reviews", json={"decision":"context-needed"}, headers=auth(1)).status_code == 403
    assert api.get("/api/v1/cases", headers=auth(2)).json()["cases"] == []
    assert api.get("/api/v1/cases/"+case, headers=auth(2)).status_code == 404
    assert api.post("/api/v1/cases/"+case+"/reviews", json={"decision":"context-needed"}, headers=auth(2)).status_code == 404
    reviewed = api.post("/api/v1/cases/"+case+"/reviews", json={"decision":"data-quality-issue"}, headers=auth(0))
    assert reviewed.status_code == 201, reviewed.text
    assert reviewed.json()["audit_consistent"]
    assert HostedStore(dsn).get(store.authenticate(tokens[principals[0][0]]), case)["state"] == "reviewed"
    with psycopg.connect(dsn) as db:
        assert db.execute("SELECT count(*) FROM aegis_cases").fetchone()[0] == 0
        db.execute("SELECT set_config('aegis.tenant_id',%s,true)",(str(tenant_b),))
        assert db.execute("SELECT count(*) FROM aegis_cases WHERE case_id=%s",(case,)).fetchone()[0] == 0
    try:
        HostedStore(ADMIN).authenticate(tokens[principals[0][0]])
    except RuntimeError:
        pass
    else:
        raise AssertionError("unsafe database privilege accepted")
    assert api.get("/").headers["cache-control"] == "no-store"
    assert api.post("/api/v1/cases", content=b"x"*33000, headers={**auth(0),"Content-Type":"application/json"}).status_code == 413

# Hosted browser flow: actual backend and real PostgreSQL, no external data.
sock = socket.socket()
sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]; sock.close()
server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=port,log_level="warning"))
worker=threading.Thread(target=server.run,daemon=True);worker.start()
for _ in range(100):
    if server.started: break
    time.sleep(.05)
assert server.started
try:
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1250,"height":1150})
        def login(i):
            page.locator("#credential").fill(tokens[principals[i][0]])
            page.locator("#login button").click()
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.locator("#credential")).to_have_value("")
        page.goto(f"http://127.0.0.1:{port}")
        expect(page.locator("#workspace")).to_be_hidden()
        login(0)
        expect(page.locator("#historyStatus")).to_contain_text("96 saved attempts")
        page.locator("#fetch").click()
        expect(page.locator("#netResult")).to_contain_text("1600 bytes")
        expect(page.locator("#netResult")).to_contain_text("median signed header gap 1000s")
        expect(page.locator("#blocks")).to_contain_text("102")
        page.select_option("#network","testnet4")
        expect(page.locator("#history")).to_contain_text("unavailable")
        expect(page.locator("#historyStatus")).to_contain_text("0/1 saved attempts available")
        expect(page.locator("#historyStatus")).to_contain_text("not network uptime")
        page.select_option("#network","bitcoin")
        expect(page.locator("#historyStatus")).to_contain_text("96 saved attempts")
        page.locator("#intake button").click()
        expect(page.locator("#intakeStatus")).to_contain_text("Case stored")
        expect(page.locator("#caseDetail")).to_contain_text("audit consistent: true")
        page.select_option("#decision","closed-no-finding")
        page.locator("#review").click()
        expect(page.locator("#caseStatus")).to_contain_text("Review saved")
        expect(page.locator("#caseDetail")).to_contain_text("2 events")
        page.reload()
        expect(page.locator("#workspace")).to_be_hidden()
        login(0)
        expect(page.locator("#cases")).to_contain_text("fixture-example")
        expect(page.locator("#cases")).to_contain_text("reviewed")
        # Capture after credential cleared, no user-supplied or live observation.
        page.screenshot(path=str(ROOT/"docs/aegisledger-hosted.png"),full_page=True)
        page.locator("#logout").click()
        expect(page.locator("#workspace")).to_be_hidden()
        login(2)
        expect(page.locator("#cases")).not_to_contain_text("fixture-example")
        page.locator("#logout").click()
        expect(page.locator("#workspace")).to_be_hidden()
        login(1)
        expect(page.locator("#cases")).to_contain_text("fixture-example")
        expect(page.locator("#intake button")).to_be_disabled()
        page.locator("#cases button").first.click()
        expect(page.locator("#caseDetail")).to_contain_text("audit consistent: true")
        expect(page.locator("#review")).to_be_disabled()
        browser.close()
finally:
    server.should_exit=True
    worker.join(5)
with psycopg.connect(ADMIN) as db:
    db.execute("UPDATE aegis_principals SET active=false WHERE principal_id=%s",(principals[0][0],))
with TestClient(app) as api:
    assert api.get("/api/v1/cases", headers=auth(0)).status_code == 401
print("PostgreSQL integration verified: credential isolation, tenant RLS, reader restrictions, cross-tenant denial, review persistence, revocation, durable public aggregate cooldown/history/retention and Chromium.")
