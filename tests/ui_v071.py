"""Browser smoke of recovery states on desktop and mobile; actual dist/auth, mocked RAM/ASR."""
import os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:18771"
CODE=r'''
import os,subprocess
from pathlib import Path
from backend import secure_auth as sa,secure_network as net,main
from engine import resources as r
import uvicorn
root=Path(os.environ["AAS_DATA_DIR"])
r.memory_bytes=lambda:(4*r.GIB,int((root/"ram.txt").read_text())*r.MIB)
main.model_ready=lambda *a:True
main.transcribe_prepared=lambda *a,**k:[dict(start=.1,end=1.5,text="Halo dunia",words=[])]
net.configure(net.Access(18771))
a=sa.AuthStore(root/"test-auth.sqlite3");a.set_pin("591472");sa.configure_store(a)
for label,pid in [("Desktop","a"*32),("Mobile","b"*32),("Tablet","c"*32)]:
 f=main.folder(pid);f.mkdir()
 subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=blue:s=180x320:r=30:d=2","-f","lavfi","-i","sine=frequency=220:duration=2","-t","2","-c:v","libx264","-threads","1","-c:a","aac",str(f/"original.mp4")],check=True)
 s=main.SharingSettings(sharing_title=label,product=label,cut_mode="off").model_dump()
 err=r.memory_message("small-id",1195*r.MIB)
 main.put(dict(id=pid,created_at=main.now(),settings=s,original_name="demo.mp4",original_file="original.mp4",status="error",stage="prepare",progress=0,message=err,error=err,duration=None,cues=[],revision=0,approved_revision=None,subtitle_source=None,outputs=[]))
uvicorn.run(main.app,host="127.0.0.1",port=18771,log_level="warning")
'''
with tempfile.TemporaryDirectory() as tmp:
 ram=Path(tmp)/"ram.txt";ram.write_text("1195")
 env={**os.environ,"AAS_DATA_DIR":tmp,"AAS_MODELS_DIR":tmp,"AAS_PORT":"18771","AAS_RESOURCE_PROFILE":"eco"}
 server=subprocess.Popen([sys.executable,"-c",CODE],cwd=ROOT,env=env)
 try:
  for _ in range(100):
   try:urllib.request.urlopen(URL,timeout=.3);break
   except Exception:time.sleep(.15)
  else:raise RuntimeError("server not ready")
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox"])
   for label,w,h,mobile in [("Desktop",1366,768,False),("Mobile",390,844,True),("Tablet",768,1024,True)]:
    ram.write_text("1195")
    page=browser.new_page(viewport=dict(width=w,height=h),is_mobile=mobile,has_touch=mobile)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL);page.locator("#pin").fill("591472");page.get_by_role("button",name="Buka Studio").click()
    page.get_by_role("button",name="Project History",exact=True).click()
    page.get_by_role("button",name=label+" · Sharing",exact=True).click()
    page.locator(".notice").filter(has_text="1195 MB").wait_for()
    assert not page.get_by_role("button",name="Coba lagi",exact=True).count()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    ram.write_text("1800")
    page.get_by_role("button",name="Periksa RAM",exact=True).click()
    page.locator(".notice").filter(has_text="1800 MB").wait_for(timeout=10000)
    assert not page.locator(".notice").filter(has_text="1195 MB").count()
    page.get_by_role("button",name="Coba lagi",exact=True).click()
    page.locator(".processing-report").wait_for(timeout=30000)
    page.get_by_text("Perlu review",exact=True).first.wait_for()
    page.locator("video").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert not errors,errors
    print("PASS",label,w,h,flush=True);page.close()
   browser.close()
 finally:
  server.terminate();server.wait(timeout=20)
