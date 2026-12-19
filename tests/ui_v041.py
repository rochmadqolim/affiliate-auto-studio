"""v0.4.1 browser acceptance. Requires Playwright and Chromium.
Run with: python -m tests.ui_v041 (isolated temporary test data).
"""
import os,sys,subprocess,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import ff,TEMP,CUES,SETTINGS
from backend.main import put,folder,now,save_review_files,get,OUTPUT

def sample(pid,name):
    f=folder(pid);f.mkdir()
    ff("-f","lavfi","-i","color=c=0x607b8b:s=360x640:r=30:d=6","-f","lavfi","-i","sine=frequency=220:duration=6",
       "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",f/"prepared.mp4")
    out=OUTPUT/pid;out.mkdir();(out/"final.mp4").write_bytes(b"video");(out/"cover.jpg").write_bytes(b"cover")
    data={"id":pid,"created_at":now(),"settings":{**SETTINGS,"product":name,"framework":"AIDA","warm_grade":False,"color_treatment":"natural","cut_mode":"natural"},
          "original_name":"prepared.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved",
          "error":None,"progress":100,"duration":6.0,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper",
          "outputs":[{"id":"1","folder":out.name,"created_at":now(),"revision":3,"has_cover":True}]}
    put(data);save_review_files(get(pid),original=True)
    return data
