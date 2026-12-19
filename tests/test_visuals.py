"""Real FFmpeg/libass, cover, persistent templates and approval invariants."""
import copy, hashlib, os, subprocess, tempfile, unittest, time
from pathlib import Path
from PIL import Image
import numpy as np
from fastapi.testclient import TestClient
from engine.thumbnail import extract_hook, hook_for, generate, rank_frames, compose
from engine.visual_templates import PRESETS, TemplateStore, SubtitleStyle, CoverStyle
from engine.creative import analyze, build_ass, render
from engine.video import probe
from engine.script_guide import guide

TEMP=tempfile.TemporaryDirectory(prefix="aas-visual-test-")
os.environ["AAS_DATA_DIR"]=TEMP.name
from backend.main import app, folder, put, now, save_review_files, get, OUTPUT

CUES=[{"start":0.1,"end":1.8,"text":"Rambut masih terasa berlapis","words":[
    {"start":.1,"end":.4,"text":"Rambut"},{"start":.5,"end":.8,"text":"masih"},
    {"start":.9,"end":1.15,"text":"terasa"},{"start":1.25,"end":1.8,"text":"berlapis"}]}]
SETTINGS={"product":"Shampoo","problem":"Rambut berlapis","framework":"AIDA","style":"Cinematic Editorial",
          "caption_mode":"word","motion":False,"auto_zoom":False,"music":None,"music_volume":10}

def ff(*args):
    return subprocess.check_output(["ffmpeg","-hide_banner","-loglevel","error","-y",*map(str,args)])
def pixels(path,t):
    data=ff("-ss",t,"-i",path,"-frames:v",1,"-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1")
    return np.frombuffer(data,np.uint8).reshape((1920,1080,3))

class VisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(TEMP.name);cls.source=cls.root/"sample.mp4"
        ff("-f","lavfi","-i","color=c=0x24333b:s=1080x1920:r=30:d=2",
           "-f","lavfi","-i","sine=frequency=220:duration=2","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",cls.source)
    def test_hook(self):
        hook='Udah keramas tiap hari, kok rambut masih berasa "berlapis"?'
        for framework,section in (("AIDA","Attention"),("PAS","Problem"),("BAB","Before")):
            self.assertEqual(extract_hook(f"**{framework}**\n**Hook:** {hook}\n\n- **{section}:** Lanjut"),hook)
        self.assertEqual(extract_hook("Hook:\nKalimat pertama\nKalimat kedua\n- CTA: Klik"),"Kalimat pertama Kalimat kedua")
        self.assertEqual(hook_for({"settings":{"reference_script":"Hook: Script","hook_text":"Manual"},"cues":CUES}),"Manual")
        self.assertEqual(hook_for({"settings":{},"cues":CUES}),CUES[0]["text"])
        self.assertEqual(extract_hook("Problem: rambut"),"")
    def test_store(self):
        path=self.root/"isolated.json";store=TemplateStore(path)
        config=PRESETS["cover"][0]["config"]
        saved=store.change("cover","save",name="My cover",config=config)
        tid=saved["templates"][-1]["id"]
        store.change("cover","default",tid)
        reopened=TemplateStore(path)
        self.assertEqual(reopened.default("cover"),config)
        self.assertIsNone(reopened.default("subtitle"))
        self.assertEqual(reopened.change("cover","duplicate",tid,"Copy")["templates"][-1]["config"],config)
        reopened.change("cover","delete",tid)
        self.assertEqual(reopened.list("cover")["default"],PRESETS["cover"][0]["id"])
        with self.assertRaises(ValueError):reopened.change("cover","save",name="Invalid",config={**config,"hook":"must not persist"})
        with self.assertRaises(ValueError):SubtitleStyle(x=1000)
    def test_cover(self):
        ranked=rank_frames(self.source,CUES)
        self.assertGreater(len(ranked),1)
        self.assertTrue(0<=ranked[0]["time"]<2)
        for template in PRESETS["cover"]:
            dest=self.root/(template["id"]+".jpg")
            m=generate(self.source,CUES,'Udah keramas tiap hari, kok rambut masih berasa "berlapis"?',template["config"],dest,ranked=ranked)
            with Image.open(dest) as im:self.assertEqual(im.size,(1080,1920))
            self.assertIn("berlapis",m["keywords"])
        dest=self.root/"regenerated.jpg"
        m=generate(self.source,CUES,"Rambut masih berlapis",PRESETS["cover"][0]["config"],dest,1,ranked=ranked)
        self.assertEqual(m["index"],1)
        self.assertNotEqual(m["time"],ranked[0]["time"])
    def test_all_subtitle_presets(self):
        original=copy.deepcopy(CUES)
        for t in PRESETS["subtitle"]:
            with self.subTest(preset=t["name"]):
                s={**SETTINGS,"subtitle_visual":t["config"]}
                d=analyze(copy.deepcopy(CUES),"Shampoo","Rambut berlapis","AIDA",s["style"],2)
                ass=build_ass(d,s)
                self.assertIn("Style: Visual,",ass)
                self.assertIn(",Visual,",ass)
                final=render(self.source,self.root/t["id"],d,s,2,None,None)
                v=next(x for x in probe(final)["streams"] if x["codec_type"]=="video")
                self.assertEqual((v["width"],v["height"],v["codec_name"]),(1080,1920,"h264"))
                a=pixels(final,.66); ref=pixels(self.source,.66)
                mask=np.max(np.abs(a.astype(int)-ref.astype(int)),axis=2)>45
                ys,xs=np.where(mask)
                self.assertGreater(len(xs),100)
                self.assertGreater(xs.min(),10);self.assertLess(xs.max(),1070)
                self.assertGreater(ys.min(),10);self.assertLess(ys.max(),1910)
                self.assertEqual(CUES,original)
                print(t["name"],"render OK, pixels",len(xs),flush=True)
    def test_api_approval_and_preview(self):
        pid="visual-api"; f=folder(pid);f.mkdir()
        (f/"prepared.mp4").write_bytes(self.source.read_bytes())
        p={"id":pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4",
           "status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":2.0,
           "cues":copy.deepcopy(CUES),"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
        put(p);save_review_files(p,original=True)
        before=(f/"reviewed.srt").read_bytes()
        with TestClient(app,base_url="http://localhost:8765") as client:
            base=f"/api/projects/{pid}/visuals"
            cfg=PRESETS["subtitle"][1]["config"]
            r=client.put(base+"/subtitle",json={"config":cfg})
            self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["approved_revision"],3)
            self.assertEqual(r.json()["cues"],CUES)
            r=client.post(base+"/subtitle-preview",json={"config":cfg,"time":.1})
            self.assertEqual(r.status_code,200,r.text[:300] if r.status_code!=200 else "")
            self.assertIn("video/mp4",r.headers["content-type"])
            preview=self.root/"preview.mp4";preview.write_bytes(r.content)
            self.assertEqual(next(v for v in probe(preview)["streams"] if v["codec_type"]=="video")["height"],640)
            cov={"config":PRESETS["cover"][0]["config"],"hook":"Manual hook","index":0}
            r=client.post(base+"/cover-preview",json=cov);self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(client.get(base+"/cover-preview").status_code,200)
            r=client.put(base+"/cover",json=cov);self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["approved_revision"],3)
            self.assertEqual(r.json()["cover_hook"],"Manual hook")
            previous=None
            for attempt in range(2):
                r=client.post(f"/api/projects/{pid}/render",json={"revision":3})
                self.assertEqual(r.status_code,202,r.text)
                for _ in range(300):
                    result=client.get(f"/api/projects/{pid}").json()
                    if result["status"] not in ("queued","rendering","processing"):break
                    time.sleep(.2)
                self.assertEqual(result["status"],"rendered",result["message"])
                self.assertEqual(result["approved_revision"],3)
                output=result["outputs"][-1]
                self.assertTrue(output["has_cover"],output)
                out=OUTPUT/output["folder"]
                self.assertTrue((out/output["video_filename"]).exists())
                self.assertEqual((out/output["cover_filename"]).read_bytes(),(f/"cover_preview.jpg").read_bytes())
                self.assertEqual(client.get(f"/api/projects/{pid}/outputs/{output['id']}/cover").status_code,200)
                if previous:
                    self.assertNotEqual(out,previous[0])
                    self.assertEqual(hashlib.sha256(previous[2].read_bytes()).digest(),previous[1])
                previous=(out,hashlib.sha256((out/output["video_filename"]).read_bytes()).digest(),out/output["video_filename"])
        self.assertEqual((f/"reviewed.srt").read_bytes(),before)
        self.assertEqual(get(pid)["cues"],CUES)
    def test_guide_regression(self):
        cues=copy.deepcopy(CUES);self.assertEqual(guide(cues,"Hook: Rambut masih terasa berlapis"),cues)

if __name__=="__main__":unittest.main()
