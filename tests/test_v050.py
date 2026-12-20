"""Sharing Mode: isolated API, chronological subtitles, cuts and real FFmpeg."""
import copy, json, tempfile, unittest, sys, types
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.test_visuals import ff
from backend.main import app, get, put, folder, render_job, subtitle_overlay_data, OUTPUT
from engine import sharing
from engine.smart_cut import plan_cuts
from engine.video import probe, duration
from engine.output_naming import output_stem

CUES=[
 {"start":.1,"end":1.4,"text":"Aku ingin belajar bicara"},
 {"start":1.55,"end":2.8,"text":"Jangan takut salah"},
 {"start":3.0,"end":4.3,"text":"Selanjutnya kita latihan"},
 {"start":4.5,"end":5.8,"text":"Hari ini aku mencoba lagi"},
]
class SharingTests(unittest.TestCase):
 def setUp(self):
    self.client=TestClient(app,base_url="http://localhost:8765")
 def create(self,config):
    with patch("backend.main.EXEC.submit"):
      return self.client.post("/api/projects",data={"config":json.dumps(config)},files={"video":("Latihan.mp4",b"test","video/mp4")})
 def prepared(self,p):
    pid=p["id"]; p=get(pid);p.update(status="approved",stage="review",duration=6.,cues=copy.deepcopy(CUES),revision=2,approved_revision=2)
    (folder(pid)/"prepared.mp4").write_bytes(b"mock")
    put(p);return p
 def test_api_mode_isolation(self):
    self.assertEqual(self.create({}).status_code,422)
    self.assertEqual(self.create({"content_mode":"bad"}).status_code,422)
    self.assertEqual(self.create({"content_mode":"sharing","sharing_profile":"unknown"}).status_code,422)
    r=self.create({"content_mode":"sharing"})
    self.assertEqual(r.status_code,201,r.text)
    p=self.prepared(r.json()); s=p["settings"]
    self.assertEqual(s["product"],"Latihan");self.assertEqual(s["framework"],"Sharing")
    self.assertEqual(s["problem"],""); self.assertEqual(s["cut_mode"],"natural")
    self.assertTrue(s["remove_silence"] and s["normalize_audio"] and s["unmirror"])
    self.assertIn("_Sharing_",output_stem(s))
    pid=p["id"]
    self.assertNotIn("opening_hook",self.client.get(f"/api/projects/{pid}").json())
    self.assertEqual(self.client.put(f"/api/projects/{pid}/opening-hook",json={"revision":2,"cue_index":0}).status_code,409)
    self.assertEqual(self.client.put(f"/api/projects/{pid}/render-profile",json={"revision":2,"profile":"clean"}).status_code,409)
    r=self.client.put(f"/api/projects/{pid}/sharing-profile",json={"revision":2,"profile":"dynamic_pop"})
    self.assertEqual(r.status_code,200,r.text)
    after=get(pid)
    self.assertEqual(after["approved_revision"],2);self.assertEqual(after["cues"],CUES)
    self.assertEqual(after["settings"]["cut_mode"],"natural");self.assertEqual(after["visual_revision"],1)
    self.assertIn("Style: Studio,",subtitle_overlay_data(after)["ass"])
    self.assertEqual(after["settings"]["subtitle_studio"]["preset_id"],"minimal-dark")
    a=self.prepared(self.create({"product":"P","problem":"Q","framework":"PAS"}).json())
    self.assertEqual(self.client.put(f"/api/projects/{a['id']}/sharing-profile",json={"revision":2,"profile":"dynamic_pop"}).status_code,409)
    self.assertEqual(get(a["id"])["settings"]["framework"],"PAS")
 def test_direction_and_safe_silence(self):
    original=copy.deepcopy(CUES)
    d=sharing.analyze(CUES,{"sharing_profile":"dynamic_pop"},6.)
    self.assertEqual(CUES,original)
    self.assertEqual([c["text"] for c in d["captions"]],[c["text"] for c in CUES])
    self.assertEqual(d["opening_hook"]["added_seconds"],0)
    ass=sharing.build_ass(d,{})
    self.assertNotIn("Cek detail produk",ass); self.assertIn("SharingHeadline",ass)
    self.assertIn("SharingNormal",ass)
    kept,outcome=plan_cuts(10.,[(.3,2.),(5.,9.8)],[(2.1,4.9)],"natural")
    self.assertEqual(outcome,"applied")
    self.assertTrue(any(a<=.3 and b>=2. for a,b in kept));self.assertTrue(any(a<=5. and b>=9.8 for a,b in kept))
    self.assertEqual(plan_cuts(10.,[],[(0,10)],"natural")[0],[(0.,10.)])
 def test_real_render_three_profiles(self):
    with tempfile.TemporaryDirectory() as temp:
      base=Path(temp); prepared=base/"prepared.mp4"
      ff("-f","lavfi","-i","testsrc2=size=1080x1920:rate=30:duration=6",
         "-f","lavfi","-i","sine=frequency=440:duration=6","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",prepared)
      for profile in sharing.PROFILES:
        with self.subTest(profile=profile):
          settings={"sharing_profile":profile,"content_mode":"sharing","music_volume":10}
          direction=sharing.analyze(CUES,settings,6.)
          # Force a chapter beat for all engine paths; verify actual enabled
          # temporal filters with FFmpeg, not merely filter string generation.
          direction["events"]=[{"start":.1,"end":1.4,"role":"opening","score":4},{"start":3.,"end":4.3,"role":"chapter","score":3}]
          # Dynamic pop second chapter exercises blur in a separate unit test.
          out=base/profile
          final=sharing.render(prepared,out,direction,settings,6.,None,lambda *_:None)
          streams=probe(final)["streams"];video=next(s for s in streams if s["codec_type"]=="video")
          self.assertEqual((video["width"],video["height"],video["r_frame_rate"]),(1080,1920,"30/1"))
          self.assertTrue(any(s["codec_type"]=="audio" for s in streams))
          self.assertAlmostEqual(duration(final),6.,delta=.105)
          meta=json.loads((out/"creative_direction.json").read_text())
          self.assertEqual(meta["opening_hook"]["added_seconds"],0)
          self.assertEqual(meta["profile"],profile)
          self.assertEqual([c["text"] for c in meta["captions"]],[c["text"] for c in CUES])
 def test_render_job_and_no_publishing(self):
    p=self.create({"content_mode":"sharing","sharing_title":"Latihan Bicara","cut_mode":"off"}).json()
    pid=p["id"];prepared=folder(pid)/"prepared.mp4"
    ff("-f","lavfi","-i","color=c=0x394d65:s=1080x1920:r=30:d=2",
       "-f","lavfi","-i","sine=frequency=330:duration=2","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",prepared)
    p=get(pid);p.update(status="approved",stage="review",duration=2.,cues=[{"start":.1,"end":1.8,"text":"Aku mau lebih percaya diri"}],revision=1,approved_revision=1);put(p)
    render_job(pid)
    after=get(pid)
    self.assertEqual(after["status"],"rendered",after.get("error"))
    self.assertNotIn("publishing",after)
    self.assertEqual(len(after["outputs"]),1)
    record=after["outputs"][0]
    self.assertIn("_Sharing_",record["folder"])
    self.assertEqual(record["sharing_profile"],"cinematic_editorial")
    final=OUTPUT/record["folder"]/record["video_filename"]
    self.assertTrue(final.is_file())
    self.assertAlmostEqual(duration(final),2.,delta=.105)
    self.assertEqual(self.client.post(f"/api/projects/{pid}/publishing/ensure").status_code,409)
 def test_face_aware_cache_and_safe_fallback(self):
    with tempfile.TemporaryDirectory() as temp:
      prepared=Path(temp)/"prepared.mp4";prepared.write_bytes(b"test")
      settings={"sharing_profile":"cinematic_editorial"}
      d=sharing.analyze(CUES,settings,6.)
      with patch("engine.sharing.grade_correction",return_value={"brightness":0.}):
        with patch.dict(sys.modules,{"cv2":None}):
          missing=sharing.plan(prepared,d,settings)
          self.assertEqual(missing["face_detector"],"unavailable")
          self.assertTrue(all(e["zoom"]<=.05 for e in missing["zoom_events"]))
        def detect(path,times,model_dir):
          return {t:[(.40,.32,.20,.25)] for t in times},"haar"
        with patch.dict(sys.modules,{"cv2":types.SimpleNamespace(__version__="mock")}):
          with patch("engine.sharing._detect",side_effect=detect) as mocked:
            first=sharing.plan(prepared,d,settings)
            second=sharing.plan(prepared,d,settings)
            mocked.assert_called_once()
            self.assertEqual(first,second)
            self.assertTrue(all(e["framing"]=="face_aware" for e in first["zoom_events"]))
          (prepared.parent/"sharing_faces.json").unlink()
          def multiple(path,times,model_dir):return {t:[(.1,.2,.2,.2),(.6,.2,.2,.2)] for t in times},"haar"
          with patch("engine.sharing._detect",side_effect=multiple):
            result=sharing.plan(prepared,d,settings)
            self.assertTrue(all(e["zoom"]==0 for e in result["zoom_events"]))
 def test_transition_limit_and_fallback(self):
    d={"profile":"dynamic_pop","duration":60.,"events":[{"start":t,"role":"chapter"} for t in (2,4,12,22,34,46)]}
    result=sharing.transitions(d,[3,3.2,18],{})
    effects=[e for e in result if e["kind"]!="jump_cut"]
    self.assertLessEqual(len(effects),4)
    self.assertIn("soft_motion_blur",[e["kind"] for e in effects])
    self.assertGreaterEqual(min(b["time"]-a["time"] for a,b in zip(effects,effects[1:])),9)
