"""Real browser acceptance, when Playwright Chromium is available."""
import os,sys,time,subprocess,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import ff, TEMP, SETTINGS, CUES
from backend.main import put,folder,now,get,OUTPUT
from engine.smart_caption import MAX_CHARS

def sample(pid,output):
    f=folder(pid);f.mkdir()
    ff("-f","lavfi","-i","color=c=0x607b8b:s=360x640:r=30:d=2","-f","lavfi","-i","sine=frequency=220:duration=2",
       "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
    outputs=[]
    if output:
        out=OUTPUT/pid;out.mkdir();(out/"final.mp4").write_bytes((f/"prepared.mp4").read_bytes())
        outputs=[{"id":"1","folder":out.name,"created_at":now(),"revision":3,"has_cover":False}]
    put({"id":pid,"created_at":now(),"settings":{**SETTINGS,"product":pid+" Shampoo","problem":"wax dan hairspray",
         "framework":"PAS","warm_grade":False,"color_treatment":"natural","cut_mode":"natural"},
         "original_name":"prepared.mp4","original_file":"original.mp4","status":"rendered" if output else "approved",
         "stage":"done" if output else "review","message":"ready","error":None,"progress":100,"duration":2.,
         "cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":outputs})
sample("Rendered",True);sample("Unrendered",False)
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
        page=browser.new_page(viewport={"width":1366,"height":768},permissions=["clipboard-read","clipboard-write"])
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto("http://127.0.0.1:8765")
        page.get_by_role("button",name="Unrendered Shampoo · PAS",exact=True).click()
        page.get_by_role("button",name="Exports").click()
        assert page.locator(".smart-caption").count()==0
        page.get_by_role("button",name="Rendered Shampoo · PAS",exact=True).click()
        page.get_by_role("button",name="Exports").click()
        first=page.get_by_label("Caption 1 dan hashtag")
        second=page.get_by_label("Caption 2 dan hashtag")
        first.wait_for()
        original=first.input_value();other=second.input_value()
        assert len(original)<=MAX_CHARS and len(other)<=MAX_CHARS
        assert len(page.locator(".caption-pov").all_text_contents())==2
        assert len(set(page.locator(".caption-pov").all_text_contents()))==2
        assert page.evaluate("document.documentElement.scrollHeight <= innerHeight+2")
        first.fill("a"*160)
        assert len(first.input_value())==150
        first.fill("Caption manual\n\n#Shampoo")
        page.get_by_role("button",name="Review",exact=True).click()
        page.wait_for_function("document.querySelector('.caption-status')?.textContent==='Tersimpan di project'")
        page.reload()
        page.get_by_role("button",name="Rendered Shampoo · PAS",exact=True).click()
        page.get_by_role("button",name="Exports").click()
        first.wait_for();assert first.input_value()=="Caption manual\n\n#Shampoo"
        assert second.input_value()==other
        page.get_by_role("button",name="Copy",exact=True).first.click()
        assert page.evaluate("navigator.clipboard.readText()")==first.input_value()
        page.get_by_role("button",name="Generate ulang caption 1").click()
        page.wait_for_function("document.querySelector('.caption-card textarea')?.value!=='Caption manual\\n\\n#Shampoo'")
        assert second.input_value()==other
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
        assert not errors,errors
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
