"""Optional Chromium integration test (pip install playwright; Chromium installed)."""
import os, sys, tempfile, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import CUES,SETTINGS,ff,TEMP
from backend.main import put,folder,now,save_review_files
root=Path(TEMP.name)
pid="ui-visual"
f=folder(pid);f.mkdir()
ff("-f","lavfi","-i","color=c=0x24333b:s=1080x1920:r=30:d=2","-f","lavfi","-i","sine=frequency=220:duration=2","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
p={"id":pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":2.0,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
put(p);save_review_files(p,original=True)
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],env={**os.environ,"AAS_DATA_DIR":str(root)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(60):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("Server startup failed")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto("http://127.0.0.1:8765")
        page.locator(".project-item").first.click()
        page.locator(".visual-studio .segmented").get_by_role("button",name="Subtitle",exact=True).click()
        page.locator(".template-card").filter(has_text="Bold Impact").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.wait_for_function("document.querySelector('.video-frame video[src^=blob]') !== null",timeout=60000)
        first=page.locator(".video-frame video[src^=blob]").get_attribute("src")
        page.get_by_text("Preview visual diterapkan",exact=False).wait_for()
        page.locator(".template-card").filter(has_text="Split Typography").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.wait_for_function("(old)=>{const v=document.querySelector('.video-frame video[src^=blob]'); return v && v.src!==old}",arg=first,timeout=60000)
        page.get_by_role("button",name="Kembali ke video review",exact=False).click()
        assert page.locator(".video-frame video[src^=blob]").count()==0
        assert page.locator(".template-card img").count()==9
        assert page.locator(".template-card img").evaluate_all("imgs=>imgs.every(i=>i.complete&&i.naturalWidth>0)")
        assert not errors,errors
        print("Browser: two Apply operations changed main-player object URL; actual-preview label, review return and 9 gallery images OK.")
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