a=sample("ui041-a","Active Project")
b=sample("ui041-b","Background Project")
c=sample("ui041-c","Busy Project")
d=sample("ui041-d","Delete With Outputs")
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],
    env={**os.environ,"AAS_DATA_DIR":str(TEMP.name)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(75):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("Server failed")
    put({**c,"status":"rendering"})
    with sync_playwright() as pw:
        executable=os.environ.get("CHROMIUM_BIN")
        if not executable and Path("/usr/bin/chromium").is_file():executable="/usr/bin/chromium"
        browser=pw.chromium.launch(**({"executable_path":executable} if executable else {}),args=["--no-sandbox","--disable-dev-shm-usage"])
        page=browser.new_page(viewport={"width":1366,"height":768})
        errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto("http://127.0.0.1:8765")
        page.get_by_role("button",name="Active Project · AIDA").click()
        page.wait_for_function("document.querySelector('video')?.readyState>=1")
        page.evaluate("window.activeVideo=document.querySelector('video');activeVideo.currentTime=1")
        page.wait_for_function("Math.abs(activeVideo.currentTime-1)<.1")
        page.get_by_label("Text cue 1",exact=True).fill("Draft retained")
        before=page.locator(".video-frame").bounding_box()
        assert page.locator(".topbar .delete-trigger").count()==0
        assert page.get_by_role("button",name="Hapus project Busy Project",exact=True).is_disabled()
        # Theme and accent are global, not project settings. Video element, time and draft stay.
        page.get_by_role("button",name="Switch to light mode").click()
        assert page.locator("html").get_attribute("data-theme")=="light"
        page.get_by_role("button",name="Accent color",exact=True).click()
        box=page.get_by_role("dialog",name="Accent color")
        swatches=box.locator(".accent-swatch")
        assert swatches.count()==8
        assert len({round(s.bounding_box()["y"]) for s in swatches.all()})==1
        assert box.bounding_box()["x"]>=0 and box.bounding_box()["x"]+box.bounding_box()["width"]<=1366
        box.get_by_role("button",name="Lavender",exact=True).click()
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-fill').trim()")=="#B6A0EF"
        box.get_by_label("Custom HEX",exact=True).fill("#000000")
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-fill').trim()")=="#000000"
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-on').trim()")=="#FFFFFF"
        box.get_by_label("Custom HEX",exact=True).fill("#12")
        assert box.get_by_label("Custom HEX",exact=True).get_attribute("aria-invalid")=="true"
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-fill').trim()")=="#000000"
        box.get_by_role("button",name="Reset",exact=True).click()
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-fill').trim()")=="#D3ED96"
        box.get_by_role("button",name="Teal",exact=True).click()
        page.keyboard.press("Escape")
        assert not box.is_visible()
        assert page.evaluate("document.querySelector('video')===activeVideo && Math.abs(activeVideo.currentTime-1)<.1")
        assert page.get_by_label("Text cue 1",exact=True).input_value()=="Draft retained"
        assert get(a["id"])["settings"]==a["settings"]
        # Deleting a different history item does not switch project or discard current edits.
        def trash(name):
            row=page.locator(".project-row").filter(has_text=name)
            row.hover();row.get_by_role("button",name="Hapus project "+name,exact=True).click()
        trash("Background Project")
        dialog=page.locator(".delete-dialog")
        assert dialog.get_by_text("Background Project",exact=True).is_visible()
        assert not dialog.get_by_role("checkbox").is_checked()
        dialog.get_by_role("button",name="Batal",exact=True).click()
        assert folder(b["id"]).exists()
        trash("Background Project")
        dialog.get_by_role("button",name="Hapus permanen",exact=True).click()
        page.locator(".toast-success").filter(has_text="Background Project").wait_for()
        assert not folder(b["id"]).exists() and (OUTPUT/b["id"]/"cover.jpg").exists()
        assert page.get_by_role("heading",name="Active Project",exact=True).is_visible()
        assert page.evaluate("document.querySelector('video')===activeVideo && Math.abs(activeVideo.currentTime-1)<.1")
        assert page.get_by_label("Text cue 1",exact=True).input_value()=="Draft retained"
        # Toast stays on hover, no layout shift. Release => timer resumes.
        toast=page.locator(".toast-success").filter(has_text="Background Project")
        toast.hover();page.wait_for_timeout(3300);assert toast.is_visible()
        assert page.locator(".video-frame").bounding_box()==before
        page.mouse.move(10,10);toast.wait_for(state="detached",timeout=4000)
        # Editing success toast and manual dismiss.
        page.get_by_role("button",name="Simpan subtitle",exact=True).click()
        toast=page.locator(".toast-success").filter(has_text="Subtitle tersimpan.")
        toast.wait_for();toast.get_by_role("button",name="Tutup notifikasi").click();toast.wait_for(state="detached")
        page.get_by_role("button",name="Approve",exact=True).click()
        page.locator(".toast-success").filter(has_text="Subtitle disetujui.").wait_for()
        # A rejected action stays visible until dismiss and does not shift the canvas.
        def blocked(route):
            if route.request.method=="PUT":route.fulfill(status=409,json={"detail":"Uji notifikasi error"})
            else:route.continue_()
        page.route("**/api/projects/ui041-a/review",blocked)
        page.get_by_label("Text cue 1",exact=True).fill("Error test")
        page.get_by_role("button",name="Simpan subtitle",exact=True).click()
        toast=page.locator(".toast-error").filter(has_text="Uji notifikasi error")
        toast.wait_for();page.wait_for_timeout(5500);assert toast.is_visible()
        toast.get_by_role("button",name="Tutup notifikasi").click()
        page.unroute("**/api/projects/ui041-a/review",blocked)
        # Busy guard, optional output deletion, collapse controls, and reload persistence.
        trash("Delete With Outputs")
        dialog.get_by_role("checkbox").check()
        dialog.get_by_role("button",name="Hapus permanen",exact=True).click()
        page.locator(".toast-success").filter(has_text="Delete With Outputs").wait_for()
        assert not folder(d["id"]).exists() and not (OUTPUT/d["id"]).exists()
        page.get_by_role("button",name="Collapse sidebar").click()
        assert page.get_by_role("button",name="Hapus project Active Project",exact=True).count()==1
        page.get_by_role("button",name="Expand sidebar").click()
        for width,height in [(1366,768),(1920,1080)]:
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("document.documentElement.scrollHeight<=innerHeight+1 && document.documentElement.scrollWidth<=innerWidth+1")
            assert page.locator(".workspace-footer").bounding_box()["y"]+page.locator(".workspace-footer").bounding_box()["height"]<=height
        page.reload()
        assert page.locator("html").get_attribute("data-theme")=="light"
        assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent-fill').trim()")=="#68CBB5"
        assert page.get_by_role("button",name="Switch to dark mode").is_visible()
        assert not errors,errors
        print("PASS: both themes, one-row palette, live contrast, persistence, non-active deletion, timer pause/dismiss, sticky error, fixed viewport")
        browser.close()
finally:
    server.terminate();server.wait(timeout=15)
