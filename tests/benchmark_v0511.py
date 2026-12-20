"""Actual browser playback benchmark: run sequentially against an unmodified v0.5.1 tree and this release.
Synthetic 1080x1920 H264, 30fps, 1366x768 viewport, 4 seconds wall time per run.
CDP TaskDuration is page main-thread work, not laptop-wide CPU usage.
"""
import argparse,json,os,shutil,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser();parser.add_argument("--baseline",type=Path);parser.add_argument("--runs",type=int,default=2);args=parser.parse_args()
INSTRUMENT=r'''
window.canvasCounts={filter:0,shadowBlur:0,clearRect:0,drawImage:0};
for(const name of ['filter','shadowBlur']){
 const p=CanvasRenderingContext2D.prototype,d=Object.getOwnPropertyDescriptor(p,name);
 if(d?.set)Object.defineProperty(p,name,{...d,set(v){window.canvasCounts[name]++;return d.set.call(this,v)}});
}
for(const name of ['clearRect','drawImage']){
 const p=CanvasRenderingContext2D.prototype,original=p[name];
 p[name]=function(...args){window.canvasCounts[name]++;return original.apply(this,args)}
}
'''
SETUP=r'''
import json,os,shutil
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.main import app,get,put,folder
c=TestClient(app,base_url="http://localhost:8765")
with patch("backend.main.EXEC.submit"):
 r=c.post("/api/projects",data={"config":json.dumps({"content_mode":"sharing","sharing_title":"Bench"})},files={"video":("clip.mp4",b"demo","video/mp4")})
p=get(r.json()["id"])
p.update(status="approved",stage="review",duration=10.0,cues=[{"start":i,"end":i+1,"text":"Jangan takut mulai sekarang"} for i in range(10)],revision=2,approved_revision=2)
shutil.copy2(os.environ["BENCH_VIDEO"],folder(p["id"])/"prepared.mp4");put(p)
'''
def metrics(session):return {m["name"]:m["value"] for m in session.send("Performance.getMetrics")["metrics"]}
def run(root,video,browser):
 with tempfile.TemporaryDirectory() as td:
  env={**os.environ,"AAS_DATA_DIR":td,"AAS_MODELS_DIR":td,"BENCH_VIDEO":str(video)}
  subprocess.run([sys.executable,"-c",SETUP],cwd=root,env=env,check=True,stdout=subprocess.DEVNULL)
  s=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8765"],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  try:
   for _ in range(100):
    try:urllib.request.urlopen("http://127.0.0.1:8765/api/health",timeout=.5);break
    except Exception:time.sleep(.1)
   else:raise RuntimeError("server not ready")
   results=[]
   for _ in range(args.runs):
    page=browser.new_page(viewport={"width":1366,"height":768})
    page.add_init_script(INSTRUMENT);page.goto("http://127.0.0.1:8765")
    page.get_by_role("button",name="Bench · Sharing",exact=True).click()
    page.get_by_role("button",name="Design",exact=True).click()
    page.get_by_role("button",name="Reels Karaoke",exact=True).click()
    page.get_by_text("All changes saved",exact=True).wait_for()
    page.locator(".studio-gallery").scroll_into_view_if_needed()
    page.locator(".realtime-subtitle canvas").wait_for()
    page.evaluate("document.fonts.ready")
    # Prepare media first, then start playback inside the measured interval.
    page.locator("video").evaluate("(v)=>{v.pause();v.currentTime=0}")
    page.wait_for_function("document.querySelector('video').readyState>=2")
    page.locator("video").evaluate("(v)=>v.pause()")
    session=page.context.new_cdp_session(page);session.send("Performance.enable")
    start=metrics(session)
    data=page.evaluate(r'''async()=>{
     const v=document.querySelector('video'),q=()=>{const a=v.getVideoPlaybackQuality();return [a.totalVideoFrames,a.droppedVideoFrames]};
     for(const key in window.canvasCounts)window.canvasCounts[key]=0;
     const initial=q(),media=v.currentTime,begin=performance.now();let last=begin,intervals=[];
     v.play().catch(()=>{});
     let frame=0;function tick(t){if(t>=last){intervals.push(t-last);last=t}frame=requestAnimationFrame(tick)}
     frame=requestAnimationFrame(tick);await new Promise(resolve=>setTimeout(resolve,4000));cancelAnimationFrame(frame);
     const final=q(),wall=performance.now()-begin;v.pause();intervals.sort((a,b)=>a-b);
     return {wall_ms:Math.round(wall),media_seconds:+(v.currentTime-media).toFixed(3),total_frames:final[0]-initial[0],dropped_frames:final[1]-initial[1],raf_p95_ms:intervals.length?+intervals[Math.floor(intervals.length*.95)].toFixed(2):null,canvas:window.canvasCounts,canvas_size:[document.querySelector('.realtime-subtitle canvas').width,document.querySelector('.realtime-subtitle canvas').height]};
    }''')
    assert data["wall_ms"]>=3800 and data["total_frames"]>0 and data["media_seconds"]>0,data
    end=metrics(session);data["main_thread_task_ms"]=round((end.get("TaskDuration",0)-start.get("TaskDuration",0))*1000,1);data["script_ms"]=round((end.get("ScriptDuration",0)-start.get("ScriptDuration",0))*1000,1)
    page.locator("video").evaluate("(v)=>v.pause()")
    results.append(data);page.close();print(root.name,json.dumps(data),flush=True)
   return results
  finally:s.terminate();s.wait(timeout=10)
with tempfile.TemporaryDirectory() as t:
 video=Path(t)/"bench.mp4"
 subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=1080x1920:r=30:d=10","-c:v","libx264","-preset","ultrafast","-pix_fmt","yuv420p","-threads","2",str(video)],check=True)
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN","/usr/bin/chromium"),args=["--no-sandbox","--disable-dev-shm-usage"])
  print("Chromium",browser.version,flush=True)
  if args.baseline:run(args.baseline.resolve(),video,browser)
  run(ROOT,video,browser);browser.close()
