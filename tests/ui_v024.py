"""Real Chromium Delete Project integration, isolated data; optional Playwright."""
import os,sys,subprocess,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from tests.test_visuals import CUES,SETTINGS,ff,TEMP
from backend.main import put,folder,now,save_review_files,OUTPUT
root=Path(TEMP.name)
def sample(pid,name):
    f=folder(pid);f.mkdir()
    ff("-f","lavfi","-i","color=s=360x640:r=30:d=3","-c:v","libx264","-threads","2","-pix_fmt","yuv420p",f/"prepared.mp4")
    out=OUTPUT/pid;out.mkdir()
    (out/"final.mp4").write_bytes(b"final");(out/"cover.jpg").write_bytes(b"cover")
    p={"id":pid,"created_at":now(),"settings":{**SETTINGS,"product":name},"original_name":"sample.mp4","original_file":"original.mp4","status":"rendered","stage":"done","message":"done","error":None,"progress":100,"duration":3.0,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[{"id":"1","folder":out.name,"created_at":now(),"revision":3,"has_cover":True}]}
    put(p);save_review_files(p,original=True)
    return p
a=sample("ui-delete-a","Keep Output")
b=sample("ui-delete-b","Remove Output")
c=sample("ui-delete-c","Busy Project")
server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],env={**os.environ,"AAS_DATA_DIR":str(root)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    for _ in range(75):
        try:
            if urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5).status==200:break
        except OSError:time.sleep(.2)
    else:raise RuntimeError("Server failed")
    put({**c,"status":"rendering"})
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN","/tmp/chromium"),args=["--no-sandbox","--disable-dev-shm-usage","--single-process"])
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto("http://127.0.0.1:8765")
        page.locator(".project-item").filter(has_text="Busy Project").click()
        assert page.get_by_role("button",name="Hapus project Busy Project",exact=True).is_disabled()
        page.locator(".project-item").filter(has_text="Keep Output").click()
        page.wait_for_function("document.querySelector('video')?.readyState>=1")
        page.locator(".project-row").filter(has_text="Keep Output").hover()
        page.get_by_role("button",name="Hapus project Keep Output",exact=True).click()
        assert not page.get_by_role("checkbox",name="Hapus juga hasil render dan thumbnail").is_checked()
        page.get_by_role("button",name="Batal",exact=True).click()
        assert folder(a["id"]).exists()
        # Simulate a server refusal to confirm UI handles it and keeps project.
        def block(route):
            if route.request.method=="DELETE":route.fulfill(status=409,json={"detail":"File masih digunakan."})
            else:route.continue_()
        page.route("**/api/projects/ui-delete-a?*",block)
        page.locator(".project-row").filter(has_text="Keep Output").hover()
        page.get_by_role("button",name="Hapus project Keep Output",exact=True).click()
        page.get_by_role("button",name="Hapus permanen",exact=True).click()
        page.get_by_role("alert").get_by_text("File masih digunakan.").wait_for()
        assert folder(a["id"]).exists()
        page.unroute("**/api/projects/ui-delete-a?*",block)
        page.get_by_role("button",name="Hapus permanen",exact=True).click()
        page.locator(".toast-success").filter(has_text="Project dihapus. Output final dan thumbnail tetap tersimpan").wait_for()
        assert page.locator(".project-item").filter(has_text="Keep Output").count()==0
        assert not folder(a["id"]).exists() and (OUTPUT/a["id"]/"cover.jpg").exists()
        page.locator(".project-item").filter(has_text="Remove Output").click()
        page.locator(".project-row").filter(has_text="Remove Output").hover()
        page.get_by_role("button",name="Hapus project Remove Output",exact=True).click()
        page.get_by_role("checkbox",name="Hapus juga hasil render dan thumbnail").check()
        page.get_by_role("button",name="Hapus permanen",exact=True).click()
        page.locator(".toast-success").filter(has_text="Project dan output terkait dihapus.").wait_for()
        assert not folder(b["id"]).exists() and not (OUTPUT/b["id"]).exists()
        page.reload()
        page.locator(".project-item").filter(has_text="Busy Project").wait_for()
        assert page.locator(".project-item").count()==1
        assert not errors,errors
        print("PASS: busy guard, cancel, default output retention, refusal/retry, explicit output deletion and list persistence in Chromium")
        browser.close()
finally:
    server.terminate();server.wait(timeout=10)
