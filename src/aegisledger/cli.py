"""Generate portable local reports and fictional audit events."""
from __future__ import annotations
import argparse
import html
import json
from pathlib import Path
import sys
from .core import LedgerError, evaluate, read_json, review, verify

def dashboard(report):
    data=json.dumps(report["transactions"],ensure_ascii=True).replace("<","\\u003c").replace(">","\\u003e").replace("&","\\u0026")
    rows="".join("<tr><td>"+html.escape(e["severity"])+"</td><td>"+html.escape(e["evidence_refs"][0])+"</td><td>"+html.escape(e["summary"])+"</td></tr>" for e in report["events"])
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AegisLedger | Fictional review lab</title><style>
body{background:#101a29;color:#e7eff8;font:16px system-ui;margin:1.5rem auto;max-width:1050px;padding:0 1rem}
h1{color:#9fdbed}select{font:inherit;padding:.5rem}svg{width:100%;height:380px;background:#162a42;border-radius:12px}
td,th{padding:.65rem;border-bottom:1px solid #4d6173;text-align:left}table{width:100%}small{color:#a8bcd0}
</style><h1>AegisLedger</h1><p>Fictional transaction review lab — no live networks, real wallets or compliance decisions.</p>
<label for="chain">Filter fixture network</label> <select id="chain"><option value="">All fixture networks</option>
<option>fixture-alpha</option><option>fixture-beta</option><option>fixture-gamma</option></select>
<svg id="graph" viewBox="0 0 900 380" role="img" aria-label="Fictional wallet transaction relationships"></svg>
<p id="legend" aria-live="polite"></p><h2>Review events</h2><table><thead><tr><th>Severity</th><th>Local transaction</th><th>Reason</th></tr></thead><tbody>"""+rows+"""</tbody></table>
<small>Audit hashes are local integrity clues, not immutable blockchain records.</small>
<script>const txs="""+data+""";
const graph=document.getElementById('graph'), filter=document.getElementById('chain');
function draw(){
 const subset=txs.filter(t=>!filter.value||t.chain===filter.value);
 const ids=[...new Set(subset.flatMap(t=>[t.sender,t.recipient]))].sort();
 const nodes=new Map(ids.map((id,i)=>[id,[450+280*Math.cos(2*Math.PI*i/ids.length),190+135*Math.sin(2*Math.PI*i/ids.length)]]));
 graph.replaceChildren();
 const ns='http://www.w3.org/2000/svg';
 function el(tag,atts,text){let x=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(atts))x.setAttribute(k,v);if(text)x.textContent=text;graph.append(x);}
 for(const t of subset){let [x1,y1]=nodes.get(t.sender),[x2,y2]=nodes.get(t.recipient);
 if(t.sender===t.recipient)el('circle',{cx:x1+7,cy:y1-10,r:18,fill:'none',stroke:'#eeaa72','stroke-width':2});
 else el('line',{x1,y1,x2,y2,stroke:'#7bc6dc','stroke-width':2,opacity:.7});
 }
 for(const [id,[x,y]] of nodes){el('circle',{cx:x,cy:y,r:8,fill:'#efd08c'});el('text',{x,y:y+25,fill:'#f0f3f7','text-anchor':'middle','font-size':11},id);}
 document.getElementById('legend').textContent=ids.length+' fictional wallets • '+subset.length+' recorded transactions';
}filter.addEventListener('change',draw);draw();</script></html>"""

def main(argv=None):
    p=argparse.ArgumentParser(description="Offline fictional transaction review")
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("analyze");a.add_argument("fixture");a.add_argument("--html")
    r=sub.add_parser("review");r.add_argument("report");r.add_argument("tx_id")
    r.add_argument("decision",choices=["context-needed","data-quality-issue","closed-no-finding"])
    r.add_argument("--observed",required=True)
    v=sub.add_parser("verify");v.add_argument("report")
    args=p.parse_args(argv)
    try:
        if args.command=="analyze":
            result=evaluate(read_json(args.fixture))
            if args.html:
                Path(args.html).write_text(dashboard(result),encoding="utf-8")
        elif args.command=="review":
            result=review(read_json(args.report,max_bytes=4*1024*1024),args.tx_id,args.decision,args.observed)
        else:
            source=read_json(args.report,max_bytes=4*1024*1024)
            ok=isinstance(source,dict) and verify(source.get("audit"))
            result={"ok":ok}
        print(json.dumps(result,ensure_ascii=True,indent=2))
        return 1 if args.command=="verify" and not result["ok"] else 0
    except (LedgerError,OSError,TypeError,KeyError) as exc:
        print(f"aegisledger: {exc}",file=sys.stderr);return 2
