"""Browser storage workflow and responsive history. Uses disposable server/data."""
import json,os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
SCREEN=Path(os.getenv("AAS_SCREENSHOT_DIR",str(ROOT.parent/"ui053")));SCREEN.mkdir(exist_ok=True)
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
for name,days,pin,status in [("Expired demo",10,False,"rendered"),("Pinned demo",15,True,"rendered"),("Soon demo",6.5,False,"rendered"),("Active demo",1,False,"approved")]:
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
   for w,h in [(1366,768),(1024,768),(768,1024),(390,844),(320,568)]:
    page=browser.new_page(viewport={"width":w,"height":h},is_mobile=w<650,has_touch=w<650)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL)
    trigger=page.get_by_role("button",name="Storage Management",exact=True)
    trigger.click();dialog=page.locator(".storage-dialog");dialog.get_by_text("Total storage used").wait_for()
    assert dialog.get_by_role("button",name="Total projects 4").is_visible()
    assert dialog.get_by_role("button",name="Expand all").is_visible()
    assert dialog.locator(".storage-item").count()==0
    assert dialog.locator(".storage-group").evaluate_all("(es)=>es.every(e=>e.getBoundingClientRect().height>=40)")
    dialog.get_by_role("button",name="Expand all").click();assert dialog.locator(".storage-item").count()==9
    dialog.get_by_role("button",name="Collapse all").click()
    assert dialog.get_by_text("Reclaimable",exact=False).count()==0
    assert dialog.locator(".storage-count").count()==3
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert dialog.evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
    page.screenshot(path=str(SCREEN/f"overview-{w}.png"))
    dialog.get_by_role("tab",name="Retention").click()
    limit=dialog.get_by_role("spinbutton",name="Storage limit GB")
    limit.fill("3.5")
    dialog.get_by_role("button",name="Done").click();dialog.wait_for(state="hidden")
    assert trigger.evaluate("(e)=>document.activeElement===e")
    trigger.click();dialog.get_by_role("tab",name="Retention").click();assert limit.input_value()=="3.5"
    page.keyboard.press("Escape");dialog.wait_for(state="hidden")
    if w>=651:
     trigger.click();dialog.wait_for();page.mouse.click(2,2);dialog.wait_for(state="hidden")
    trigger.click();dialog.get_by_role("tab",name="Overview").click()
    dialog.get_by_role("button",name="Expiring soon 1 ≤ 24 jam").click();dialog.wait_for(state="hidden")
    page.get_by_role("button",name="Soon demo · PAS").wait_for()
    assert page.locator(".history-row").count()==1
    page.locator(".history-filters").get_by_role("button",name="All 4").click()
    page.get_by_role("button",name="Pinned demo · PAS").wait_for()
    assert page.locator(".history-row").count()==4
    page.get_by_role("button",name="Search projects",exact=True).click()
    search=page.get_by_role("textbox",name="Search projects");search.fill("Active");assert page.locator(".history-row").count()==1;search.fill("")
    page.get_by_role("button",name="Sort by Size",exact=True).click()
    assert page.locator(".history-number").all_text_contents()==["1","2","3","4"]
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert page.locator(".history-table").evaluate("(e)=>e.scrollWidth<=e.clientWidth+1")
    page.wait_for_function("Array.from(document.querySelectorAll('.history-thumbnail img')).some(i=>i.complete&&i.naturalWidth>0)")
    page.screenshot(path=str(SCREEN/f"history-{w}.png"))
    page.get_by_role("button",name="Active demo · PAS").click();page.get_by_role("button",name="Import SRT",exact=True).wait_for()
    if w<651:
     back=page.get_by_role("button",name="Kembali ke Project History")
     back.click();page.get_by_role("button",name="Active demo · PAS").wait_for()
    page.get_by_role("button",name="Switch to light mode").click()
    if w==1366:
     text=page.locator(".cue-content textarea").first;text.fill("Draft masih ada")
     page.get_by_role("button",name="Accent color",exact=True).click()
     swatch=page.locator(".accent-swatch").nth(1);swatch.click()
     assert swatch.get_attribute("aria-pressed")=="true"
     page.keyboard.press("Escape")
    trigger.click();dialog.get_by_role("tab",name="Retention").click()
    if w==1366:
     dialog.get_by_text("Completed projects",exact=True).click()
     assert dialog.get_by_role("combobox",name="Completed projects").get_attribute("aria-expanded")=="false"
     dialog.get_by_role("combobox",name="Completed projects").click();dialog.get_by_role("option",name="14",exact=True).click()
     page.wait_for_function("async()=> (await (await fetch('/api/storage')).json()).policy.completed_days===14")
     dialog.get_by_role("combobox",name="Completed projects").click();dialog.get_by_role("option",name="7",exact=True).click()
     page.wait_for_function("async()=> (await (await fetch('/api/storage')).json()).policy.completed_days===7")
    dialog.get_by_role("button",name="Done").click();dialog.wait_for(state="hidden")
    if w<651:page.get_by_role("button",name="Active demo · PAS").click()
    assert page.get_by_role("button",name="Import SRT",exact=True).is_visible()
    if w==1366:assert text.input_value()=="Draft masih ada"
    assert not errors,errors
    page.close();print(f"Storage modal / history / workspace {w}x{h} PASS",flush=True)
   page=browser.new_page(viewport={"width":1366,"height":768})
   page.goto(URL);page.get_by_role("button",name="Project History",exact=True).click()
   page.get_by_role("button",name="Pin Soon demo",exact=True).click();page.get_by_role("button",name="Unpin Soon demo",exact=True).wait_for()
   page.get_by_text("Project berhasil dipin.",exact=True).wait_for()
   assert api("/storage")["projects"][ids["Soon demo"]]["pinned"]
   page.get_by_role("button",name="Storage Management",exact=True).click();dialog=page.locator(".storage-dialog");dialog.get_by_role("tab",name="Cleanup").click()
   dialog.get_by_role("button",name="Clean selected").click();dialog.get_by_role("button",name="Batal").click()
   assert ids["Expired demo"] in api("/storage")["projects"]
   dialog.get_by_role("button",name="Clean selected").click();dialog.get_by_role("button",name="Hapus permanen").click()
   dialog.get_by_text("1 item dibersihkan",exact=False).wait_for()
   assert ids["Expired demo"] not in api("/storage")["projects"]
   assert ids["Pinned demo"] in api("/storage")["projects"]
   print("Pin persistence / cleanup preview / confirm / actual expired deletion PASS",flush=True)
   browser.close()
 finally:
  server.terminate();server.wait(timeout=10)
