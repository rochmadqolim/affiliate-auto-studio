"""Three-choice subtitle catalog, new-project defaults, legacy safety."""
import copy
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.test_visuals import TEMP,CUES,SETTINGS
from backend.main import app,folder,get,now,put,save_review_files
from engine.visual_templates import ACTIVE_SUBTITLE_IDS, ACTIVE_SUBTITLE_PRESETS, PRESETS, TemplateStore
from engine.creative import analyze,build_ass

NAMES=["Karaoke Highlight","Active Word Box","Solid Banner"]

class SubtitleSimplifiedTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app,base_url="http://localhost:8765")
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store=TemplateStore(Path(self.temp.name)/"visual_templates.json")
        self.legacy=next(t for t in PRESETS["subtitle"] if t["id"]=="split-typography")

    def test_catalog_and_old_defaults_preserve_file(self):
        self.store.change("subtitle","default",self.legacy["id"])
        custom=self.store.change("subtitle","save",name="Old custom",config=self.legacy["config"])["templates"][-1]
        self.store.change("subtitle","default",custom["id"])
        before=self.store.path.read_bytes()
        with patch("backend.main.TEMPLATES",self.store):
            data=self.client.get("/api/templates/subtitle").json()
            self.assertEqual([t["name"] for t in data["templates"]],NAMES)
            self.assertEqual([t["id"] for t in data["templates"]],list(ACTIVE_SUBTITLE_IDS))
            self.assertEqual(data["default"],"karaoke-highlight")
            self.assertEqual(self.store.active_subtitle_default(),ACTIVE_SUBTITLE_PRESETS[0]["config"])
            self.assertEqual(len(self.client.get("/api/templates/cover").json()["templates"]),len(PRESETS["cover"]))
        self.assertEqual(self.store.path.read_bytes(),before)
        self.assertEqual(self.store.default("subtitle"),custom["config"])
        self.assertEqual(len(self.store.list("subtitle")["templates"]),len(PRESETS["subtitle"])+1)

    def test_new_projects_get_active_default(self):
        # No processing, no Whisper download: verify creation settings only.
        with patch("backend.main.TEMPLATES",self.store), patch("backend.main.EXEC.submit"):
            r=self.client.post("/api/projects",data={"config":json.dumps(SETTINGS)},files={"video":("sample.mp4",b"fixture","video/mp4")})
            self.assertEqual(r.status_code,201,r.text)
            self.assertEqual(get(r.json()["id"])["settings"]["subtitle_visual"],ACTIVE_SUBTITLE_PRESETS[0]["config"])
            self.store.change("subtitle","default","solid-banner")
            r=self.client.post("/api/projects",data={"config":json.dumps(SETTINGS)},files={"video":("sample.mp4",b"fixture","video/mp4")})
            self.assertEqual(r.status_code,201,r.text)
            self.assertEqual(get(r.json()["id"])["settings"]["subtitle_visual"],ACTIVE_SUBTITLE_PRESETS[2]["config"])

    def test_old_subtitle_preserved_until_explicit_apply(self):
        pid="subtitle-031-"+uuid.uuid4().hex;f=folder(pid);f.mkdir()
        cues=copy.deepcopy(CUES)+[{"start":10.2,"end":12.5,"text":"Kalimat berikutnya","words":[]}]
        settings={**SETTINGS,"subtitle_visual":copy.deepcopy(self.legacy["config"])}
        put({"id":pid,"created_at":now(),"settings":settings,"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":15.0,"cues":cues,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
        save_review_files(get(pid),original=True)
        before=get(pid);srt=(f/"reviewed.srt").read_bytes()
        base=f"/api/projects/{pid}/visuals"
        overlay=self.client.get(base+"/subtitle-overlay").json()
        self.assertIn("0:00:10.",overlay["ass"])
        self.assertEqual(self.client.get(base).json()["subtitle"],self.legacy["config"])
        self.assertEqual([o["name"] for o in self.client.get("/api/templates/subtitle").json()["templates"]],NAMES)
        self.assertEqual(get(pid),before)
        self.assertEqual(self.client.get(base+"/subtitle-overlay").json(),overlay)
        with patch("backend.main.binary",side_effect=AssertionError("FFmpeg invoked on Apply")):
            for preset in ACTIVE_SUBTITLE_PRESETS:
                res=self.client.put(base+"/subtitle",json={"config":preset["config"]})
                self.assertEqual(res.status_code,200,res.text)
                result=res.json()
                self.assertEqual(result["approved_revision"],3)
                self.assertEqual(result["cues"],cues)
                current=get(pid)
                self.assertEqual(current["settings"]["subtitle_visual"],preset["config"])
                d=analyze(copy.deepcopy(cues),settings["product"],settings["problem"],settings["framework"],settings["style"],15)
                self.assertEqual(result["subtitle_overlay"]["ass"],build_ass(d,{**current["settings"],"motion":False}))
                self.assertIn("0:00:10.",result["subtitle_overlay"]["ass"])
                self.assertEqual(self.client.get(base+"/subtitle-overlay").json(),result["subtitle_overlay"])
        self.assertEqual((f/"reviewed.srt").read_bytes(),srt)

    def test_existing_legacy_null_is_not_migrated(self):
        pid="legacy-031-"+uuid.uuid4().hex;folder(pid).mkdir()
        put({"id":pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":4.0,"cues":copy.deepcopy(CUES),"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
        self.assertIsNone(self.client.get(f"/api/projects/{pid}/visuals").json()["subtitle"])
        self.assertNotIn("subtitle_visual",get(pid)["settings"])

if __name__=="__main__":unittest.main()
