"""Optional hosted service; every case endpoint requires an individual principal."""
from __future__ import annotations

from importlib.resources import files
import json
import os
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
from .core import LedgerError
from .hosted_store import AuthError, HostedStore, ensure_review_authority
from .network import SnapshotService, ENDPOINTS
from .hosted_network import get_snapshot, get_history

MAX_BODY=32768

def create_app(store=None, snapshots=None):
    api=FastAPI(title="AegisLedger",version="0.3.0",docs_url=None,redoc_url=None,openapi_url=None)
    snapshot=snapshots or SnapshotService()
    def db():
        if store is not None:return store
        dsn=os.environ.get("AEGIS_DATABASE_URL")
        if not dsn:raise HTTPException(503,"hosted storage not configured")
        return HostedStore(dsn)
    def principal(request):
        auth=request.headers.get("authorization","")
        if not auth.startswith("Bearer "): raise HTTPException(401,"individual credential required")
        try:return db().authenticate(auth[7:])
        except AuthError:raise HTTPException(401,"invalid credential")
        except Exception:raise HTTPException(503,"hosted storage unavailable")
    async def body(request):
        if request.headers.get("content-type","").split(";")[0]!="application/json":
            raise HTTPException(415,"JSON required")
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>MAX_BODY:raise HTTPException(413,"request exceeds limit")
        try:return json.loads(raw)
        except (ValueError,UnicodeError):raise HTTPException(400,"invalid JSON")
    @api.middleware("http")
    async def headers(request,call_next):
        # No cookies, credential-bearing URLs, CORS or cross-origin auth.
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"
        return response
    @api.get("/")
    def page():return HTMLResponse(files("aegisledger").joinpath("hosted.html").read_text(encoding="utf-8"))
    @api.get("/api/v1/health")
    def health():return {"status":"ok","scope":"HTTP liveness; not database or chain validation"}
    @api.get("/api/v1/session")
    def session(request:Request):
        p=principal(request)
        return {"principal_id":p.principal_id,"tenant_id":p.tenant_id,"role":p.role}
    def invoke(fn):
        try:return fn()
        except AuthError:raise HTTPException(403,"reviewer role required")
        except KeyError:raise HTTPException(404,"case not found")
        except (LedgerError,TypeError):raise HTTPException(400,"invalid observation or disposition")
        except Exception:raise HTTPException(503,"hosted storage unavailable")
    @api.get("/api/v1/network/{network}")
    def network(network:str,request:Request):
        principal(request)
        if network not in ENDPOINTS:raise HTTPException(404,"unknown network")
        result=invoke(lambda:get_snapshot(db(),snapshot,network))
        return JSONResponse(result,status_code=200 if result["provider_status"]=="available" else 503)
    @api.get("/api/v1/network/{network}/history")
    def history(network:str,request:Request):
        principal(request)
        if network not in ENDPOINTS:raise HTTPException(404,"unknown network")
        return invoke(lambda:get_history(db(),network))
    @api.get("/api/v1/cases")
    def list_cases(request:Request):
        p=principal(request);return {"cases":invoke(lambda:db().list(p))}
    @api.get("/api/v1/cases/{case_id}")
    def get_case(case_id:str,request:Request):
        p=principal(request);return invoke(lambda:db().get(p,case_id))
    @api.post("/api/v1/cases",status_code=201)
    async def create_case(request:Request):
        p=principal(request);invoke(lambda:ensure_review_authority(p))
        value=await body(request);return invoke(lambda:db().create(p,value))
    @api.post("/api/v1/cases/{case_id}/reviews",status_code=201)
    async def review(case_id:str,request:Request):
        p=principal(request);invoke(lambda:ensure_review_authority(p))
        value=await body(request)
        if not isinstance(value,dict) or set(value)!={"decision"}:raise HTTPException(400,"decision required")
        return invoke(lambda:db().review(p,case_id,value["decision"]))
    return api
