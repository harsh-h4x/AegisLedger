"""Loopback-only web service. No arbitrary upstream URLs or address lookup."""
from __future__ import annotations
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit
from .case_store import CaseStore
from .core import LedgerError
from .network import SnapshotService, NetworkError, ENDPOINTS

MAX_BODY=32768

def make_server(store, service, port=8086):
    class Handler(BaseHTTPRequestHandler):
        server_version="AegisLedger"
        def log_message(self,*args):
            pass
        def send(self,code,value,mime="application/json"):
            raw=json.dumps(value,ensure_ascii=True).encode("ascii") if mime=="application/json" else value.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(raw)
        def valid_host(self):
            p=self.server.server_port
            return self.headers.get("Host") in (f"127.0.0.1:{p}",f"localhost:{p}")
        def route(self):
            if not self.valid_host() or self.headers.get("Origin") not in (None,f"http://127.0.0.1:{self.server.server_port}",f"http://localhost:{self.server.server_port}"):
                return None
            return urlsplit(self.path)
        def do_GET(self):
            route=self.route()
            if not route:
                return self.send(403,{"error":"local requests only"})
            if route.query:
                return self.send(400,{"error":"query parameters not accepted"})
            path=route.path
            try:
                if path=="/":
                    return self.send(200,files("aegisledger").joinpath("service.html").read_text(encoding="utf-8"),"text/html; charset=utf-8")
                if path=="/api/v1/health":
                    return self.send(200,{"schema_version":"1","status":"ok","scope":"local API"})
                if path=="/api/v1/cases":
                    return self.send(200,{"cases":store.list()})
                if path.startswith("/api/v1/cases/") and len(path.split("/"))==5:
                    return self.send(200,store.get(path.rsplit("/",1)[1]))
                if path.startswith("/api/v1/network/") and len(path.split("/"))==5:
                    network=path.rsplit("/",1)[1]
                    if network not in ENDPOINTS:
                        return self.send(404,{"error":"unknown network"})
                    snap=service.get(network)
                    return self.send(200 if snap["provider_status"]=="available" else 503,snap)
            except KeyError:
                return self.send(404,{"error":"case not found"})
            except (ValueError,OSError,sqlite3.Error):
                return self.send(500,{"error":"local store unavailable"})
            self.send(404,{"error":"not found"})
        def do_POST(self):
            route=self.route()
            if not route:
                return self.send(403,{"error":"local requests only"})
            if route.query or self.headers.get_content_type()!="application/json":
                return self.send(415,{"error":"JSON request required"})
            try:
                count=int(self.headers.get("Content-Length",""))
                if not 1<=count<=MAX_BODY:
                    raise ValueError
                value=json.loads(self.rfile.read(count))
            except (ValueError,UnicodeError):
                return self.send(400,{"error":"invalid or excessive JSON body"})
            try:
                if route.path=="/api/v1/cases":
                    return self.send(201,store.create(value))
                parts=route.path.split("/")
                if len(parts)==6 and parts[:4]==["","api","v1","cases"] and parts[5]=="reviews":
                    if not isinstance(value,dict) or set(value)!={"decision"}:
                        raise LedgerError("exact decision field required")
                    return self.send(201,store.review(parts[4],value["decision"]))
            except KeyError:
                return self.send(404,{"error":"case not found"})
            except (LedgerError, TypeError,ValueError):
                return self.send(400,{"error":"invalid redacted observation or review"})
            except sqlite3.Error:
                return self.send(500,{"error":"local store unavailable"})
            self.send(404,{"error":"not found"})
    srv=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    return srv

def main(argv=None):
    parser=argparse.ArgumentParser(description="Run AegisLedger localhost-only API")
    parser.add_argument("--db",default="aegisledger.sqlite")
    parser.add_argument("--port",type=int,default=8086)
    args=parser.parse_args(argv)
    store=CaseStore(Path(args.db))
    server=make_server(store,SnapshotService(),args.port)
    print(f"AegisLedger: http://127.0.0.1:{server.server_port}",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
