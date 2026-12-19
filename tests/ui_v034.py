"""Browser acceptance: Smart Color exists only after processing, same-player preview,
apply without approval loss, old baked grade guard, and new render options.
Requires Playwright and a working Chromium executable.
"""
import os,sys,subprocess,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import ff,TEMP,CUES,SETTINGS
from backend.main import put,folder,now,save_review_files,get
root=Path(TEMP.name);ids=["ui-034-neutral","ui-034-legacy"]
for pid,legacy in zip(ids,(False,True)):
    f=folder(pid);f.mkdir()
    ff("-f","lavfi","-i","color=c=0x607b8b:s=360x640:r=30:d=6","-f","lavfi","-i","sine=frequency=220:duration=6",
       "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
    put({"id":pid,"created_at":now(),"settings":{**SETTINGS,"product":"Legacy Warm" if legacy else "Neutral Master","warm_grade":legacy},
         "original_name":"prepared.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved",
         "error":None,"progress":100,"duration":6.0,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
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
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto("http://127.0.0.1:8765")
        page.get_by_role("button",name="Project baru",exact=True).click()
        page.locator(".smart-cut-setup").wait_for()
        assert page.get_by_text("Warm colour grade",exact=True).count()==0
        assert page.locator(".smart-color-options").count()==0
        assert page.locator(".smart-audio-options").count()==0
        page.locator(".project-item").filter(has_text="Neutral Master").click()
        box=page.locator(".smart-color-options");box.wait_for()
        assert box.locator(".color-choice").count()==3
        page.wait_for_function("document.querySelector('video')?.readyState>=1")
        page.evaluate("window.originalVideo=document.querySelector('video');originalVideo.currentTime=1")
        page.wait_for_function("Math.abs(originalVideo.currentTime-1)<.1")
        box.get_by_role("button",name="Warm Tone hangat").click()
        page.wait_for_function("getComputedStyle(originalVideo).filter.includes('sepia')")
        assert page.evaluate("document.querySelector('video')===originalVideo && Math.abs(originalVideo.currentTime-1)<.1")
        assert page.locator("video").count()==1
        assert get(ids[0])["settings"].get("color_treatment","natural")=="natural"
        assert page.get_by_role("button",name="Render final").is_disabled()
        box.get_by_role("button",name="Apply Color").click()
        page.get_by_text("Warna diterapkan. Approval subtitle tetap sama.").wait_for()
        assert get(ids[0])["settings"]["color_treatment"]=="warm"
        assert get(ids[0])["approved_revision"]==3
        assert page.evaluate("document.querySelector('video')===originalVideo && Math.abs(originalVideo.currentTime-1)<.1")
        box.get_by_role("button",name="Vibrant Warna hidup").click()
        box.get_by_role("button",name="Reset",exact=True).click()
        assert get(ids[0])["settings"]["color_treatment"]=="warm"
        assert box.get_by_role("button",name="Warm Tone hangat").get_attribute("aria-pressed")=="true"
        box.screenshot(path="/tmp/aas-v034-color.png")
        page.get_by_text("Noise reduction",exact=True).click()
        page.get_by_role("button",name="Simpan editing settings").click()
        page.get_by_text("Editing settings tersimpan.").wait_for()
        assert get(ids[0])["settings"]["noise_reduction"] is True
        page.locator(".project-item").filter(has_text="Legacy Warm").click()
        box.get_by_text("Warm sudah diterapkan",exact=True).wait_for()
        assert box.locator(".color-choice").count()==0
        assert page.evaluate("getComputedStyle(document.querySelector('video')).filter==='none'")
        assert get(ids[1])["approved_revision"]==3
        assert not errors,errors
        print("PASS: post-processing color UI, unchanged player/timestamp/approval, draft/apply/reset, legacy guard, noise option")
        browser.close()
finally:
    server.terminate();server.wait(timeout=15)
