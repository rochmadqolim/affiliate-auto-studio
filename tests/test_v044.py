"""Minimal Workspace: preserve the 0.4.3 request contract and render-only profile."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.test_visuals import CUES
from backend.main import app, get, put, folder, Settings
from engine.thumbnail import hook_for

class MinimalWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app,base_url="http://localhost:8765")

    def test_new_project_preserves_preprocessing_defaults_and_advanced(self):
        for mode,framework in [('off','AIDA'),('natural','PAS'),('dynamic','BAB')]:
            with self.subTest(mode=mode):
                config=dict(product="Shampoo",problem="Rambut lepek",framework=framework,
                    cut_mode=mode,remove_silence=mode!='off',unmirror=False,normalize_audio=False,
                    model="small-id",vocabulary="Brand test",reference_script="Hook: Rambut lepek?")
                with patch("backend.main.EXEC.submit") as submit:
                    r=self.client.post("/api/projects",data={"config":json.dumps(config)},
                                       files={"video":("clip.mp4",b"source-test","video/mp4")})
                self.assertEqual(r.status_code,201,r.text)
                p=r.json();pid=p["id"];s=p["settings"]
                submit.assert_called_once()
                self.assertEqual(s["style"],"Cinematic Editorial")
                self.assertEqual(s["color_treatment"],"natural")
                self.assertTrue(s["motion"] and s["auto_zoom"])
                self.assertEqual(s["music_volume"],10);self.assertIsNone(s["music"])
                self.assertEqual(s["hook_text"],"")
                for k,v in config.items():self.assertEqual(s[k],v,k)
                self.assertEqual((folder(pid)/"original.mp4").read_bytes(),b"source-test")
                self.assertEqual(hook_for(p),"Rambut lepek?")
                old=get(pid);old.update(status="approved",stage="review",duration=2.0,cues=CUES,
                    revision=3,approved_revision=3)
                (folder(pid)/"prepared.mp4").write_bytes(b"prepared-test");put(old)
                before=get(pid)
                r=self.client.put(f"/api/projects/{pid}/render-profile",json={"revision":3,"profile":"dynamic"})
                self.assertEqual(r.status_code,200,r.text)
                after=get(pid)
                for k,v in before["settings"].items():
                    if k not in ("style","motion","auto_zoom","color_treatment"):self.assertEqual(after["settings"][k],v,k)
                self.assertEqual(after["approved_revision"],3)
                self.assertEqual(after["cues"],CUES)
                self.assertEqual((folder(pid)/"prepared.mp4").read_bytes(),b"prepared-test")

    def test_defaults_and_legacy_hook(self):
        s=Settings(product="P",problem="Q").model_dump()
        self.assertTrue(s["unmirror"] and s["normalize_audio"])
        self.assertEqual(s["model"],"small-id")
        p={"settings":{**s,"hook_text":"Hook lama","reference_script":"Hook: Naskah"},"cues":CUES}
        self.assertEqual(hook_for(p),"Hook lama")
        p["settings"]["hook_text"]=""
        self.assertEqual(hook_for(p),"Naskah")
        p["settings"]["reference_script"]=""
        self.assertEqual(hook_for(p),CUES[0]["text"])

    def test_version(self):
        expected=json.loads((Path(__file__).resolve().parents[1]/"release.json").read_text(encoding="utf-8"))["tag"][1:]
        self.assertEqual(self.client.get("/api/health").json()["version"],expected)
