import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from aegisledger.case_store import CaseStore, observation
from aegisledger.core import LedgerError
from aegisledger.network import SnapshotService, NetworkError, parse_blocks, aggregate_metrics
from aegisledger.server import make_server

def sample():
    return [{"id":"a"*64,"previousblockhash":"b"*64,"height":102,"timestamp":1700000000,"tx_count":12,"size":1000,"weight":4000},
            {"id":"b"*64,"previousblockhash":"c"*64,"height":101,"timestamp":1699999000,"tx_count":5,"size":600,"weight":2400}]

def record():
    return {"authorization":"owned-testnet","network":"testnet4","label":"owned-lab",
            "observed_at":"2026-01-01T12:00:00Z","expected_height":100,"observed_height":101,"transaction_count":12}

class NetworkTests(unittest.TestCase):
    def test_sample_and_cache(self):
        calls=[]
        service=SnapshotService(lambda n:(calls.append(n) or sample()))
        result=service.get("bitcoin")
        self.assertEqual(result["tip_height"],102)
        self.assertEqual(result["sample_total_transactions"],17)
        self.assertTrue(result["header_links_consistent"])
        self.assertFalse(result["cached"])
        self.assertTrue(service.get("bitcoin")["cached"])
        self.assertEqual(calls,["bitcoin"])
        service.get("testnet4")
        self.assertEqual(calls,["bitcoin","testnet4"])
    def test_invalid_data_and_unavailable(self):
        response=sample();response[0]["id"]="not-a-hash"
        svc=SnapshotService(lambda n:response)
        result=svc.get("bitcoin")
        self.assertEqual(result["provider_status"],"unavailable")
        self.assertEqual(result["blocks"],[])
        self.assertTrue(svc.get("bitcoin")["cached"])
    def test_unknown_network(self):
        with self.assertRaises(NetworkError):
            SnapshotService(lambda n:sample()).get("https://example.org")
    def test_header_discontinuity(self):
        rows=sample();rows[0]["previousblockhash"]="d"*64
        self.assertFalse(SnapshotService(lambda n:rows).get("bitcoin")["header_links_consistent"])
    def test_explainable_aggregates(self):
        x=aggregate_metrics(sample())
        self.assertEqual(x["sample_total_bytes"],1600)
        self.assertEqual(x["sample_total_transactions"],17)
        self.assertEqual(x["median_header_gap_seconds"],1000)
        self.assertEqual(x["adjacent_gap_count"],1)
        negative=sample();negative[0]["timestamp"]=1699998999
        self.assertEqual(aggregate_metrics(negative)["negative_header_gap_count"],1)
        single=aggregate_metrics(sample()[:1])
        self.assertIsNone(single["median_header_gap_seconds"])
        disconnected=sample();disconnected[0]["previousblockhash"]="d"*64
        self.assertIsNone(aggregate_metrics(disconnected)["median_header_gap_seconds"])
        self.assertFalse(aggregate_metrics(disconnected)["header_links_consistent"])
    def test_filter_fields(self):
        rows=sample();rows[0]["irrelevant_field"]="dropped"
        self.assertNotIn("irrelevant_field",parse_blocks(rows)[0])

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"cases.db";self.store=CaseStore(self.db)
    def test_persistence(self):
        c=self.store.create(record())
        self.assertEqual(c["state"],"unreviewed")
        self.assertTrue(c["audit_consistent"])
        self.assertEqual(c["cue"]["delta"],1)
        reopened=CaseStore(self.db)
        r=reopened.review(c["case_id"],"context-needed")
        self.assertEqual(r["state"],"reviewed")
        self.assertTrue(r["audit_consistent"])
        self.assertEqual(len(CaseStore(self.db).get(c["case_id"])["events"]),2)
        self.assertEqual(len(reopened.list()),1)
    def test_reject_identifiers(self):
        r=record();r["label"]="0x1234567890123456789012345678901234567890"
        with self.assertRaises(LedgerError):observation(r)
        r=record();r["address"]="private"
        with self.assertRaises(LedgerError):observation(r)
        r=record();r["network"]="bitcoin"
        with self.assertRaises(LedgerError):observation(r)
    def test_refuse_invalid_decision(self):
        c=self.store.create(record())
        with self.assertRaises(LedgerError):self.store.review(c["case_id"],"other")

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=CaseStore(Path(self.tmp.name)/"cases.db")
        self.server=make_server(self.store,SnapshotService(lambda n:sample()),0)
        self.t=threading.Thread(target=self.server.serve_forever,daemon=True);self.t.start()
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown);self.addCleanup(self.t.join,0.01)
        self.base=f"http://127.0.0.1:{self.server.server_port}"
    def call(self,path,value=None,headers=None):
        req=Request(self.base+path,data=None if value is None else json.dumps(value).encode(),
                    headers={"Content-Type":"application/json",**(headers or {})})
        with urlopen(req,timeout=3) as r: return r.status,json.loads(r.read())
    def test_end_to_end(self):
        with urlopen(self.base,timeout=3) as r:self.assertIn(b"Network & case console",r.read())
        self.assertEqual(self.call("/api/v1/health")[1]["status"],"ok")
        self.assertEqual(self.call("/api/v1/network/bitcoin")[1]["sample_count"],2)
        code,c=self.call("/api/v1/cases",record());self.assertEqual(code,201)
        code,new=self.call("/api/v1/cases/"+c["case_id"]+"/reviews",{"decision":"data-quality-issue"})
        self.assertEqual(code,201);self.assertTrue(new["audit_consistent"])
        self.assertEqual(self.call("/api/v1/cases")[1]["cases"][0]["state"],"reviewed")
    def test_reject_cross_origin(self):
        with self.assertRaises(HTTPError) as ctx:
            self.call("/api/v1/cases",record(),{"Origin":"https://example.org"})
        self.assertEqual(ctx.exception.code,403)
    def test_reject_host(self):
        with self.assertRaises(HTTPError) as ctx:
            self.call("/api/v1/health",headers={"Host":"example.org"})
        self.assertEqual(ctx.exception.code,403)
    def test_unknown_endpoint(self):
        with self.assertRaises(HTTPError) as ctx:self.call("/api/v1/network/not-real")
        self.assertEqual(ctx.exception.code,404)
