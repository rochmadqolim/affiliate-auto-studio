"""Browser regression for pre-processing-only Smart Auto Cut settings."""
import os,sys,subprocess,time,urllib.request,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import CUES,SETTINGS,ff,TEMP
from backend.main import put,folder,now,save_review_files
root=Path(TEMP.name)
pid="ui-smart-cut-032";f=folder(pid);f.mkdir()
ff("-f","lavfi","-i","color=c=0x24333b:s=180x320:r=30:d=4","-f","lavfi","-i","sine=frequency=220:duration=4",
   "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
p={"id":pid,"created_at":now(),"settings":{**SETTINGS,"cut_mode":"natural"},"original_name":"prepared.mp4",
   "original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":4.0,
   "cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
put(p);save_review_files(p,original=True)
(f/"cut_map.json").write_text(json.dumps({"mode":"natural","outcome":"applied","original_duration":6,"prepared_duration":4,"removed_seconds":2,"cut_count":1}))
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
        # App starts with New Project or an existing project when available.
        if page.locator(".smart-cut-setup").count()==0:page.get_by_role("button",name="Project baru",exact=True).click()
        assert page.locator('input[name=cut-mode]').count()==3
        assert page.locator('input[value=natural]').is_checked()
        assert page.get_by_text("Remove silence",exact=True).count()==0
        page.get_by_role("button",name="Pengaturan lanjutan").click()
        assert page.get_by_text("Silence threshold",exact=False).count()==0
        assert page.get_by_text("Minimum silence",exact=False).count()==0
        page.get_by_role("button",name="Pengaturan lanjutan").click()
        page.locator('input[value=dynamic]').check()
        page.locator(".smart-cut-setup").screenshot(path="/tmp/aas-v032-setup.png")
        # Observe actual multipart serialized before initial processing.
        page.locator('input[type=file]').first.set_input_files(str(f/"prepared.mp4"))
        page.get_by_placeholder("Contoh: Parfum daily wear").fill("Parfum")
        page.get_by_placeholder("Contoh: Aroma mudah hilang setelah beraktivitas.").fill("Aroma cepat hilang")
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/projects")) as posted:
            page.get_by_role("button",name="Mulai processing").click()
        resp=posted.value
        assert resp.status==201,resp.text()
        assert resp.json()["settings"]["cut_mode"]=="dynamic"
        assert resp.json()["settings"]["remove_silence"] is True
        page.get_by_text("Video preview",exact=True).wait_for(timeout=30000)
        assert page.locator(".smart-cut-setup").count()==0
        # Existing project: summary visible and cut configuration unavailable.
        page.locator(".project-item").filter(has_text="Parfum").last.click()
        # Select fixture directly by matching project name if product matches.
        if page.get_by_text("Smart Auto Cut · Natural",exact=True).count()==0:
            for item in page.locator(".project-item").all():
                item.click()
                if page.get_by_text("Smart Auto Cut · Natural",exact=True).count():break
        page.get_by_text("Smart Auto Cut · Natural",exact=True).wait_for()
        assert page.get_by_text("1 jeda dipadatkan · hemat 2.0 detik",exact=True).count()==1
        assert page.locator('input[name=cut-mode]').count()==0
        page.locator(".cut-summary").screenshot(path="/tmp/aas-v032-summary.png")
        assert not errors,errors
        print("PASS: Natural default; three choices only before processing; actual selected Dynamic in POST; old sliders removed; summary visible; no cut control after processing")
        browser.close()
finally:
    server.terminate();server.wait(timeout=15)
