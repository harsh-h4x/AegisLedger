"""Durable local case records for redacted, user-owned testnet observations."""
from __future__ import annotations
from contextlib import closing
from datetime import datetime
import json
import re
import sqlite3
from uuid import uuid4

from .core import LedgerError, chain, digest, utc, verify
from .network import timestamp

LABEL = re.compile(r"(?:owned|fixture)-[a-z0-9]{1,24}")
ID = re.compile(r"case-[0-9a-f]{32}")
DECISIONS = ("context-needed","data-quality-issue","closed-no-finding")
FIELDS = {"authorization","network","label","observed_at","expected_height","observed_height","transaction_count"}

def observation(value):
    if not isinstance(value,dict) or set(value)!=FIELDS:
        raise LedgerError("exact redacted observation fields required")
    if value["authorization"] not in ("owned-testnet","fictional-fixture"):
        raise LedgerError("authorization must identify an owned testnet or fictional fixture")
    expected=("testnet4","signet") if value["authorization"]=="owned-testnet" else ("fixture",)
    if value["network"] not in expected:
        raise LedgerError("network does not match authorization declaration")
    label=value["label"]
    prefix="owned-" if value["authorization"]=="owned-testnet" else "fixture-"
    if not isinstance(label,str) or not LABEL.fullmatch(label) or not label.startswith(prefix):
        raise LedgerError("use an opaque local label, not an address or identity")
    for field,limit in (("expected_height",10**10),("observed_height",10**10),("transaction_count",10**7)):
        if type(value[field]) is not int or not 0<=value[field]<=limit:
            raise LedgerError("invalid aggregate count")
    return {**value,"observed_at":utc(value["observed_at"])}

def case_event(case_id, kind, severity, summary, observed):
    body={"schema_version":"1","source":"aegis-ledger","observed_at":observed,
          "event_type":kind,"severity":severity,"summary":summary,"evidence_refs":[case_id]}
    return {"event_id":"aegis-"+digest(body)[:32],**body}

def case_cue(record):
    delta=record["observed_height"]-record["expected_height"]
    return {"delta":delta,"state":"review-needed" if delta else "matched",
            "explanation":"Observed height differs from supplied expectation; inspect observation provenance." if delta else "Observed height matches the user-supplied expectation.",
            "limits":"Not an AML finding, chain verification, anomaly probability, or compliance decision."}

class CaseStore:
    def __init__(self,path):
        self.path=str(path)
        with closing(self._db()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, observation TEXT NOT NULL, events TEXT NOT NULL, audit TEXT NOT NULL)")
    def _db(self):
        db=sqlite3.connect(self.path,timeout=5)
        db.row_factory=sqlite3.Row
        return db
    def create(self, value):
        record=observation(value)
        if datetime.fromisoformat(record["observed_at"].replace("Z","+00:00")) > datetime.fromisoformat(timestamp().replace("Z","+00:00")):
            raise LedgerError("observation is in the future")
        case_id="case-"+uuid4().hex
        cue=case_cue(record)
        first=case_event(case_id,"case.observation","low" if cue["delta"] else "info",
                         cue["explanation"]+" Observation digest: "+digest(record),record["observed_at"])
        events=[first]
        with closing(self._db()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM cases").fetchone()[0] >= 1000:
                raise LedgerError("local case limit reached")
            db.execute("INSERT INTO cases VALUES (?,?,?,?)",(case_id,json.dumps(record),json.dumps(events),json.dumps(chain(events))))
        return self.get(case_id)
    def _decode(self,row):
        if row is None:
            raise KeyError("case not found")
        rec=json.loads(row["observation"]);events=json.loads(row["events"]);audit=json.loads(row["audit"])
        valid=verify(audit) and [e["event"] for e in audit]==events and bool(events) and events[0]["summary"].endswith(digest(rec))
        return {"schema_version":"1","case_id":row["id"],"observation":rec,"cue":case_cue(rec),
                "events":events,"audit":audit,"audit_consistent":valid,
                "state":"reviewed" if any(e["event_type"]=="case.review" for e in events) else "unreviewed"}
    def get(self,case_id):
        if not isinstance(case_id,str) or not ID.fullmatch(case_id):
            raise KeyError("case not found")
        with closing(self._db()) as db:
            return self._decode(db.execute("SELECT * FROM cases WHERE id=?",(case_id,)).fetchone())
    def list(self):
        with closing(self._db()) as db:
            rows=db.execute("SELECT * FROM cases ORDER BY rowid DESC LIMIT 100").fetchall()
            return [self._decode(row) for row in rows]
    def review(self,case_id,decision):
        if decision not in DECISIONS:
            raise LedgerError("invalid review disposition")
        if not isinstance(case_id,str) or not ID.fullmatch(case_id):
            raise KeyError("case not found")
        with closing(self._db()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            current=self._decode(db.execute("SELECT * FROM cases WHERE id=?",(case_id,)).fetchone())
            if not current["audit_consistent"]:
                raise LedgerError("stored audit mismatch; review refused")
            if len(current["events"])>=51:
                raise LedgerError("case review limit reached")
            now=timestamp()
            events=[*current["events"],case_event(case_id,"case.review","info","Human training disposition: "+decision,now)]
            if events[-1]["event_id"] in {e["event_id"] for e in events[:-1]}:
                raise LedgerError("duplicate decision within same second")
            db.execute("UPDATE cases SET events=?,audit=? WHERE id=?",(json.dumps(events),json.dumps(chain(events)),case_id))
        return self.get(case_id)
