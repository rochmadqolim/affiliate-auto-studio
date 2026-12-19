"""Actual Chromium review workflow: preview, choose, change, disable, revision reset."""
import os,sys,subprocess,time,urllib.request,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_v033 import CUES,CONFIG
from tests.test_visuals import ff,TEMP
from backend.main import put,folder,now,save_review_files,get
root=Path(TEMP.name);pid="ui-hook-033";f=folder(pid);f.mkdir()
ff("-f","lavfi","-i","color=c=0x31475a:s=360x640:r=30:d=6","-f","lavfi","-i","sine=frequency=220:duration=6",
   "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
put({"id":pid,"created_at":now(),"settings":CONFIG,"original_name":"prepared.mp4","original_file":"original.mp4",
     "status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":6.0,
     "cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
save_review_files(get(pid),original=True)
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],
    env={**os.environ,"AAS_DATA_DIR":str(root)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(75):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("Server failed")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process","--use-gl=angle","--use-angle=swiftshader","--disable-gpu"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto("http://127.0.0.1:8765")
        page.locator(".project-item").first.click()
        panel=page.locator(".opening-hook")
        panel.wait_for()
        page.wait_for_function("document.querySelector('video')?.readyState>=1")
        page.evaluate("window.originalVideo=document.querySelector('video')")
        assert panel.get_by_text("Tanpa opening hook",exact=True).is_visible()
        assert panel.get_by_text("Ternyata parfum ini tahan lama!",exact=True).is_visible()
        panel.get_by_role("button",name="Preview rekomendasi").click()
        page.wait_for_function("!originalVideo.paused && originalVideo.currentTime>=2.1 && originalVideo.currentTime<3.6")
        page.wait_for_function("originalVideo.paused && originalVideo.currentTime>=3.55 && originalVideo.currentTime<3.85",timeout=6000)
        assert page.evaluate("document.querySelector('video')===originalVideo && originalVideo.duration>=6")
        assert page.locator("video").count()==1
        panel.get_by_role("button",name="Gunakan hook").click()
        panel.get_by_text("Hook terpilih · Cold Copy",exact=True).wait_for()
        assert get(pid)["approved_revision"]==3
        assert get(pid)["opening_hook_choice"]["cue_index"]==1
        assert page.get_by_role("button",name="Tandai cue 2 sebagai hook").get_attribute("aria-pressed")=="true"
        panel.screenshot(path=os.environ.get("AAS_UI_HOOK_SCREENSHOT","/tmp/aas-v033-selected.png"))
        page.get_by_role("button",name="Tandai cue 1 sebagai hook").click()
        panel.get_by_text("Hook terpilih · Sudah di awal, tanpa duplikasi",exact=True).wait_for()
        assert panel.get_by_text("Durasi tetap",exact=True).is_visible()
        panel.get_by_role("button",name="Nonaktifkan").click()
        panel.get_by_text("Tanpa opening hook",exact=True).wait_for()
        panel.get_by_role("button",name="Gunakan hook").click()
        panel.get_by_text("Hook terpilih · Cold Copy",exact=True).wait_for()
        page.get_by_role("textbox",name="Text cue 2").fill("Ternyata hasilnya bagus dan praktis!")
        assert panel.get_by_role("button",name="Nonaktifkan").is_disabled()
        assert page.get_by_role("button",name="Tandai cue 1 sebagai hook").is_disabled()
        page.get_by_role("button",name="Simpan subtitle").click()
        panel.get_by_text("Tanpa opening hook",exact=True).wait_for()
        assert get(pid)["approved_revision"] is None
        assert page.get_by_role("button",name="Render final").is_disabled()
        page.set_viewport_size({"width":480,"height":900})
        panel.screenshot(path="/tmp/aas-v033-mobile.png")
        assert not errors,errors
        print("PASS: recommendation preview in existing video (auto pause); choose, change to opening cue, disable, dirty guard, subtitle revision reset, approval guard; responsive UI")
        browser.close()
finally:
    server.terminate();server.wait(timeout=15)
