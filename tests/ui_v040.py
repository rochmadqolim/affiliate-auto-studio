"""Browser acceptance for v0.4.0. Requires Playwright + Chromium.
Run from installation root: python -m tests.ui_v040
"""
import os,sys,subprocess,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import ff,TEMP,CUES,SETTINGS
from backend.main import put,folder,now,save_review_files,get

pid="ui-040"
f=folder(pid);f.mkdir()
ff("-f","lavfi","-i","color=c=0x607b8b:s=360x640:r=30:d=6","-f","lavfi","-i","sine=frequency=220:duration=6",
   "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
cues=[*CUES]
put({"id":pid,"created_at":now(),"settings":{**SETTINGS,"product":"Shampoo Daily","framework":"AIDA","warm_grade":False,"color_treatment":"natural","cut_mode":"natural"},
     "original_name":"prepared.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved",
     "error":None,"progress":100,"duration":6.0,"cues":cues,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
save_review_files(get(pid),original=True)
# Include a long transcript to exercise the independent review scroll.
p=get(pid);p["cues"]=[{"start":i*.2,"end":i*.2+.18,"text":"Testing subtitle "+str(i)} for i in range(27)];put(p)
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],
    env={**os.environ,"AAS_DATA_DIR":str(TEMP.name)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(75):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("Server failed")
    with sync_playwright() as pw:
        executable=os.environ.get("CHROMIUM_BIN")
        if not executable and Path("/usr/bin/chromium").is_file():executable="/usr/bin/chromium"
        browser=pw.chromium.launch(**({"executable_path":executable} if executable else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1366,"height":768})
        errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto("http://127.0.0.1:8765")
        page.get_by_role("button",name="Shampoo Daily · AIDA").click()
        tabs=page.locator(".workspace-tabs")
        for size in [(1366,768),(1920,1080)]:
            page.set_viewport_size({"width":size[0],"height":size[1]})
            assert page.evaluate("document.documentElement.scrollHeight<=innerHeight+1")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            assert page.evaluate("document.querySelector('.workspace-footer').getBoundingClientRect().bottom<=innerHeight")
            pane=page.locator(".workspace-pane:visible")
            assert pane.evaluate("e=>e.scrollHeight>e.clientHeight")
            pane.evaluate("e=>e.scrollTop=100")
            assert page.evaluate("window.scrollY===0")
        page.wait_for_function("document.querySelector('video')?.readyState>=1")
        page.evaluate("window.originalVideo=document.querySelector('video');originalVideo.currentTime=1")
        page.wait_for_function("Math.abs(originalVideo.currentTime-1)<.1")
        page.get_by_label("Text cue 1",exact=True).fill("Draft retained")
        tabs.get_by_role("button",name="Editing",exact=True).click()
        tabs.get_by_role("button",name="Review",exact=True).click()
        assert page.get_by_label("Text cue 1",exact=True).input_value()=="Draft retained"
        assert page.evaluate("document.querySelector('video')===originalVideo && Math.abs(originalVideo.currentTime-1)<.1")
        assert page.get_by_role("button",name="Render final",exact=True).is_disabled()
        page.get_by_label("Text cue 1",exact=True).fill("Testing subtitle 0")
        page.get_by_role("button",name="Simpan subtitle",exact=True).click()
        page.get_by_text("Subtitle tersimpan.",exact=True).wait_for()
        page.get_by_role("button",name="Approve",exact=True).click()
        page.get_by_text("Subtitle disetujui.",exact=True).wait_for()
        tabs.get_by_role("button",name="Editing",exact=True).click()
        page.get_by_role("button",name="Dynamic Motion aktif · warna hidup").click()
        page.get_by_role("button",name="Apply Profile").click()
        page.get_by_text("Editing profile diterapkan. Cut dan approval subtitle tidak berubah.",exact=True).wait_for()
        assert get(pid)["settings"]["cut_mode"]=="natural"
        assert get(pid)["settings"]["style"]=="Dynamic UGC"
        assert get(pid)["approved_revision"]==get(pid)["revision"]
        tabs.get_by_role("button",name="Design",exact=True).click()
        page.locator(".simple-template-card img").first.wait_for(timeout=120000)
        page.locator(".simple-template-card").filter(has=page.locator("img")).first.click()
        page.locator(".canvas-cover").wait_for()
        assert page.locator("video").count()==1
        assert page.evaluate("document.querySelector('video')===originalVideo")
        page.get_by_role("button",name="Video preview",exact=True).click()
        assert page.evaluate("document.querySelector('video')===originalVideo && Math.abs(originalVideo.currentTime-1)<.1")
        tabs.get_by_role("button",name="Exports",exact=True).click()
        page.get_by_text("Belum ada output",exact=True).wait_for()
        page.get_by_role("button",name="Collapse sidebar").click()
        assert page.locator(".app").evaluate("e=>e.classList.contains('sidebar-collapsed')")
        page.get_by_role("button",name="Expand sidebar").click()
        assert not errors,errors
        print("PASS: fixed viewport 1366×768 and 1920×1080, independent scroll, retained draft/player, render profile, cover canvas, exports, sidebar")
        browser.close()
finally:
    server.terminate();server.wait(timeout=15)
