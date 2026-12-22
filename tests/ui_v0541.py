"""Focused mobile workspace regression. Uses disposable server/data."""
import json,os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
SCREEN=Path(os.getenv("AAS_SCREENSHOT_DIR",str(ROOT.parent/"ui0541")));SCREEN.mkdir(exist_ok=True)
URL="http://127.0.0.1:8000"
def api(path):return json.load(urllib.request.urlopen(URL+"/api"+path))
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,"AAS_DATA_DIR":td,"AAS_MODELS_DIR":str(Path(td)/"models")}
 code=r'''
import json,uuid,subprocess,time
from datetime import datetime,timezone,timedelta
from PIL import Image
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app,get,put,folder,connect,OUTPUT,STORAGE
c=TestClient(app,base_url="http://localhost:8000")
ids={}
for name,days,pin,status in [("Expired demo",10,False,"rendered"),("Pinned demo",15,True,"rendered"),("Soon demo",6.5,False,"rendered"),("Active demo",1,False,"approved")]+[(f"Extra {i}",1,False,"approved") for i in range(10)]:
 with patch("backend.main.EXEC.submit"):
  r=c.post("/api/projects",data={"config":json.dumps({"product":name,"problem":"Demo","framework":"PAS"})},files={"video":("clip.mp4",b"demo","video/mp4")})
 assert r.status_code==201,r.text
 p=get(r.json()["id"]);pid=p["id"];ids[name]=pid;p.update(status=status,stage="review",duration=2,cues=[{"start":0,"end":2,"text":"Demo subtitle"}],revision=2,approved_revision=2)
 subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=0x483b68:s=270x480:r=30:d=2","-c:v","libx264","-threads","2","-preset","ultrafast",str(folder(pid)/"prepared.mp4")],check=True)
 if status=="rendered":
  out=OUTPUT/pid;out.mkdir();Image.new("RGB",(135,240),"#486773").save(out/"cover.jpg")
  p["outputs"]=[{"id":"cover","folder":pid,"video_filename":"final.mp4","cover_filename":"cover.jpg","created_at":p["created_at"],"revision":2,"has_cover":True}]
 put(p)
 stamp=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat();p["updated_at"]=stamp
 with connect() as con:con.execute("UPDATE projects SET updated=?,body=? WHERE id=?",(stamp,json.dumps(p),pid))
 if pin:STORAGE.pin(pid,True)
# Keep scheduler disabled so manual cleanup can be tested after startup.
d=STORAGE.read();d["grace_until"]=0;d["policy"]["enabled"]=False;STORAGE.write(d)
print(json.dumps(ids))
'''
 ids=json.loads(subprocess.check_output([sys.executable,"-c",code],env=env,cwd=ROOT,text=True).strip().splitlines()[-1])
 server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8000"],env=env,cwd=ROOT,stdout=open(SCREEN/"server.log","w"),stderr=subprocess.STDOUT)
 try:
  for _ in range(100):
   try:api("/health");break
   except Exception:time.sleep(.2)
  else:raise RuntimeError("server not ready")
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage"])
   for w,h,mobile in [(390,844,True),(320,568,True),(844,390,True),(1366,768,False)]:
    page=browser.new_page(viewport={"width":w,"height":h},is_mobile=mobile,has_touch=mobile)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL)
    def fixed(el,scroll):
     before=el.bounding_box();assert before and before["height"]>0
     scroll.evaluate("(e)=>e.scrollTop=e.scrollHeight")
     after=el.bounding_box();assert after and abs(before["y"]-after["y"])<2
     assert page.evaluate("window.scrollY===0 && document.documentElement.scrollWidth<=innerWidth+1")
    if mobile:
     page.locator(".mobile-create").wait_for()
     footer=page.locator(".canvas-footer")
     scroll=page.locator(".new-project-scroll")
     page.get_by_role("button",name="Pengaturan processing",exact=False).click()
     assert scroll.evaluate("(e)=>e.scrollHeight>e.clientHeight")
     fixed(footer,scroll)
    page.get_by_role("button",name="Project History",exact=True).click()
    page.get_by_role("button",name="Active demo · PAS").wait_for()
    if mobile:
     assert page.locator(".history-table").evaluate("(e)=>e.scrollHeight>e.clientHeight")
     fixed(page.locator(".history-tools"),page.locator(".history-table"))
    page.get_by_role("button",name="Active demo · PAS").click()
    page.get_by_role("button",name="Import SRT",exact=True).wait_for()
    if mobile:
     assert not page.locator(".studio-navigation").is_visible()
     back=page.get_by_role("button",name="Kembali ke Project History")
     assert back.is_visible()
     for tab in ["Review","Editing","Design","Exports"]:
      page.get_by_role("button",name=tab,exact=True).click()
      frame=page.locator(".video-frame")
      pane=page.locator(".workspace-pane:visible")
      assert pane.evaluate("(e)=>e.clientHeight>20"),(w,h,tab)
      fixed(frame,pane)
      if tab!="Design":assert not page.get_by_role("button",name="Move text").is_visible()
      assert page.get_by_label("Preview height").is_visible()
     page.get_by_role("button",name="Review",exact=True).click()
     text=page.locator(".cue-content textarea").first
     text.fill("Draft masih ada")
     page.once("dialog",lambda d:d.dismiss());back.click()
     assert back.is_visible() and text.input_value()=="Draft masih ada"
     page.once("dialog",lambda d:d.accept());back.click()
     page.get_by_role("button",name="Active demo · PAS").click()
     assert text.input_value()=="Draft masih ada"
     page.get_by_role("button",name="Info",exact=True).click()
     assert page.locator("#preview-information").is_visible()
    else:
     assert page.locator(".studio-navigation").is_visible()
     assert page.locator(".focus-header").count()==0
    assert not errors,errors
    page.close();print("PASS workspace",w,h,flush=True)
   browser.close()
 finally:
  server.terminate();server.wait(timeout=10)
