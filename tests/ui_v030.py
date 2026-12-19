"""Browser review of the simplified thumbnail UI and preserved subtitle flow."""
import os
import sys
import subprocess
import time
import urllib.request
from playwright.sync_api import sync_playwright
from PIL import Image
from tests.test_v025 import SmartTests
from tests.test_visuals import TEMP
from backend.main import get, put

f=SmartTests("test_preview_apply_identical");f.setUp()
p=get(f.pid);p["original_name"]="simplified.mp4";p["settings"]["product"]="Simplified test";put(p)
old=SmartTests("test_preview_apply_identical");old.setUp()
p=get(old.pid);p["original_name"]="legacy.mp4";p["settings"]["product"]="Legacy test";p["settings"]["smart_thumbnail"]={**old.design,"name":"Retro Frame"};put(p)
saved=p["settings"]["smart_thumbnail"]
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],env={**os.environ,"AAS_DATA_DIR":TEMP.name},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("server failed")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        page.set_default_timeout(30000)
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto("http://127.0.0.1:8765"); print("Loaded frontend",flush=True)
        page.locator(".project-item").filter(has_text="Simplified test").click(); print("Selected project",flush=True)
        page.wait_for_function("document.querySelectorAll('.simple-template-image img').length===5",timeout=45000); print("Generated five options",flush=True)
        names=page.locator(".simple-template-card strong").all_text_contents()
        assert names==["Editorial Serif Left","Editorial Serif Center","Bold Impact","Keyword Banner","Social Card"],names
        for text in ["Import reference","Refine subject mask","Visual editor","Legacy cover","Save global template","Generate 4 variations","Render 12 desain gallery"]:
            assert page.get_by_text(text,exact=True).count()==0,text
        page.locator(".simple-template-card").filter(has_text="Keyword Banner").click()
        page.get_by_label("Hook thumbnail",exact=True).fill("Rambut lebih mudah diatur")
        assert not page.get_by_role("button",name="Download Thumbnail",exact=True).is_enabled()
        page.get_by_role("button",name="Perbarui desain",exact=True).click(); print("Modified hook",flush=True)
        page.get_by_role("button",name="Download Thumbnail",exact=True).wait_for()
        page.wait_for_function("!Array.from(document.querySelectorAll('button')).find(b=>b.textContent==='Download Thumbnail').disabled")
        page.locator(".simplified-thumbnail").screenshot(path=os.environ.get("AAS_UI_THUMBNAIL_SCREENSHOT","/tmp/aas-v030-thumb.png"))
        with page.expect_download() as info:
            page.get_by_role("button",name="Download Thumbnail",exact=True).click()
        assert Image.open(info.value.path()).size==(1080,1920)
        assert not get(f.pid)["settings"].get("smart_thumbnail")
        page.get_by_role("button",name="Apply Thumbnail",exact=True).click(); print("Applied",flush=True)
        page.get_by_text("Thumbnail diterapkan ke final render.").wait_for()
        current=get(f.pid)
        assert current["settings"]["smart_thumbnail"]["name"]=="Keyword Banner"
        assert " ".join(l["text"] for l in current["settings"]["smart_thumbnail"]["layers"] if l["kind"]=="text")=="Rambut lebih mudah diatur"
        assert current["approved_revision"]==3
        page.wait_for_function("document.querySelector('video')?.readyState>=1")
        page.evaluate("window.initialVideo=document.querySelector('video');initialVideo.currentTime=1.1")
        page.get_by_role("button",name="Subtitle",exact=True).click(); print("Subtitle tab",flush=True)
        page.locator(".template-card").filter(has_text="Active Word Box").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.get_by_text("Konfigurasi diterapkan. Approval subtitle tetap sama.").wait_for()
        assert page.locator("video").count()==1
        assert page.evaluate("document.querySelector('video')===initialVideo && Math.abs(initialVideo.currentTime-1.1)<.15")
        page.get_by_role("button",name="Cover",exact=True).click()
        assert page.locator(".simple-template-card").count()==5
        page.locator(".project-item").filter(has_text="Legacy test").click()
        page.get_by_text("Desain tersimpan tetap tersedia.",exact=False).wait_for()
        page.wait_for_function("document.querySelectorAll('.simple-template-image img').length===5",timeout=45000); print("Generated five options",flush=True)
        assert get(old.pid)["settings"]["smart_thumbnail"]==saved
        assert page.locator(".simple-template-card strong").all_text_contents()==names
        with page.expect_download() as info:
            page.get_by_role("button",name="Download Thumbnail",exact=True).click()
        assert info.value.suggested_filename=="thumbnail-Retro-Frame.jpg"
        assert not errors,errors
        page.set_viewport_size({"width":480,"height":900})
        page.locator(".simplified-thumbnail").screenshot(path="/tmp/aas-v030-mobile.png")
        browser.close()
        print("PASS: five choices only, automatic frame, hook update, draft download, apply, live subtitle, legacy design compatibility")
except Exception:
    try:
        print("Page errors:",errors,flush=True)
        print("BODY:",page.locator("body").inner_text()[:2500],flush=True)
        page.screenshot(path="/tmp/aas-v030-failure.png")
    except Exception:pass
    raise
finally:
    server.terminate();server.wait(timeout=15)
