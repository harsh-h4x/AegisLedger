"""PostgreSQL adapter with token authentication and defense-in-depth tenant isolation."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import re
from uuid import uuid4

from .case_store import ID, DECISIONS, observation, case_cue, case_event
from .core import LedgerError, chain, digest, verify
from .network import timestamp

TOKEN=re.compile(r"[A-Za-z0-9_-]{43}")

@dataclass(frozen=True)
class Principal:
    principal_id: str
    tenant_id: str
    role: str

class AuthError(PermissionError):
    pass

def token_digest(token):
    if not isinstance(token,str) or not TOKEN.fullmatch(token):
        raise AuthError("invalid credential")
    return sha256(token.encode("ascii")).hexdigest()

def ensure_review_authority(principal):
    if principal.role!="reviewer":
        raise AuthError("reviewer role required")

class HostedStore:
    def __init__(self,dsn):
        self.dsn=dsn
    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row
        connection=psycopg.connect(self.dsn,connect_timeout=5,row_factory=dict_row)
        try:
            row=connection.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone()
            if not row or row["rolsuper"] or row["rolbypassrls"]:
                raise RuntimeError("restricted PostgreSQL runtime role required")
            owner=connection.execute("SELECT pg_get_userbyid(relowner) = current_user AS owns FROM pg_class WHERE oid='aegis_cases'::regclass").fetchone()
            if not owner or owner["owns"]:
                raise RuntimeError("runtime role must not own the case table")
            return connection
        except Exception:
            connection.close()
            raise
    def authenticate(self,token):
        checksum=token_digest(token)
        with self._connect() as db:
            row=db.execute("SELECT principal_id,tenant_id,role FROM aegis_principals WHERE token_sha256=%s AND active",(checksum,)).fetchone()
        if not row:
            raise AuthError("invalid credential")
        return Principal(str(row["principal_id"]),str(row["tenant_id"]),row["role"])
    def _scope(self,db,principal):
        db.execute("SELECT set_config('aegis.tenant_id', %s, true)",(principal.tenant_id,))
    def _decode(self,row):
        if row is None:raise KeyError("case not found")
        rec,events,audit=row["observation"],row["events"],row["audit"]
        valid=verify(audit) and [x["event"] for x in audit]==events and bool(events) and events[0]["summary"].endswith(digest(rec))
        return {"schema_version":"1","case_id":row["case_id"],"observation":rec,"cue":case_cue(rec),
                "events":events,"audit":audit,"audit_consistent":valid,
                "state":"reviewed" if any(e["event_type"]=="case.review" for e in events) else "unreviewed"}
    def list(self,principal):
        with self._connect() as db:
            self._scope(db,principal)
            rows=db.execute("SELECT case_id,observation,events,audit FROM aegis_cases WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 100",(principal.tenant_id,)).fetchall()
            return [self._decode(x) for x in rows]
    def get(self,principal,case_id):
        if not isinstance(case_id,str) or not ID.fullmatch(case_id):raise KeyError("case not found")
        with self._connect() as db:
            self._scope(db,principal)
            return self._decode(db.execute("SELECT case_id,observation,events,audit FROM aegis_cases WHERE tenant_id=%s AND case_id=%s",(principal.tenant_id,case_id)).fetchone())
    def create(self,principal,value):
        ensure_review_authority(principal)
        from psycopg.types.json import Jsonb
        rec=observation(value)
        if datetime.fromisoformat(rec["observed_at"].replace("Z","+00:00")) > datetime.fromisoformat(timestamp().replace("Z","+00:00")):
            raise LedgerError("observation is in the future")
        case_id="case-"+uuid4().hex
        cue=case_cue(rec)
        events=[case_event(case_id,"case.observation","low" if cue["delta"] else "info",cue["explanation"]+" Observation digest: "+digest(rec),rec["observed_at"])]
        with self._connect() as db:
            self._scope(db,principal)
            db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(principal.tenant_id,))
            if db.execute("SELECT count(*) AS n FROM aegis_cases WHERE tenant_id=%s",(principal.tenant_id,)).fetchone()["n"]>=1000:
                raise LedgerError("tenant case limit reached")
            db.execute("INSERT INTO aegis_cases(case_id,tenant_id,observation,events,audit) VALUES(%s,%s,%s,%s,%s)",(case_id,principal.tenant_id,Jsonb(rec),Jsonb(events),Jsonb(chain(events))))
        return self.get(principal,case_id)
    def review(self,principal,case_id,decision):
        ensure_review_authority(principal)
        from psycopg.types.json import Jsonb
        if decision not in DECISIONS:
            raise LedgerError("invalid disposition")
        if not isinstance(case_id,str) or not ID.fullmatch(case_id):raise KeyError("case not found")
        with self._connect() as db:
            self._scope(db,principal)
            current=self._decode(db.execute("SELECT case_id,observation,events,audit FROM aegis_cases WHERE tenant_id=%s AND case_id=%s FOR UPDATE",(principal.tenant_id,case_id)).fetchone())
            if not current["audit_consistent"] or len(current["events"])>=51:
                raise LedgerError("audit mismatch or review limit reached")
            # Reviewer identity is a random principal UUID, not a name/email.
            new=case_event(case_id,"case.review","info","Human training disposition: "+decision+"; principal "+principal.principal_id,timestamp())
            if any(e["event_id"]==new["event_id"] for e in current["events"]):
                raise LedgerError("duplicate review within same second")
            events=[*current["events"],new]
            db.execute("UPDATE aegis_cases SET events=%s,audit=%s WHERE tenant_id=%s AND case_id=%s",(Jsonb(events),Jsonb(chain(events)),principal.tenant_id,case_id))
        return self.get(principal,case_id)
