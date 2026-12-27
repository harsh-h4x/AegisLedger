"""Allowlisted recent Bitcoin block headers and aggregate provider statistics."""
from __future__ import annotations
from datetime import datetime, timezone
import json
import re
from statistics import median
import threading
import time
from urllib.error import URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

ENDPOINTS = {"bitcoin": "https://blockstream.info/api/blocks",
             "testnet4": "https://blockstream.info/testnet4/api/blocks"}
HASH = re.compile(r"[0-9a-f]{64}")
MAX_RESPONSE = 65536
CACHE_SECONDS = 60

class NetworkError(ValueError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")

def fetch_blocks(network):
    if network not in ENDPOINTS:
        raise NetworkError("unknown network")
    req = Request(ENDPOINTS[network], headers={"Accept":"application/json",
                                             "User-Agent":"AegisLedger/0.2"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=6) as r:
            if r.status != 200:
                raise NetworkError("provider response unavailable")
            body=r.read(MAX_RESPONSE+1)
        if len(body)>MAX_RESPONSE:
            raise NetworkError("provider response exceeds size limit")
        value=json.loads(body)
    except (URLError, OSError, ValueError, TimeoutError) as exc:
        raise NetworkError("could not validate provider response") from exc
    return parse_blocks(value)

def parse_blocks(value):
    """Copy only header identity/height/time and non-address aggregate fields."""
    if not isinstance(value,list) or not 1 <= len(value) <= 10:
        raise NetworkError("invalid provider block sample")
    rows=[]
    for row in value:
        if not isinstance(row,dict):
            raise NetworkError("invalid block record")
        block={}
        for k in ("id","previousblockhash"):
            v=row.get(k)
            if not isinstance(v,str) or not HASH.fullmatch(v):
                raise NetworkError("invalid header identifier")
            block[k]=v
        for k, limit in (("height",10**10),("timestamp",4102444800),
                         ("tx_count",10**7),("size",10000000),("weight",40000000)):
            v=row.get(k)
            if type(v) is not int or not 0 <= v <= limit:
                raise NetworkError("invalid block aggregate")
            block[k]=v
        rows.append(block)
    return rows

def aggregate_metrics(rows):
    """Explain a bounded sample; block header times are not actual arrival times."""
    count=len(rows)
    linked=all(a["height"]==b["height"]+1 and a["previousblockhash"]==b["id"]
               for a,b in zip(rows,rows[1:]))
    gaps=[a["timestamp"]-b["timestamp"] for a,b in zip(rows,rows[1:])] if linked else []
    return {"sample_count":count,"sample_total_transactions":sum(r["tx_count"] for r in rows),
            "sample_total_bytes":sum(r["size"] for r in rows),
            "mean_block_size_bytes":sum(r["size"] for r in rows)//count if count else None,
            "header_links_consistent":linked if count else None,
            "adjacent_gap_count":len(gaps),
            "median_header_gap_seconds":median(gaps) if gaps else None,
            "min_header_gap_seconds":min(gaps) if gaps else None,
            "max_header_gap_seconds":max(gaps) if gaps else None,
            "negative_header_gap_count":sum(g<0 for g in gaps) if gaps else None}

class SnapshotService:
    """One on-demand provider request per network per minute; no background collection."""
    def __init__(self, fetch=fetch_blocks, clock=time.monotonic):
        self.fetch=fetch
        self.clock=clock
        self._cache={}
        self._lock=threading.Lock()
    def get(self,network):
        if network not in ENDPOINTS:
            raise NetworkError("unknown network")
        with self._lock:
            now=self.clock()
            cached=self._cache.get(network)
            if cached and now-cached[0]<CACHE_SECONDS:
                return {**cached[1],"cached":True}
            observed=timestamp()
            try:
                rows=parse_blocks(self.fetch(network))
                snap={"schema_version":"1","network":network,"source":ENDPOINTS[network],
                      "observed_at":observed,"provider_status":"available",
                      "tip_height":rows[0]["height"],**aggregate_metrics(rows),
                      "blocks":rows,"qualification":"Provider snapshot only; no consensus, finality or network-wide availability proof."}
            except (NetworkError,OSError,TimeoutError):
                snap={"schema_version":"1","network":network,"source":ENDPOINTS[network],
                      "observed_at":observed,"provider_status":"unavailable",
                      "sample_count":0,"blocks":[],
                      "qualification":"Provider unavailable or invalid response; no synthetic fallback presented as live."}
            self._cache[network]=(now,snap)
            return {**snap,"cached":False}
