"""Exercise a real local browser against the versioned server, no external provider calls."""
from pathlib import Path
import json
import tempfile
import threading
import os
from PIL import Image
from playwright.sync_api import sync_playwright
from aegisledger.case_store import CaseStore
from aegisledger.network import SnapshotService
from aegisledger.server import make_server

ROOT=Path(__file__).resolve().parents[1]
def fake_provider(network):
    return [{"id":"a"*64,"previousblockhash":"b"*64,"height":101,"timestamp":1700000000,"tx_count":3,"size":600,"weight":2400}]
with tempfile.TemporaryDirectory() as td:
    db=Path(td)/"service.sqlite"
    srv=make_server(CaseStore(db),SnapshotService(fake_provider),0)
    thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            options={"executable_path":os.environ["CHROMIUM"]} if os.environ.get("CHROMIUM") else {}
            browser=p.chromium.launch(**options)
            page=browser.new_page(viewport={"width":1250,"height":1150},accept_downloads=True)
            errors=[]; requests=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:requests.append(r.url))
            base=f"http://127.0.0.1:{srv.server_port}"
            page.goto(base)
            frames=[]
            def capture(label):
                tmp=Path(td)/(label+".png")
                page.screenshot(path=str(tmp),full_page=True)
                image=Image.open(tmp).convert("RGB")
                image.thumbnail((1000,1200))
                frames.append(image)
            capture("start")
            page.locator("#intake button").click()
            page.wait_for_function("document.querySelector('#intakeStatus').textContent.includes('Case stored')")
            page.wait_for_function("document.querySelector('#caseDetail').textContent.includes('audit consistent: true')")
            capture("intake")
            page.select_option("#decision","data-quality-issue")
            page.locator("#review").click()
            page.wait_for_function("document.querySelector('#caseStatus').textContent.includes('Review saved')")
            page.wait_for_function("document.querySelector('#caseDetail').textContent.includes('2 events')")
            capture("review")
            with page.expect_download() as info: page.locator("#export").click()
            out=Path(td)/"download.json";info.value.save_as(out)
            v=json.loads(out.read_text());assert len(v["audit"])==2 and v["audit_consistent"]
            assert CaseStore(db).get(v["case_id"])["state"]=="reviewed"
            page.screenshot(path=str(ROOT/"docs/aegisledger-backend.png"),full_page=True)
            capture("export")
            canvas=(max(x.width for x in frames),max(x.height for x in frames))
            aligned=[]
            for f in frames:
                img=Image.new("RGB",canvas,"#0d1727");img.paste(f,(0,0));aligned.append(img)
            aligned[0].save(ROOT/"docs/aegisledger-backend.gif",save_all=True,append_images=aligned[1:],duration=1600,loop=0)
            # Test mocked provider separately, after capturing local-only case flow.
            page.locator("#fetch").click()
            page.wait_for_function("document.querySelector('#netResult').textContent.includes('Tip 101')")
            assert page.locator("#blocks").get_by_role("row").count()==1
            page.set_viewport_size({"width":390,"height":844})
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
            assert not errors, errors
            assert all(u.startswith(base) for u in requests), requests
            browser.close()
    finally:
        srv.shutdown();srv.server_close();thread.join(2)
print("Backend Chromium flow passed: case create, review, export, persistence, mocked provider, mobile and local-only browser requests.")
