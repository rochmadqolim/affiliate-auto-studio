"""Real Chromium test; run with CHROMIUM_BIN and optional playwright installed."""
import os,sys,subprocess,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import CUES,SETTINGS,ff,TEMP
from backend.main import put,folder,now,save_review_files
root=Path(TEMP.name);pid="ui-023";f=folder(pid);f.mkdir()
ff("-f","lavfi","-i","color=c=0x24333b:s=360x640:r=30:d=15","-f","lavfi","-i","sine=frequency=220:duration=15","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
cues=CUES+[{"start":10.2,"end":12.5,"text":"Ini produk sangat praktis","words":[]}]
p={"id":pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":15.0,"cues":cues,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
put(p);save_review_files(p,original=True)
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],env={**os.environ,"AAS_DATA_DIR":str(root)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(75):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("Server failed")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/tmp/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];requests=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.on("request",lambda req:requests.append(req.url))
        page.goto("http://127.0.0.1:8765")
        page.locator(".project-item").first.click()
        page.wait_for_function("document.querySelector('video')?.readyState>=1",timeout=30000)
        page.evaluate("window.initialVideo=document.querySelector('video');initialVideo.currentTime=10.5")
        page.wait_for_function("Math.abs(document.querySelector('video').currentTime-10.5)<.1")
        page.locator(".visual-studio .segmented").get_by_role("button",name="Subtitle",exact=True).click()
        page.locator(".template-card").filter(has_text="Bold Impact").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.get_by_text("Konfigurasi diterapkan. Approval subtitle tetap sama.").wait_for(timeout=30000)
        page.wait_for_function("document.querySelector('.realtime-subtitle canvas')?.getContext('2d').getImageData(0,0,1080,1920).data.some((x,i)=>i%4===3&&x>0)")
        first=page.locator(".realtime-subtitle canvas").evaluate("c=>c.toDataURL()")
        assert page.locator("video").count()==1
        assert page.evaluate("document.querySelector('video')===window.initialVideo")
        assert page.evaluate("Math.abs(initialVideo.currentTime-10.5)<.1 && initialVideo.duration>14")
        page.locator(".template-card").filter(has_text="Split Typography").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.get_by_text("Konfigurasi diterapkan. Approval subtitle tetap sama.").wait_for(timeout=30000)
        page.wait_for_function("(old)=>document.querySelector('.realtime-subtitle canvas')?.toDataURL()!==old",arg=first)
        assert page.evaluate("document.querySelector('video')===window.initialVideo && Math.abs(initialVideo.currentTime-10.5)<.1")
        page.evaluate("initialVideo.currentTime=6")
        page.wait_for_function("!document.querySelector('.realtime-subtitle canvas').getContext('2d').getImageData(0,0,1080,1920).data.some((x,i)=>i%4===3&&x>0)")
        page.evaluate("initialVideo.currentTime=1")
        page.wait_for_function("document.querySelector('.realtime-subtitle canvas').getContext('2d').getImageData(0,0,1080,1920).data.some((x,i)=>i%4===3&&x>0)")
        page.evaluate("initialVideo.play()")
        page.wait_for_function("initialVideo.currentTime>1.2")
        page.locator(".template-card").filter(has_text="Karaoke Highlight").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.get_by_text("Konfigurasi diterapkan. Approval subtitle tetap sama.").wait_for(timeout=30000)
        assert page.evaluate("document.querySelector('video')===initialVideo && !initialVideo.paused && initialVideo.currentTime>=1.2")
        assert not any("/subtitle-preview" in url for url in requests)
        assert not errors,errors
        page.screenshot(path=os.environ.get("AAS_UI_SCREENSHOT","/tmp/aas-v023-ui.png"))
        print("PASS: actual browser playback; same video node and full duration after 3 Apply operations; paused and playing timestamp preserved, seek both directions and blank gap, canvas pixels changed, zero clip requests.")
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
