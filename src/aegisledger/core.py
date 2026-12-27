"""Fictional-only input validation, transparent review signals and audit chain."""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path

CHAINS = {"fixture-alpha", "fixture-beta", "fixture-gamma"}
MAX_BYTES = 262144
MAX_ROWS = 250
WALLET = re.compile(r"fictional-wallet-[a-z0-9]{1,16}")
TX_ID = re.compile(r"fictional-tx-[a-z0-9]{1,16}")
ZERO = "0"*64

class LedgerError(ValueError):
    pass

def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def utc(value):
    try:
        parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(timezone.utc).isoformat().replace("+00:00","Z")
    except (AttributeError, ValueError, OverflowError) as exc:
        raise LedgerError("invalid timestamp; timezone required") from exc

def _pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise LedgerError("duplicate JSON key")
        result[k]=v
    return result

def read_json(path, *, max_bytes=MAX_BYTES):
    try:
        with Path(path).open("rb") as f:
            raw=f.read(max_bytes+1)
        if len(raw)>max_bytes:
            raise LedgerError("input file exceeds allowed size")
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, LedgerError): raise
        raise LedgerError("invalid JSON file") from exc

def validate(data):
    if not isinstance(data,dict) or set(data)!={"fictional","transactions"} or data["fictional"] is not True:
        raise LedgerError("only explicitly fictional transaction fixtures accepted")
    txs=data["transactions"]
    if not isinstance(txs,list) or not 1<=len(txs)<=MAX_ROWS:
        raise LedgerError("transactions must contain 1–250 rows")
    result=[]
    seen=set()
    for t in txs:
        if not isinstance(t,dict) or set(t)!={"id","chain","sender","recipient","units","observed_at"}:
            raise LedgerError("invalid transaction fields")
        if not isinstance(t["id"],str) or not TX_ID.fullmatch(t["id"]) or t["id"] in seen:
            raise LedgerError("invalid or duplicate fictional transaction ID")
        if not isinstance(t["chain"],str) or t["chain"] not in CHAINS:
            raise LedgerError("invalid fixture chain")
        for key in ("sender","recipient"):
            if not isinstance(t[key],str) or not WALLET.fullmatch(t[key]):
                raise LedgerError("only fictional wallet identifiers accepted")
        if type(t["units"]) is not int or not 1<=t["units"]<=100000:
            raise LedgerError("units must be positive integer toy units")
        observed=utc(t["observed_at"])
        seen.add(t["id"])
        result.append({**t,"observed_at":observed})
    return sorted(result,key=lambda t:(t["observed_at"],t["id"]))

def event(tx, signal, reviewer_note=None):
    observed=tx["observed_at"]
    level=signal["severity"]
    body={"schema_version":"1","source":"aegis-ledger",
          "observed_at":observed,"event_type":signal["type"],"severity":level,
          "summary":signal["summary"],"evidence_refs":[tx["id"]]}
    if reviewer_note is not None:
        body["summary"]+=f" Analyst disposition: {reviewer_note}"
    return {"event_id":"aegis-"+digest(body)[:32],**body}

def evaluate(data):
    txs=validate(data)
    result=[]
    for t in txs:
        # Toy exercise anomalies only. Not transaction-monitoring heuristics
        # or regulatory thresholds, and not evidence of wrongdoing.
        signals=[]
        if t["sender"]==t["recipient"]:
            signals.append({"type":"fixture.self-transfer","severity":"low",
                            "summary":"Fictional sender and recipient are identical; review data quality."})
        if t["units"]==999:
            signals.append({"type":"fixture.marker-value","severity":"medium",
                            "summary":"Synthetic exercise marker value; ask reviewer to inspect fixture context."})
        if not signals:
            signals.append({"type":"fixture.observed","severity":"info",
                            "summary":"Fictional transaction recorded; no exercise marker."})
        result.extend(event(t,s) for s in signals)
    return {"schema_version":"1","fictional":True,"input_sha256":digest(data),
            "transactions":txs,"events":result,"audit":chain(result)}

def chain(events):
    previous=ZERO
    entries=[]
    for index, e in enumerate(events,1):
        body={"index":index,"previous_sha256":previous,"event":e}
        checksum=digest(body)
        entries.append({**body,"sha256":checksum})
        previous=checksum
    return entries

def verify(entries):
    previous=ZERO
    if not isinstance(entries,list): return False
    for index, e in enumerate(entries,1):
        if not isinstance(e,dict) or set(e)!={"index","previous_sha256","event","sha256"}:
            return False
        if e["index"]!=index or e["previous_sha256"]!=previous:
            return False
        try:
            check=digest({k:e[k] for k in ("index","previous_sha256","event")})
        except (ValueError,TypeError):
            return False
        if check!=e["sha256"]: return False
        previous=e["sha256"]
    return True

def review(report, tx_id, decision, observed_at):
    # Accept only freshly evaluated reports or their previous review extension.
    if not isinstance(report,dict) or report.get("fictional") is not True:
        raise LedgerError("fictional report required")
    txs=validate({"fictional":True,"transactions":report.get("transactions")})
    events=report.get("events")
    audit=report.get("audit")
    if not isinstance(events,list) or not verify(audit) or [x["event"] for x in audit]!=events:
        raise LedgerError("report audit mismatch")
    if decision not in ("context-needed","data-quality-issue","closed-no-finding"):
        raise LedgerError("invalid analyst disposition")
    tx=next((x for x in txs if x["id"]==tx_id),None)
    if tx is None: raise LedgerError("unknown fictional transaction")
    observed=utc(observed_at)
    if observed<tx["observed_at"]:
        raise LedgerError("review predates transaction")
    e=event({**tx,"observed_at":observed},
            {"type":"fixture.review","severity":"info","summary":"Human training disposition recorded."},
            decision)
    if any(x.get("event_id")==e["event_id"] for x in events):
        raise LedgerError("duplicate review")
    return {**report,"events":[*events,e],"audit":chain([*events,e])}
