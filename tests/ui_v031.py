"""v0.3.1 three-template UI, real Chromium video playback/seek and overlay test."""
import os,sys,subprocess,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import CUES,SETTINGS,ff,TEMP
from backend.main import put,folder,now,save_review_files,get
from engine.visual_templates import PRESETS
root=Path(TEMP.name);pid="ui-031";f=folder(pid);f.mkdir()
ff("-f","lavfi","-i","color=c=0x24333b:s=360x640:r=30:d=15","-f","lavfi","-i","sine=frequency=220:duration=15","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
cues=CUES+[{"start":10.2,"end":12.5,"text":"Ini produk sangat praktis","words":[]}]
legacy=next(t for t in PRESETS["subtitle"] if t["id"]=="split-typography")["config"]
p={"id":pid,"created_at":now(),"settings":{**SETTINGS,"subtitle_visual":legacy},"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":15.0,"cues":cues,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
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
        assert page.locator(".simple-subtitle-grid .template-card strong").all_text_contents()==["Karaoke Highlight","Active Word Box","Solid Banner"]
        assert not page.get_by_role("button",name="Apply Template",exact=True).is_enabled()
        assert get(pid)["settings"]["subtitle_visual"]==legacy
        for text in ("Save as Template","Duplicate","Set as Default","Reset (legacy)","Customize layout & styling","Word highlight","Short phrase"):
            assert page.get_by_text(text,exact=True).count()==0,text
        page.locator(".simple-subtitle-grid").screenshot(path="/tmp/aas031-subtitle-cards.png")
        page.locator(".template-card").filter(has_text="Active Word Box").click()
        page.get_by_role("button",name="Apply Template",exact=True).click()
        page.get_by_text("Konfigurasi diterapkan. Approval subtitle tetap sama.").wait_for(timeout=30000)
        page.wait_for_function("document.querySelector('.realtime-subtitle canvas')?.getContext('2d').getImageData(0,0,1080,1920).data.some((x,i)=>i%4===3&&x>0)")
        first=page.locator(".realtime-subtitle canvas").evaluate("c=>c.toDataURL()")
        assert page.locator("video").count()==1
        assert page.evaluate("document.querySelector('video')===window.initialVideo")
        assert page.evaluate("Math.abs(initialVideo.currentTime-10.5)<.1 && initialVideo.duration>14")
        page.locator(".template-card").filter(has_text="Solid Banner").click()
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
        page.locator(".simple-subtitle").screenshot(path=os.environ.get("AAS_UI_SCREENSHOT","/tmp/aas-v031-subtitle.png"))
        page.set_viewport_size({"width":480,"height":900})
        page.locator(".simple-subtitle").screenshot(path="/tmp/aas-v031-mobile.png")
        assert get(pid)["approved_revision"]==3
        assert get(pid)["settings"]["subtitle_visual"]==next(t for t in PRESETS["subtitle"] if t["id"]=="karaoke-highlight")["config"]
        print("PASS: actual browser playback; same video node and full duration after 3 Apply operations; paused and playing timestamp preserved, seek both directions and blank gap, canvas pixels changed, zero clip requests.")
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
