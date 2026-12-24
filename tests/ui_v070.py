"""Focused browser smoke against production dist; disposable authenticated data."""
import os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:18770"
CODE=r'''
import os,subprocess
from pathlib import Path
from backend import secure_auth as sa,secure_network as net
from backend.main import app,folder,put,now,Settings,STORAGE
from engine.thumbnail_studio import make
from PIL import Image
import uvicorn
net.configure(net.Access(18770))
a=sa.AuthStore(Path(os.environ["AAS_DATA_DIR"])/"test-auth.sqlite3");a.set_pin("591472");sa.configure_store(a)
for mode,pid in [("affiliate","a"*32),("sharing","b"*32)]:
 f=folder(pid);f.mkdir(exist_ok=True)
 subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=blue:s=540x960:r=30:d=2","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","2","-c:v","libx264","-threads","1","-c:a","aac",str(f/"prepared.mp4")],check=True)
 root=f/"smart_thumbnail";root.mkdir();img="c"*32
 Image.new("RGB",(540,960),"#345678").save(root/(img+".png"))
 s=Settings(product="Cover Demo "+mode,problem="Demo").model_dump()
 if mode=="sharing":s.update(content_mode="sharing",framework="Sharing",sharing_profile="cinematic_editorial")
 s["thumbnail_studio"]=make("Triple Impact","Cover Demo",source="upload",time=0,upload=img).model_dump()
 put(dict(id=pid,created_at=now(),settings=s,original_name="demo.mp4",original_file="demo.mp4",status="approved",stage="review",progress=100,message="OK",error=None,duration=2,cues=[dict(start=.1,end=1.5,text="Cover Demo")],revision=1,approved_revision=1,subtitle_source="reviewed",outputs=[]))
uvicorn.run(app,host="127.0.0.1",port=18770,log_level="warning")
'''
with tempfile.TemporaryDirectory() as tmp:
 env={**os.environ,"AAS_DATA_DIR":tmp,"AAS_MODELS_DIR":tmp,"AAS_PORT":"18770"}
 server=subprocess.Popen([sys.executable,"-c",CODE],cwd=ROOT,env=env)
 try:
  for _ in range(100):
   try:urllib.request.urlopen(URL,timeout=.3);break
   except Exception:time.sleep(.15)
  else:raise RuntimeError("server not ready")
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox"])
   for mode,w,h,mobile,pid in [("affiliate",1366,768,False,"a"*32),("sharing",390,844,True,"b"*32),("affiliate",768,1024,True,"a"*32)]:
    page=browser.new_page(viewport=dict(width=w,height=h),is_mobile=mobile,has_touch=mobile)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(URL);page.locator("#pin").fill("591472");page.get_by_role("button",name="Buka Studio").click()
    page.get_by_role("button",name="Project History",exact=True).click()
    page.get_by_role("button",name="Cover Demo "+mode+" · "+("AIDA" if mode=="affiliate" else "Sharing"),exact=True).click()
    page.get_by_role("button",name="Design",exact=True).click()
    page.get_by_role("button",name="Cover",exact=True).click()
    page.locator(".canvas-cover").wait_for(timeout=30000)
    summary=page.locator(".cover-studio summary").filter(has_text="Video Cover")
    assert not summary.locator("..").evaluate("(e)=>e.open")
    summary.click()
    toggle=page.get_by_role("switch",name="Include Cover in Video")
    if toggle.get_attribute("aria-checked")=="false":toggle.click()
    page.get_by_role("button",name="Overlay",exact=True).wait_for()
    page.get_by_role("button",name="Motion",exact=True).click()
    page.get_by_role("button",name="Fade (0.3s)",exact=True).click()
    page.locator(".cover-status").get_by_text("All changes saved",exact=True).wait_for(timeout=30000)
    cfg=page.request.get(URL+"/api/projects/"+pid+"/smart/studio").json()["video_cover"]
    assert cfg["enabled"] and cfg["type"]=="motion" and cfg["transition"]=="fade",cfg
    page.get_by_role("button",name="Preview Video Cover",exact=True).click()
    page.get_by_role("button",name="Kembali ke preview",exact=True).wait_for(timeout=30000)
    assert page.locator("video").get_attribute("src").startswith("blob:")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    assert not errors,errors
    print("PASS",mode,w,h,flush=True);page.close()
   browser.close()
 finally:
  server.terminate();server.wait(timeout=10)
