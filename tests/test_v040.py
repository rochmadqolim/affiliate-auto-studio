"""Unified profile, output naming, legacy output access and safe paths."""
import hashlib,uuid,copy,re,unittest
from datetime import datetime
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.test_visuals import SETTINGS,CUES
from backend.main import app,folder,put,get,now,OUTPUT,reserve_output,render_job
from engine.output_naming import output_stem

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.pid="workspace-"+uuid.uuid4().hex
        self.f=folder(self.pid);self.f.mkdir()
        (self.f/"prepared.mp4").write_bytes(b"prepared")
        self.settings={**SETTINGS,"product":"Shampoo / Anti: Lepek","framework":"PAS","cut_mode":"natural",
                       "warm_grade":False,"color_treatment":"natural","noise_reduction":True,"music_volume":21}
        put({"id":self.pid,"created_at":now(),"settings":self.settings,"original_name":"example.mp4","original_file":"original.mp4",
             "status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":4.,
             "cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
        self.c=TestClient(app,base_url="http://localhost:8765")
        self.url="/api/projects/"+self.pid
    def test_profile_render_only_stale_busy_legacy(self):
        before=get(self.pid)
        r=self.c.put(self.url+"/render-profile",json={"revision":3,"profile":"dynamic"})
        self.assertEqual(r.status_code,200,r.text)
        after=r.json()
        for k,v in before["settings"].items():
            if k not in {"style","motion","auto_zoom","color_treatment"}:self.assertEqual(after["settings"][k],v,k)
        self.assertEqual(after["settings"]["style"],"Dynamic UGC")
        self.assertEqual(after["settings"]["color_treatment"],"vibrant")
        self.assertEqual(after["approved_revision"],3)
        self.assertEqual(after["cues"],CUES)
        self.assertEqual((self.f/"prepared.mp4").read_bytes(),b"prepared")
        self.assertEqual(self.c.put(self.url+"/render-profile",json={"revision":2,"profile":"clean"}).status_code,409)
        self.assertEqual(self.c.put(self.url+"/render-profile",json={"revision":3,"profile":"bad"}).status_code,422)
        p=get(self.pid);p["settings"]["warm_grade"]=True;p["status"]="rendering";put(p)
        self.assertEqual(self.c.put(self.url+"/render-profile",json={"revision":3,"profile":"clean"}).status_code,409)
        p["status"]="approved";put(p)
        r=self.c.put(self.url+"/render-profile",json={"revision":3,"profile":"clean"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["settings"]["color_treatment"],"vibrant") # stored request unchanged; baked warm stays effective
        self.assertTrue(r.json()["smart_color"]["locked"])
        self.assertEqual(r.json()["smart_color"]["effective"],"natural")
        self.assertEqual(r.json()["smart_color"]["prepared_color"],"legacy_warm")
    def test_names_collision_and_actual_output(self):
        self.assertEqual(output_stem(self.settings,datetime(2026,12,20,1,2,3)),"Shampoo_Anti_Lepek_PAS_20261220_010203")
        self.assertEqual(output_stem({"product":"../:*","framework":"BAD"},datetime(2026,12,20)),"Produk_AIDA_20261220_000000")
        with patch("backend.main.output_stem",return_value="Sample_PAS_20261220_010203"):
            a=reserve_output(get(self.pid));b=reserve_output(get(self.pid))
        self.assertEqual(b.name,a.name+"_02")
        def fake_render(prepared,out,*args):
            path=out/"final.mp4";path.write_bytes(b"final-video");return path
        def fake_cover(*args):
            args[4].write_bytes(b"thumbnail");return {}
        with patch("backend.main.render",side_effect=fake_render),patch("backend.main.generate",side_effect=fake_cover),patch("backend.main.ranked_for",return_value=[]):
            render_job(self.pid)
        p=get(self.pid)
        self.assertEqual(p["status"],"rendered",p["error"])
        o=p["outputs"][-1];out=OUTPUT/o["folder"]
        self.assertRegex(out.name,r"^Shampoo_Anti_Lepek_PAS_\d{8}_\d{6}(?:_\d+)?$")
        self.assertEqual(o["video_filename"],out.name+".mp4")
        self.assertEqual(o["cover_filename"],out.name+"_thumbnail.jpg")
        self.assertEqual((out/o["video_filename"]).read_bytes(),b"final-video")
        self.assertEqual((out/o["cover_filename"]).read_bytes(),b"thumbnail")
        self.assertFalse((out/"final.mp4").exists())
        url=self.url+"/outputs/"+o["id"]
        self.assertIn(o["video_filename"],self.c.get(url+"/download").headers["content-disposition"])
        self.assertIn(o["cover_filename"],self.c.get(url+"/cover").headers["content-disposition"])
        self.assertEqual(self.c.get(url+"/video",headers={"Range":"bytes=0-3"}).status_code,206)
    def test_legacy_paths_and_guard(self):
        legacy=OUTPUT/("legacy-"+uuid.uuid4().hex);legacy.mkdir()
        (legacy/"final.mp4").write_bytes(b"legacy video");(legacy/"cover.jpg").write_bytes(b"legacy cover")
        p=get(self.pid);p["outputs"]=[{"id":"legacy","folder":legacy.name,"has_cover":True}];put(p)
        url=self.url+"/outputs/legacy"
        self.assertEqual(self.c.get(url+"/download").content,b"legacy video")
        self.assertEqual(self.c.get(url+"/cover").content,b"legacy cover")
        p["outputs"][0]["video_filename"]="../final.mp4";put(p)
        self.assertEqual(self.c.get(url+"/video").status_code,409)
        p["outputs"][0].pop("video_filename");p["outputs"][0]["folder"]="../output";put(p)
        self.assertEqual(self.c.get(url+"/download").status_code,409)
