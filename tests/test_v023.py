"""Full-timeline overlay integration, no FFmpeg encoding on Apply."""
import copy, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from tests.test_visuals import TEMP,CUES,SETTINGS,ff
from fastapi.testclient import TestClient
from backend.main import app,folder,put,now,save_review_files,get
from engine.creative import analyze,build_ass
from engine.visual_templates import PRESETS

class OverlayTests(unittest.TestCase):
    def test_apply_and_reload_all_presets(self):
        pid="overlay-023";f=folder(pid);f.mkdir()
        cues=copy.deepcopy(CUES)
        cues.append({"start":10.2,"end":12.5,"text":"Ini produk sangat praktis","words":[]})
        p={"id":pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":15.0,"cues":cues,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
        put(p);save_review_files(p,original=True)
        srt=(f/"reviewed.srt").read_bytes()
        fixtures={}
        with TestClient(app,base_url="http://localhost:8765") as client, patch("backend.main.binary",side_effect=AssertionError("FFmpeg invoked on apply")):
            base=f"/api/projects/{pid}/visuals"
            for t in PRESETS["subtitle"]+[{"id":"legacy","config":None}]:
                res=client.put(base+"/subtitle",json={"config":t["config"]})
                self.assertEqual(res.status_code,200,res.text)
                result=res.json();overlay=result["subtitle_overlay"]
                self.assertEqual(result["approved_revision"],3);self.assertEqual(result["cues"],cues)
                self.assertEqual(overlay["revision"],3);self.assertEqual(overlay["visual_revision"],result["visual_revision"])
                self.assertIn("0:00:10.",overlay["ass"])
                s={**get(pid)["settings"],"motion":False}
                d=analyze(copy.deepcopy(cues),s["product"],s["problem"],s["framework"],s["style"],15)
                self.assertEqual(overlay["ass"],build_ass(d,s))
                loaded=client.get(base+"/subtitle-overlay")
                self.assertEqual(loaded.json(),overlay)
                self.assertEqual(loaded.headers["cache-control"],"no-store")
                fixtures[t["id"]]=overlay["ass"]
            self.assertEqual(client.put(base+"/subtitle",json={"config":{"font":"bad"}}).status_code,422)
        self.assertEqual((f/"reviewed.srt").read_bytes(),srt)
        self.assertEqual(get(pid)["approved_revision"],3)
        if path:=os.environ.get("AAS_OVERLAY_FIXTURES"):
            Path(path).write_text(json.dumps(fixtures),encoding="utf-8")

if __name__=="__main__":unittest.main()
