"""Real browser Smart Thumbnail smoke test with original data isolated."""
import os,sys,subprocess,time,urllib.request
from playwright.sync_api import sync_playwright
from tests.test_v025 import SmartTests
from tests.test_visuals import TEMP
test=SmartTests("test_preview_apply_identical");test.setUp()
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],env={**os.environ,"AAS_DATA_DIR":TEMP.name},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(100):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("server failed")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/tmp/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto("http://127.0.0.1:8765");page.locator(".project-item").first.click()
        page.get_by_role("button",name="Auto Best Frame").click()
        page.locator(".smart-stage img").wait_for(timeout=60000)
        page.get_by_role("button",name="Generate 4 variations").click()
        page.locator(".smart-frames button").last.wait_for()
        page.wait_for_function("document.querySelectorAll('.smart-frames img').length>=5",timeout=60000)
        page.get_by_label("Hook editable").fill("Download draft 1080p")
        with page.expect_download(timeout=60000) as info:
            page.get_by_role("button",name="Download Thumbnail",exact=True).click()
        item=info.value
        assert item.suggested_filename.endswith(".jpg")
        from PIL import Image
        assert Image.open(item.path()).size==(1080,1920)
        page.get_by_text("File thumbnail siap diunduh").wait_for()
        page.get_by_role("button",name="Apply Thumbnail",exact=True).click()
        page.get_by_text("Thumbnail diterapkan ke final render.").wait_for(timeout=60000)
        page.get_by_role("button",name="Subtitle",exact=True).click()
        page.locator(".template-card").filter(has_text="Bold Impact").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.get_by_text("Konfigurasi diterapkan. Approval subtitle tetap sama.").wait_for(timeout=30000)
        assert page.locator("video").count()==1
        assert not errors,errors
        print("PASS: browser download full resolution JPG from edited draft, apply cover, existing subtitle workflow")
        browser.close()
finally:server.terminate();server.wait(timeout=10)
