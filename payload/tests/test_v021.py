"""Logging retention and actual apply/preview/render integration regressions."""
import unittest, tempfile, logging, copy, hashlib
from datetime import date,timedelta
from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
from tests.test_visuals import TEMP,CUES,SETTINGS,ff
from backend.main import app,folder,put,now,save_review_files,get
from backend.daily_logging import DailyHandler
from engine.visual_templates import PRESETS,CoverStyle,TemplateStore
from engine.thumbnail import compose
from engine.creative import analyze,render
from PIL import Image

class DailyTests(unittest.TestCase):
    def test_rotation_retention(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); today=[date(2026,12,19)]
            for days in (0,6,7,8):
                (root/f"{today[0]-timedelta(days=days)}.log").write_text("historic")
            (root/"ffmpeg.log").write_text("preserve")
            h=DailyHandler(root,lambda:today[0])
            logger=logging.Logger("test-retention")
            logger.addHandler(h)
            logger.info("one")
            self.assertFalse((root/"2026-12-12.log").exists())
            self.assertTrue((root/"2026-12-13.log").exists())
            today[0]+=timedelta(days=1)
            logger.warning("two")
            h.close()
            self.assertFalse((root/"2026-12-13.log").exists())
            self.assertIn("one",(root/"2026-12-19.log").read_text())
            self.assertIn("two",(root/"2026-12-20.log").read_text())
            self.assertTrue((root/"ffmpeg.log").exists())
    def test_legacy_and_composition(self):
        legacy=CoverStyle.model_validate({"size":90})
        self.assertEqual(legacy.layout,"legacy")
        # Hold all text styling constant: layout itself must change pixels.
        img=Image.new("RGB",(1080,1920),"#637681")
        seen=set()
        for t in PRESETS["cover"]:
            layout=t["config"]["layout"]
            out,meta=compose(img,"Produk praktis",{"layout":layout},{"top":1,"middle":2,"bottom":0})
            self.assertEqual(meta["layout"],layout)
            seen.add(hashlib.sha256(out.tobytes()).digest())
        self.assertEqual(len(seen),len(PRESETS["cover"]))

class AppliedTests(unittest.TestCase):
    def test_applied_revisions_and_pixels(self):
        root=Path(TEMP.name);pid="applied-021";f=folder(pid);f.mkdir()
        source=f/"prepared.mp4"
        ff("-f","lavfi","-i","color=c=0x24333b:s=1080x1920:r=30:d=2","-f","lavfi","-i","sine=frequency=220:duration=2","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",source)
        p={"id":pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":2.0,"cues":copy.deepcopy(CUES),"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
        put(p);save_review_files(p,original=True)
        before=(f/"reviewed.srt").read_bytes()
        previews=[]
        def frame(path,at):
            return np.frombuffer(ff("-ss",at,"-i",path,"-vf","scale=360:640","-frames:v",1,"-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1"),np.uint8).astype(float)
        with TestClient(app,base_url="http://localhost:8765") as client:
            base=f"/api/projects/{pid}/visuals"
            for i in (0,7):
                cfg=PRESETS["subtitle"][i]["config"]
                result=client.put(base+"/subtitle",json={"config":cfg}).json()
                rev=result["visual_revision"]
                self.assertEqual(result["approved_revision"],3)
                self.assertEqual(client.post(base+"/subtitle-preview",json={"applied":True,"visual_revision":rev-1}).status_code,409)
                # Deliberately send conflicting draft config: persisted configuration wins.
                r=client.post(base+"/subtitle-preview",json={"applied":True,"visual_revision":rev,"config":PRESETS["subtitle"][1]["config"],"time":0})
                self.assertEqual(r.status_code,200)
                self.assertEqual(r.headers["cache-control"],"no-store")
                dest=root/f"actual-{i}.mp4";dest.write_bytes(r.content)
                previews.append(frame(dest,.65))
                settings=get(pid)["settings"]
                direction=analyze(copy.deepcopy(CUES),"Shampoo","Rambut berlapis","AIDA",settings["style"],2)
                final=render(source,root/f"match-{i}",direction,settings,2,None,None)
                self.assertLess(np.abs(frame(final,.65)-previews[-1]).mean(),5)
            self.assertGreater(np.abs(previews[0]-previews[1]).mean(),.25)
        self.assertEqual((f/"reviewed.srt").read_bytes(),before)
        self.assertEqual(get(pid)["approved_revision"],3)

if __name__=="__main__":unittest.main()
