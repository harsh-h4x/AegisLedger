import copy
import json
import unittest
from pathlib import Path
from aegisledger.core import LedgerError,evaluate,review,verify
from aegisledger.cli import dashboard
fixture=json.loads((Path(__file__).resolve().parents[1]/"demo"/"fictional.json").read_text())

class LedgerTests(unittest.TestCase):
    def test_events(self):
        r=evaluate(fixture)
        self.assertEqual(len(r["events"]),4)
        kinds={e["event_type"] for e in r["events"]}
        self.assertIn("fixture.self-transfer",kinds)
        self.assertIn("fixture.marker-value",kinds)
        self.assertTrue(verify(r["audit"]))

    def test_event_schema(self):
        for e in evaluate(fixture)["events"]:
            self.assertEqual(set(e),{"schema_version","source","event_id","observed_at","event_type","severity","summary","evidence_refs"})
            self.assertEqual(e["schema_version"],"1")
            self.assertEqual(e["source"],"aegis-ledger")

    def test_deterministic(self):
        self.assertEqual(evaluate(fixture),evaluate(fixture))

    def test_tamper(self):
        r=evaluate(fixture)
        r["audit"][0]["event"]["summary"]="changed"
        self.assertFalse(verify(r["audit"]))

    def test_review(self):
        r=evaluate(fixture)
        new=review(r,"fictional-tx-c","context-needed","2026-01-01T13:00:00Z")
        self.assertEqual(len(new["events"]),5)
        self.assertTrue(verify(new["audit"]))
        self.assertEqual(new["events"][-1]["event_type"],"fixture.review")
        self.assertEqual(len(r["events"]),4)

    def test_review_duplicate(self):
        r=review(evaluate(fixture),"fictional-tx-c","context-needed","2026-01-01T13:00:00Z")
        with self.assertRaises(LedgerError):
            review(r,"fictional-tx-c","context-needed","2026-01-01T13:00:00Z")

    def test_wrong_id(self):
        with self.assertRaises(LedgerError):
            review(evaluate(fixture),"fictional-tx-unknown","context-needed","2026-01-01T13:00:00Z")

    def test_review_time(self):
        with self.assertRaises(LedgerError):
            review(evaluate(fixture),"fictional-tx-c","context-needed","2025-01-01T13:00:00Z")

    def test_invalid_fixture(self):
        for field,value in [("sender","real-address"),("id","non-fictional"),("chain","real-chain"),("units",True),("units",0),("observed_at","2026-01-01")]:
            d=copy.deepcopy(fixture);d["transactions"][0][field]=value
            with self.subTest(field=field),self.assertRaises(LedgerError):evaluate(d)

    def test_nonfictional(self):
        d=copy.deepcopy(fixture);d["fictional"]=False
        with self.assertRaises(LedgerError):evaluate(d)

    def test_duplicate_id(self):
        d=copy.deepcopy(fixture);d["transactions"].append(copy.deepcopy(d["transactions"][0]))
        with self.assertRaises(LedgerError):evaluate(d)

    def test_dashboard(self):
        page=dashboard(evaluate(fixture))
        self.assertIn("Filter fixture network",page)
        self.assertIn("fictional-wallet-amber",page)
        self.assertIn("No live",page.replace("no live","No live"))
