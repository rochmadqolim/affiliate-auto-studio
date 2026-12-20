"""Chromium integration with real API/SQLite, no intercepted style requests."""
import base64,io,json,os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
SCREEN=Path(os.getenv("AAS_SCREENSHOT_DIR",str(ROOT.parent/"ui0511")));SCREEN.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,"AAS_DATA_DIR":td,"AAS_MODELS_DIR":td}
 code=r'''
import copy,json
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app,get,put,folder
import subprocess
c=TestClient(app,base_url="http://localhost:8765")
for mode,conf in [("affiliate",{"product":"Studio Affiliate","problem":"Demo","framework":"PAS"}),("sharing",{"content_mode":"sharing","sharing_title":"Studio Sharing"})]:
 with patch("backend.main.EXEC.submit"):
  r=c.post("/api/projects",data={"config":json.dumps(conf)},files={"video":("clip.mp4",b"demo","video/mp4")})
 p=get(r.json()["id"]);p.update(status="approved",stage="review",duration=3.6,cues=[{"start":0,"end":3.6,"text":"Jangan takut untuk mulai sekarang"}],revision=2,approved_revision=2)
 subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=0x888888:s=1080x1920:r=30:d=3.6","-c:v","libx264","-threads","2","-preset","ultrafast",str(folder(p["id"])/"prepared.mp4")],check=True)
 put(p)
'''
 subprocess.run([sys.executable,"-c",code],env=env,cwd=ROOT,check=True)
 server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],env=env,cwd=ROOT,stdout=open(SCREEN/"server.log","w"),stderr=subprocess.STDOUT)
 try:
  for _ in range(100):
   try:
    urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5);break
   except Exception:time.sleep(.15)
  else:raise RuntimeError("server not ready")
  def get(path):return json.load(urllib.request.urlopen("http://127.0.0.1:8765/api"+path))
  projects=get("/projects")
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage"])
   for w,h in [(1366,768),(768,1024),(390,844),(320,568)]:
    page=browser.new_page(viewport={"width":w,"height":h},is_mobile=w<650,has_touch=w<650)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto("http://127.0.0.1:8765")
    page.get_by_role("button",name="Project History",exact=True).click()
    page.get_by_role("button",name="Studio Sharing · Sharing",exact=True).click()
    page.get_by_role("button",name="Design",exact=True).click()
    page.get_by_role("button",name="TikTok Viral",exact=True).wait_for()
    assert page.locator("video").count()==1
    assert page.get_by_role("button",name="Cover",exact=True).count()==0
    assert page.locator(".studio-gallery button").count()==5
    page.get_by_role("button",name="TikTok Viral",exact=True).click()
    page.get_by_text("All changes saved",exact=True).wait_for()
    if w<=650:
     page.locator(".mobile-design").wait_for()
     frame=page.locator(".video-frame");before=frame.bounding_box()
     pane=page.locator(".workspace-pane:visible")
     pane.evaluate("(el)=>el.scrollTop=el.scrollHeight")
     after=frame.bounding_box();assert abs(before["y"]-after["y"])<2
     pane.evaluate("(el)=>el.scrollTop=0")
     page.get_by_role("button",name="Move text").click()
     surface=page.locator(".position-surface");surface.wait_for();r=surface.bounding_box()
     project=next(p for p in projects if p["settings"].get("content_mode","affiliate")=="sharing")
     state=get("/projects/"+project["id"]+"/subtitle-studio");old=state["config"]["x"];rev=state["visual_revision"]
     page.mouse.move(r["x"]+r["width"]*.45,r["y"]+r["height"]*.45);page.mouse.down();page.mouse.move(r["x"]+r["width"]*.6,r["y"]+r["height"]*.45,steps=5)
     assert get("/projects/"+project["id"]+"/subtitle-studio")["visual_revision"]==rev
     page.mouse.up();page.get_by_text("All changes saved",exact=True).wait_for()
     assert get("/projects/"+project["id"]+"/subtitle-studio")["config"]["x"]!=old
     page.get_by_role("button",name="Done",exact=True).click()
     page.get_by_role("button",name="Reset to Preset").click();page.get_by_text("All changes saved",exact=True).wait_for()
    else:assert page.locator(".mobile-design").count()==0
    assert page.locator(".subtitle-inspector details[open]").count()==0
    assert page.locator(".studio-effect-demo").count()==0
    assert page.locator(".animation-options button").count()==6
    page.locator(".subtitle-inspector summary").filter(has_text="Position").click()
    page.get_by_role("button",name="Top",exact=True).click()
    page.get_by_text("All changes saved",exact=True).wait_for()
    page.locator(".subtitle-inspector summary").filter(has_text="Text Appearance").click()
    assert page.locator(".subtitle-inspector details[open]").count()==1
    checkbox=page.get_by_role("button",name="UPPERCASE",exact=True)
    assert checkbox.get_attribute("aria-pressed")=="true";checkbox.click()
    assert page.get_by_role("button",name="Render final").is_disabled()
    page.get_by_text("All changes saved",exact=True).wait_for()
    project=next(p for p in projects if p["settings"].get("content_mode","affiliate")=="sharing")
    state=get("/projects/"+project["id"]+"/subtitle-studio");assert not state["config"]["uppercase"]
    assert page.get_by_text("Font aktif: Oswald Bold (mendukung huruf kecil)").is_visible()
    assert page.get_by_role("button",name="UPPERCASE",exact=True).count()==1
    if w==1366:
     page.locator("#studio-font-size").scroll_into_view_if_needed();page.screenshot(path=str(SCREEN/"uppercase-off.png"))
    checkbox.click();page.get_by_text("All changes saved",exact=True).wait_for()
    page.get_by_role("button",name="Reset to Preset").click();page.get_by_text("All changes saved",exact=True).wait_for()
    page.get_by_role("button",name="Advanced",exact=True).click()
    assert page.locator(".subtitle-inspector details[open]").count()==0
    page.locator(".subtitle-inspector summary").filter(has_text="Typography").click()
    assert page.get_by_role("combobox",name="Font family").is_visible()
    assert page.get_by_role("combobox",name="Font weight").count()==0
    page.locator(".subtitle-inspector summary").filter(has_text="Text Effects").click()
    assert page.locator(".subtitle-inspector details[open]").count()==1
    # Set multiple values rapidly; verify latest persisted.
    slider=page.get_by_label("Text Stroke",exact=True)
    slider.evaluate("(e)=>{const s=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;s.call(e,'12');e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));}")
    page.get_by_text("All changes saved",exact=True).wait_for()
    state=get("/projects/"+project["id"]+"/subtitle-studio")
    assert state["config"]["stroke"]==12,state
    # Visual data from actual canvas vs libass frame over neutral background.
    if w==1366:
     page.locator("video").evaluate("(v)=>{v.currentTime=.2;v.pause()}")
     page.wait_for_timeout(600)
     canvas=page.locator(".realtime-subtitle canvas")
     raw=canvas.evaluate("(c)=>c.toDataURL('image/png')").split(",")[1]
     overlay=Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGBA").resize((1080,1920),Image.Resampling.BILINEAR)
     backdrop=Image.new("RGBA",overlay.size,(136,136,136,255));backdrop.alpha_composite(overlay);backdrop.convert("RGB").save(SCREEN/"browser-overlay.png")
     ass=get("/projects/"+project["id"]+"/visuals/subtitle-overlay")["ass"]
     (SCREEN/"compare.ass").write_text(ass)
     subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=0x888888:s=1080x1920:r=30:d=0.5","-vf",f"ass={SCREEN/'compare.ass'}:fontsdir={ROOT/'engine/subtitle_fonts'}","-ss","0.2","-frames:v","1","-threads","1",str(SCREEN/"libass.png")],check=True)
     def bounds(img):
      a=np.array(Image.open(img).convert("RGB"));m=(a[:,:,0]>190)&(a[:,:,1]>160)&(a[:,:,2]<100);ys,xs=np.where(m);assert len(xs)>100;return [int(xs.min()),int(ys.min()),int(xs.max()),int(ys.max()),int(len(xs))]
     b,f=bounds(SCREEN/"browser-overlay.png"),bounds(SCREEN/"libass.png")
     print("Canvas/libass active fill bounds",b,f,flush=True)
     assert max(abs(a-b) for a,b in zip(b[:4],f[:4]))<45,(b,f)
    page.get_by_role("button",name="Reset to Preset").click();page.get_by_text("All changes saved",exact=True).wait_for()
    assert get("/projects/"+project["id"]+"/subtitle-studio")["config"]["stroke"]==2.5
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
    page.screenshot(path=str(SCREEN/f"sharing-{w}.png"))
    if w==1366:
     page.get_by_role("button",name="Minimal Dark",exact=True).click();page.get_by_text("All changes saved",exact=True).wait_for()
     state=get("/projects/"+project["id"]+"/subtitle-studio");assert state["config"]["box_text"]=="#000000" and state["config"]["box_color"]=="#ffffff" and state["config"]["shadow"]==3
     page.locator("video").evaluate("(v)=>{v.currentTime=.8;v.pause()}");page.locator(".studio-effects").first.scroll_into_view_if_needed();page.wait_for_timeout(400);page.screenshot(path=str(SCREEN/"minimal-dark.png"))
     page.get_by_role("button",name="Basic",exact=True).click()
     assert page.locator(".subtitle-inspector details[open]").count()==0
     page.locator(".subtitle-inspector summary").filter(has_text="Text Appearance").click()
     page.get_by_role("button",name="Custom Active Box",exact=True).click()
     page.get_by_role("textbox",name="Active Box HEX").fill("#FF2244")
     page.get_by_role("button",name="Done",exact=True).click()
     page.get_by_text("All changes saved",exact=True).wait_for()
     state=get("/projects/"+project["id"]+"/subtitle-studio");assert state["config"]["box_color"]=="#ff2244" and state["config"]["box_text"]=="#000000"
     page.get_by_role("button",name="Reset to Preset").click();page.get_by_text("All changes saved",exact=True).wait_for()
     page.get_by_role("button",name="Reels Karaoke",exact=True).click();page.get_by_text("All changes saved",exact=True).wait_for()
     page.locator(".studio-gallery").scroll_into_view_if_needed()
     page.wait_for_function("document.querySelectorAll('.studio-sample[data-animating=true]').length>0")
     page.locator("video").evaluate("(v)=>{v.currentTime=0;v.play()}")
     page.wait_for_function("document.querySelector('video').currentTime>.3")
     assert page.locator(".studio-sample[data-animating=true]").count()==0
     assert page.locator(".realtime-subtitle canvas").evaluate("(c)=>c.width")<1080
     page.locator("video").evaluate("(v)=>v.pause()")
     page.wait_for_function("document.querySelectorAll('.studio-sample[data-animating=true]').length>0")
     page.reload();page.get_by_role("button",name="Project History",exact=True).click();page.get_by_role("button",name="Studio Sharing · Sharing",exact=True).click();page.get_by_role("button",name="Design",exact=True).click();page.get_by_role("button",name="Reels Karaoke",exact=True).wait_for()
     assert page.get_by_role("button",name="Reels Karaoke",exact=True).get_attribute("aria-pressed")=="true"
     print("Minimal Dark independent color / sample pause-resume / adaptive canvas / persisted reload PASS",flush=True)
     page.get_by_role("button",name="Project History",exact=True).click()
     page.get_by_role("button",name="Studio Affiliate · PAS",exact=True).click()
     page.get_by_role("button",name="Import SRT",exact=True).wait_for()
     page.get_by_role("button",name="Design",exact=True).click()
     page.get_by_role("button",name="Cover",exact=True).wait_for()
     page.get_by_role("button",name="TikTok Viral",exact=True).wait_for()
     page.get_by_role("button",name="Cover",exact=True).click()
     assert page.get_by_role("button",name="Subtitle",exact=True).is_visible()
     page.get_by_role("button",name="Subtitle",exact=True).click()
     page.get_by_role("button",name="YouTube Shorts",exact=True).click()
     page.get_by_text("All changes saved",exact=True).wait_for()
     affiliate=next(p for p in projects if p["settings"].get("content_mode","affiliate")=="affiliate")
     assert get("/projects/"+affiliate["id"]+"/subtitle-studio")["config"]["preset_id"]=="youtube-shorts"
     page.locator(".workspace-pane:visible").evaluate("(e)=>e.scrollTop=0")
     page.screenshot(path=str(SCREEN/"affiliate-1366.png"))
     print("Affiliate Design / Cover / Review Import SRT reachable PASS",flush=True)
    assert not errors, errors
    print("UI",w,h,"PASS",flush=True)
    page.close()
   browser.close()
 finally:
  server.terminate();server.wait(timeout=10)
