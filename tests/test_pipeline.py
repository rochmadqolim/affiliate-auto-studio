"""Integration test: real FFmpeg and optional real local Whisper. No paid APIs."""
import hashlib, json, os, subprocess, tempfile, time, unittest
from pathlib import Path
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1]
TEMP=tempfile.TemporaryDirectory(prefix="affiliate-studio-test-")
os.environ["AAS_DATA_DIR"]=TEMP.name
os.environ["AAS_MODELS_DIR"]=str(ROOT/"models")
os.environ["AAS_FFMPEG_THREADS"]="2"
from backend.main import app, EXEC, OUTPUT, MUSIC, PROJECTS
from engine.video import probe, duration, keep_intervals

def ff(*args):
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y",*map(str,args)],check=True)

def wait(client,pid,timeout=360):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        p=client.get("/api/projects/"+pid).json()
        if p["status"] not in {"queued","processing","rendering"}:
            return p
        time.sleep(.5)
    raise AssertionError("Processing timed out.")

class Pipeline(unittest.TestCase):
    def test_intervals(self):
        self.assertEqual(keep_intervals(5,[(1,3)],.1),[(0.0,1.1),(2.9,5)])
        self.assertEqual(keep_intervals(5,[(0,5)],.1),[(0.,5)])
    def test_end_to_end(self):
        work=Path(TEMP.name)
        video=work/"sample.mp4"
        # Synthetic speech. Flite has English pronunciation; not a benchmark of Indonesian accuracy.
        # Standard sine-wave fallback preserves real media test on Windows builds without flite.
        try:
            ff("-f","lavfi","-i","flite=text=Dulu saya punya masalah. Sekarang pakai produk ini. Cek detail produk.",
               "-af","apad=pad_dur=1.6","-ar","48000",work/"voice.wav")
        except subprocess.CalledProcessError:
            ff("-f","lavfi","-i","sine=frequency=440:duration=5","-af","apad=pad_dur=1.6",work/"voice.wav")
        ff("-f","lavfi","-i","testsrc2=size=360x640:rate=30","-i",work/"voice.wav","-shortest",
           "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",video)
        ff("-f","lavfi","-i","sine=frequency=220:duration=1",MUSIC/"test.wav")
        digest=hashlib.sha256(video.read_bytes()).hexdigest()
        local_model=(ROOT/"models/faster-whisper-tiny/model.bin").exists()
        config={"product":"Parfum","problem":"Aroma tidak awet","framework":"PAS","model":"tiny",
                "style":"Dynamic UGC","music":"test.wav","music_volume":10}
        with TestClient(app,base_url="http://localhost:8765") as c:
            response=c.post("/api/projects",data={"config":json.dumps(config)},files={"video":("sample.mp4",video.read_bytes(),"video/mp4")})
            self.assertEqual(response.status_code,201,response.text)
            pid=response.json()["id"]
            p=wait(c,pid); print("\nPREPARED:",p["status"],p["duration"],p["message"],flush=True)
            self.assertTrue(p["has_preview"],p["message"])
            self.assertLess(p["duration"],duration(video)-.6)
            self.assertEqual(hashlib.sha256((PROJECTS/pid/"original.mp4").read_bytes()).hexdigest(),digest)
            self.assertEqual(c.post("/api/projects/"+pid+"/render",json={"revision":p["revision"]}).status_code,409)
            if local_model:
                self.assertEqual(p["status"],"needs_review",p["message"])
                print("WHISPER:",len(p["cues"]),"cues;",sum(len(cue["words"]) for cue in p["cues"]),"words",flush=True)
                if p["cues"]:
                    self.assertTrue(any(x["words"] for x in p["cues"]))
            # Import reproducible cues to test the entire render workflow regardless of ASR quality.
            srt="1\n00:00:00,100 --> 00:00:01,400\nAroma mudah hilang\n\n2\n00:00:01,500 --> 00:00:02,800\nParfum ini wangi dan praktis\n\n3\n00:00:02,900 --> 00:00:04,000\nCek detail produk\n"
            p=c.post("/api/projects/"+pid+"/import-srt",json={"revision":p["revision"],"text":srt}).json()
            self.assertEqual(p["status"],"needs_review",p)
            original=(PROJECTS/pid/"original.srt").read_bytes()
            p=c.post("/api/projects/"+pid+"/approve",json={"revision":p["revision"]}).json()
            self.assertEqual(p["approved_revision"],p["revision"])
            stale=p["revision"]
            p["cues"][0]["text"]="Aroma parfum cepat hilang"
            p=c.put("/api/projects/"+pid+"/review",json={"revision":stale,"cues":p["cues"]}).json()
            self.assertIsNone(p["approved_revision"])
            self.assertEqual(c.post("/api/projects/"+pid+"/render",json={"revision":p["revision"]}).status_code,409)
            self.assertEqual(c.post("/api/projects/"+pid+"/approve",json={"revision":stale}).status_code,409)
            self.assertEqual((PROJECTS/pid/"original.srt").read_bytes(),original)
            invalid=[{"start":0,"end":2,"text":"first"},{"start":1,"end":2.5,"text":"overlap"}]
            self.assertEqual(c.put("/api/projects/"+pid+"/review",json={"revision":p["revision"],"cues":invalid}).status_code,422)
            p=c.post("/api/projects/"+pid+"/approve",json={"revision":p["revision"]}).json()
            for i in range(2):
                if i==1:
                    response=c.put("/api/projects/"+pid+"/render-config",json={"style":"Cinematic Editorial","caption_mode":"phrase","motion":True,"auto_zoom":True,"music":None,"music_volume":10})
                    self.assertEqual(response.status_code,200,response.text)
                    p=response.json()
                response=c.post("/api/projects/"+pid+"/render",json={"revision":p["revision"]})
                self.assertEqual(response.status_code,202,response.text)
                p=wait(c,pid); print("RENDER",i+1,p["status"],p["message"],flush=True)
                self.assertEqual(p["status"],"rendered",p["message"])
                self.assertEqual(len(p["outputs"]),i+1)
                out=OUTPUT/p["outputs"][-1]["folder"]
                media=probe(out/p["outputs"][-1]["video_filename"])
                v=next(s for s in media["streams"] if s["codec_type"]=="video")
                a=next(s for s in media["streams"] if s["codec_type"]=="audio")
                self.assertEqual((v["width"],v["height"],v["codec_name"],v["r_frame_rate"],a["codec_name"]),(1080,1920,"h264","30/1","aac"))
                self.assertTrue((out/"creative_direction.json").exists())
                self.assertTrue((out/"reviewed.srt").exists())
                self.assertEqual(c.get("/api/projects/"+pid+"/outputs/"+p["outputs"][-1]["id"]+"/video",headers={"Range":"bytes=0-99"}).status_code,206)
                print("OUTPUT:",out.name,media["format"]["duration"],flush=True)
                if os.environ.get("AAS_TEST_ARTIFACT_DIR"):
                    import shutil
                    evidence=Path(os.environ["AAS_TEST_ARTIFACT_DIR"])
                    evidence.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(out/p["outputs"][-1]["video_filename"],evidence/f"render-{i+1}.mp4")
            self.assertNotEqual(p["outputs"][0]["folder"],p["outputs"][1]["folder"])
            self.assertEqual(c.get("/api/projects").json()[0]["id"],pid)
            self.assertEqual(c.get("/api/projects/"+pid+"/subtitles/original").status_code,200)
            self.assertEqual(c.post("/api/projects/"+pid+"/approve",headers={"Origin":"https://example.com"},json={"revision":p["revision"]}).status_code,403)

if __name__=="__main__":
    try:
        unittest.main()
    finally:
        EXEC.shutdown(wait=True)
        TEMP.cleanup()
