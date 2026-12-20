"""Browser/API/SQLite cover editing smoke. Headless Chromium, synthetic media."""
import os,sys,time,json,tempfile,subprocess,urllib.request,io
from pathlib import Path
from PIL import Image,ImageDraw
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
SCREEN=Path(os.getenv("AAS_SCREENSHOT_DIR",str(ROOT.parent/"ui052")));SCREEN.mkdir(exist_ok=True)
URL="http://127.0.0.1:5173"
def get(path):return json.load(urllib.request.urlopen(URL+"/api"+path))
with tempfile.TemporaryDirectory() as td:
 env={**os.environ,"AAS_DATA_DIR":td,"AAS_MODELS_DIR":td}
 clip=Path(td)/"frame.png";asset=Path(td)/"card.png"
 im=Image.new("RGB",(720,1280),"#454f56");d=ImageDraw.Draw(im);d.rectangle((0,0,300,1280),fill="#67756e");d.ellipse((230,140,490,465),fill="#cba58e");d.rounded_rectangle((110,430,620,1280),radius=150,fill="#2c343e");im.save(clip)
 im=Image.new("RGBA",(600,320),"#ece7d8");d=ImageDraw.Draw(im);d.rectangle((30,30,570,80),fill="#42474d");d.rectangle((30,115,240,280),fill="#ac9da2");d.rectangle((260,115,570,280),fill="#7f9e92");im.save(asset)
 code=r'''
import json,sys,subprocess
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app,get,put,folder
c=TestClient(app,base_url="http://localhost:5173")
with patch("backend.main.EXEC.submit"):
 r=c.post("/api/projects",data={"config":json.dumps({"product":"Cover Demo","problem":"Demo","framework":"PAS","reference_script":"Hook: Stop ngedit video kamu sendiri!"})},files={"video":("clip.mp4",b"demo","video/mp4")})
assert r.status_code==201,r.text
p=get(r.json()["id"]);p.update(status="approved",stage="review",duration=3,cues=[{"start":0,"end":2.8,"text":"Stop ngedit video kamu sendiri!"}],revision=2,approved_revision=2)
subprocess.run(["ffmpeg","-v","error","-y","-loop","1","-i",sys.argv[1],"-t","3","-vf","scale=1080:1920","-r","30","-c:v","libx264","-threads","2","-preset","ultrafast","-pix_fmt","yuv420p",str(folder(p["id"])/"prepared.mp4")],check=True)
put(p)
print(p["id"])
'''
 pid=subprocess.check_output([sys.executable,"-c",code,str(clip)],env=env,cwd=ROOT,text=True).strip().splitlines()[-1]
 base="/projects/"+pid+"/smart/studio"
 server=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","5173"],cwd=ROOT,env=env,stdout=open(SCREEN/"server.log","w"),stderr=subprocess.STDOUT)
 try:
  for i in range(100):
   try:get("/health");break
   except Exception:time.sleep(.2)
  else:raise RuntimeError("server not ready")
  with sync_playwright() as pw:
   browser=pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage"])
   def open_cover(page,w):
    page.goto(URL)
    page.get_by_role("button",name="Project History",exact=True).click()
    page.get_by_role("button",name="Cover Demo · PAS",exact=True).click()
    page.get_by_role("button",name="Design",exact=True).click()
    page.get_by_role("button",name="Cover",exact=True).click()
    page.locator(".cover-preset-grid .simple-template-card").first.wait_for(timeout=60000)
    page.locator(".canvas-cover").wait_for(timeout=60000)
   def wait_saved(page):
    page.get_by_text("All changes saved",exact=True).wait_for(timeout=60000)
    assert page.locator(".cover-status").inner_text().find("All changes saved")>=0
   for w,h in [(1366,768),(768,1024),(390,844),(320,568)]:
    page=browser.new_page(viewport={"width":w,"height":h},is_mobile=w<650,has_touch=w<650,accept_downloads=True)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    open_cover(page,w)
    assert page.locator(".cover-preset-grid .simple-template-card").count()==5
    assert page.locator("video").count()==1 and page.locator(".canvas-cover").count()==1
    assert page.locator(".cover-studio details[open]").count()==0
    if w<=650:
     page.locator(".cover-status").get_by_text("Saved",exact=True).or_(page.locator(".cover-status").get_by_text("All changes saved",exact=True)).wait_for()
     page.locator(".mobile-design").wait_for()
     frame=page.locator(".video-frame");old=frame.bounding_box()
     page.locator(".workspace-pane:visible").evaluate("(el)=>el.scrollTop=el.scrollHeight")
     assert abs(old["y"]-frame.bounding_box()["y"])<2
     page.get_by_role("button",name="Move text").click()
     page.get_by_label("Drag target").select_option("1")
     surface=page.locator(".position-surface");r=surface.bounding_box()
     old=get(base)["design"]["blocks"][0]["offset_x"]
     page.mouse.move(r["x"]+r["width"]*.45,r["y"]+r["height"]*.5);page.mouse.down();page.mouse.move(r["x"]+r["width"]*.53,r["y"]+r["height"]*.5,steps=4);page.mouse.up()
     wait_saved(page);assert get(base)["design"]["blocks"][0]["offset_x"]!=old
     page.get_by_role("button",name="Done",exact=True).click()
     page.get_by_role("button",name="Reset to Preset").click();wait_saved(page)
     page.locator(".workspace-pane:visible").evaluate("(el)=>el.scrollTop=0")

    if w==1366:
     wait_saved(page)
     page.get_by_role("button",name="Editorial Highlight",exact=True).click();wait_saved(page)
     assert get(base)["design"]["name"]=="Editorial Highlight"
     page.locator(".cover-studio summary").filter(has_text="Text Structure").filter(has_not_text="Hook").click()
     page.locator(".cover-block").nth(2).click()
     text=page.locator(".cover-block textarea").nth(2)
     for value in ["Tanpa","Tanpa alat","Tanpa alat mahal"]:text.fill(value)
     assert page.get_by_role("button",name="Render final").is_disabled()
     assert page.get_by_text("Unsaved changes",exact=True).is_visible()
     page.locator("summary").filter(has_text="Spacing & Block Position").click()
     wait_saved(page)
     assert page.locator(".cover-studio details[open]").count()==1
     page.locator("summary").filter(has_text="Text Effects").click()
     assert page.locator("details").filter(has=page.locator("summary").filter(has_text="Spacing & Block Position")).first.get_attribute("open") is None
     assert get(base)["design"]["blocks"][2]["text"]=="Tanpa alat mahal"
     page.locator(".cover-studio summary").filter(has_text="Typography").click()
     assert page.locator(".cover-studio details[open]").count()==1
     assert page.get_by_role("combobox",name="Font weight").is_visible()
     page.get_by_role("switch",name="UPPERCASE",exact=True).click();wait_saved(page)
     assert get(base)["design"]["blocks"][2]["uppercase"]
     page.get_by_role("button",name="Reset to Preset",exact=True).click();wait_saved(page)
     x=get(base)["design"];assert x["blocks"][2]["text"]=="Tanpa alat mahal" and not x["blocks"][2]["uppercase"]
     page.locator(".workspace-pane:visible").evaluate("(e)=>e.scrollTop=0")
     page.screenshot(path=str(SCREEN/"typography-1366.png"))
     page.get_by_role("button",name="Composition",exact=True).click()
     page.get_by_label("Upload gambar 1",exact=True).set_input_files(str(asset));wait_saved(page)
     assert get(base)["design"]["composition"]=="cards"
     page.get_by_role("button",name="Split composition",exact=True).click();wait_saved(page)
     assert get(base)["design"]["composition"]=="split"
     page.locator("summary").filter(has_text="Logo Overlay").click()
     page.get_by_label("Upload logo (PNG)").set_input_files(str(asset));wait_saved(page)
     assert get(base)["design"]["logo"]
     page.screenshot(path=str(SCREEN/"composition-1366.png"))
     page.get_by_role("button",name="Source",exact=True).click()
     page.get_by_label("Upload gambar",exact=True).set_input_files(str(clip));wait_saved(page)
     assert get(base)["design"]["source"]=="upload"
     page.locator("summary").filter(has_text="Manual Frame Selection").click()
     page.get_by_role("button",name="Gunakan frame ini").click();wait_saved(page)
     assert get(base)["design"]["source"]=="manual"
     with page.expect_download(timeout=60000) as download:page.get_by_role("button",name="Download Thumbnail",exact=True).click()
     with Image.open(download.value.path()) as im:assert im.size==(1080,1920)
     page.reload();open_cover(page,w)
     assert get(base)["design"]["blocks"][2]["text"]=="Tanpa alat mahal"
     page.get_by_role("combobox",name="Preset collection").click();page.get_by_role("option",name="Legacy templates",exact=True).click()
     page.get_by_role("button",name="Editorial Serif Left",exact=True).wait_for(timeout=60000)
     page.get_by_role("button",name="Editorial Serif Left",exact=True).click();wait_saved(page)
     assert get(base)["legacy"]["name"]=="Editorial Serif Left" and get(base)["design"] is None
     page.get_by_role("combobox",name="Preset collection").click();page.get_by_role("option",name="Modern Editorial",exact=True).click()
     page.get_by_role("button",name="Triple Impact",exact=False).first.click();wait_saved(page)
     assert get(base)["design"]["name"]=="Triple Impact"
     print("PASS gallery, rapid edits, reset, cards/split/logo, upload/manual source, JPG, reload, legacy switch",flush=True)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),w
    page.locator(".workspace-pane:visible").evaluate("(e)=>e.scrollTop=0")
    page.screenshot(path=str(SCREEN/f"cover-{w}.png"))
    assert not errors,errors;print("PASS UI",w,h,flush=True)
    page.close()
   browser.close()
 finally:
  server.terminate();server.wait(timeout=10)
