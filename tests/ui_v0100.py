"""Real production frontend, local authenticated API, desktop/mobile smoke."""
import os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:18780"
CODE=r'''
import os,subprocess
from pathlib import Path
from backend import secure_auth as sa,secure_network as net,main
from engine import subtitle_studio as studio
import uvicorn
root=Path(os.environ["AAS_DATA_DIR"])
net.configure(net.Access(18780))
a=sa.AuthStore(root/"test-auth.sqlite3");a.set_pin("591472");sa.configure_store(a)
for label,pid,sharing in [("Desktop","a"*32,False),("Mobile","b"*32,False),("Sharing","c"*32,True)]:
 f=main.folder(pid);f.mkdir()
 subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=270x480:r=30:d=3","-f","lavfi","-i","sine=frequency=220:duration=3","-t","3","-c:v","libx264","-threads","1","-c:a","aac",str(f/"prepared.mp4")],check=True)
 s=(main.SharingSettings(sharing_title=label,product=label,cut_mode="off") if sharing else main.Settings(product=label,problem="Demo")).model_dump()
 studio.save_config(s,studio.PRESETS[-1]["config"])
 main.put(dict(id=pid,created_at=main.now(),settings=s,original_name="demo.mp4",original_file="original.mp4",status="approved",stage="review",progress=100,message="OK",error=None,duration=3.,cues=[dict(start=.1,end=2.8,text="Rambut mudah rontok",words=[])],revision=1,approved_revision=1,subtitle_source="reviewed",outputs=[]))
uvicorn.run(main.app,host="127.0.0.1",port=18780,log_level="warning")
'''
with tempfile.TemporaryDirectory() as tmp:
 env={**os.environ,"AAS_DATA_DIR":tmp,"AAS_MODELS_DIR":tmp,"AAS_PORT":"18780","AAS_RESOURCE_PROFILE":"eco"}
 server=subprocess.Popen([sys.executable,"-c",CODE],cwd=ROOT,env=env)
 try:
  for _ in range(100):
   try:urllib.request.urlopen(URL,timeout=.3);break
   except Exception:time.sleep(.15)
  else:raise RuntimeError("server not ready")
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox"])
   for label,pid,w,h,mobile in [("Desktop","a"*32,1366,768,False),("Mobile","b"*32,390,844,True),("Sharing","c"*32,768,1024,True)]:
    page=browser.new_page(viewport=dict(width=w,height=h),is_mobile=mobile,has_touch=mobile)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL);page.locator("#pin").fill("591472");page.get_by_role("button",name="Buka Studio").click()
    page.get_by_role("button",name="Project History",exact=True).click()
    page.get_by_role("button",name=label+(" · Sharing" if label=="Sharing" else " · AIDA"),exact=True).click()
    page.locator("video").wait_for()
    page.get_by_role("button",name="Editing",exact=True).click()
    if label=="Sharing":
     assert not page.get_by_role("button",name="Shopee Safe Zone").count()
     assert not page.get_by_text("Video Framing",exact=True).count()
    else:
     zone=page.get_by_role("button",name="Shopee Safe Zone")
     assert zone.get_attribute("aria-pressed")=="true";zone.click();assert not page.locator(".platform-safe-zone").count();zone.click()
     page.get_by_text("Video Framing",exact=True).click()
     slider=page.get_by_role("slider",name="Position X")
     slider.fill("15")
     page.wait_for_function("document.querySelector('video').style.transform.includes('1.3')")
     page.get_by_role("slider",name="Video timeline").wait_for()
     page.get_by_text("Auto Fill · Tersimpan",exact=True).wait_for()
     data=page.request.get(URL+"/api/projects/"+pid+"/framing").json()
     assert data["framing"]==dict(scale=130,x=15,y=0),data
     # Range transport and live bounding-box warning on an actual subtitle cue.
     page.get_by_role("slider",name="Video timeline").fill("1")
     page.locator(".zone-readout.danger").wait_for(timeout=8000)
     page.get_by_role("button",name="Reset",exact=True).click()
     page.get_by_text("Auto Fill · Tersimpan",exact=True).wait_for()
     assert page.request.get(URL+"/api/projects/"+pid+"/framing").json()["framing"]==dict(scale=100,x=0,y=0)
     assert page.locator("video").evaluate("(v)=>v.controls")
     assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert not errors,errors
    print("PASS",label,w,h,flush=True);page.close()
   browser.close()
 finally:
  server.terminate();server.wait(timeout=20)
