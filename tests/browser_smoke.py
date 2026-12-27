"""Optional real Chromium QA: python tests/browser_smoke.py.
Requires Playwright+Chromium; writes actual demo captures to docs/.
"""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
with sync_playwright() as p, tempfile.TemporaryDirectory() as td:
    options={"executable_path":os.environ["CHROMIUM"]} if os.environ.get("CHROMIUM") else {}
    browser=p.chromium.launch(**options)
    page=browser.new_page(viewport={"width":1280,"height":1120},accept_downloads=True)
    external=[]; errors=[]
    page.on("request",lambda r: external.append(r.url) if r.url.startswith(("http:","https:")) else None)
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto((ROOT/"web/index.html").as_uri())
    page.wait_for_function("document.querySelector('#txCount').textContent === '4'")
    assert page.locator("#walletCount").inner_text()=="4"
    page.locator("#verify").click()
    page.wait_for_function("document.querySelector('#exportStatus').textContent.includes('4 linked')")
    frames=[]
    def capture(label):
        path=Path(td)/(label+".png")
        page.screenshot(path=str(path),full_page=True)
        frames.append(Image.open(path).convert("RGB").resize((960,840)))
    capture("overview")
    page.select_option("#chain","fixture-beta")
    assert page.locator("#txCount").inner_text()=="1"
    page.get_by_role("button",name="Inspect fictional-tx-c").click()
    assert "Synthetic exercise marker" in page.locator("#detail").inner_text()
    capture("inspect")
    page.select_option("#decision","data-quality-issue")
    page.locator("#reviewBtn").click()
    page.wait_for_function("document.querySelector('#reviewCount').textContent==='1'")
    page.select_option("#cue","reviewed")
    capture("disposition")
    page.locator("#verify").click()
    page.wait_for_function("document.querySelector('#exportStatus').textContent.includes('5 linked')")
    with page.expect_download() as info:
        page.locator("#download").click()
    exported=Path(td)/"exported.json"
    info.value.save_as(exported)
    data=json.loads(exported.read_text())
    assert data["fictional"] and len(data["events"])==5
    assert data["events"][-1]["event_type"]=="fixture.review"
    subprocess.run([sys.executable,"-m","aegisledger","verify",str(exported)],check=True)
    capture("export")
    page.screenshot(path=str(ROOT/"docs/aegisledger-browser.png"),full_page=True)
    frames[0].save(ROOT/"docs/aegisledger-workflow.gif",save_all=True,append_images=frames[1:],duration=[1600,2000,2000,2200],loop=0)
    page.locator("#reset").click()
    page.wait_for_function("document.querySelector('#txCount').textContent==='4' && document.querySelector('#reviewCount').textContent==='0'")
    assert not errors,errors
    assert not external,external
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    browser.close()
print("Chromium smoke PASS: filters, inspect, review, integrity, download, Python verification, reset, mobile width, zero network requests.")
