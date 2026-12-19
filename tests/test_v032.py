"""Smart Auto Cut profiles, safety gates, actual FFmpeg and API regression."""
import copy,hashlib,json,importlib.util,subprocess,tempfile,unittest,uuid
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.test_visuals import CUES,SETTINGS,ff,TEMP
from backend.main import app,folder,get,put,now,process_job,save_review_files
from engine.smart_cut import choose_intervals,plan_cuts
from engine.video import prepare,duration

class SmartCutTests(unittest.TestCase):
    def test_modes_preserve_speech_and_unsafe_audio(self):
        speech=[(0.5,2),(4,5),(5.9,7)]
        quiet=[(2,4),(5,5.9)]
        normal,reason=plan_cuts(8,speech,quiet,"natural")
        dynamic,reason2=plan_cuts(8,speech,quiet,"dynamic")
        self.assertEqual((reason,reason2),("applied","applied"))
        self.assertGreater(sum(b-a for a,b in normal),sum(b-a for a,b in dynamic))
        self.assertTrue(all(any(a<=x and b>=y for a,b in dynamic) for x,y in speech))
        self.assertEqual(plan_cuts(8,speech,[],"dynamic"), ([(0.,8)],"no_safe_gaps"))
        self.assertEqual(plan_cuts(8,speech,[(.7,1.8)],"dynamic"), ([(0.,8)],"no_safe_gaps"))
        self.assertEqual(plan_cuts(8,[],[(0,8)],"dynamic"), ([(0.,8)],"no_speech"))
        self.assertEqual(plan_cuts(20,[(0,.3)],[(.3,20)],"dynamic"), ([(0.,20)],"safety_limit"))

    def test_off_bypasses_detection_and_failed_analysis_safe(self):
        with patch("engine.video.detect_silences",side_effect=AssertionError("unexpected decode")):
            self.assertEqual(choose_intervals(Path("never"),8,{"cut_mode":"off"}), ([(0.,8)],{"mode":"off","outcome":"disabled"}))
        with patch("engine.video.detect_silences",return_value=[(2,4)]),patch("engine.smart_cut.detect_speech",side_effect=ImportError("missing VAD")):
            self.assertEqual(choose_intervals(Path("never"),8,{"cut_mode":"natural"}), ([(0.,8)],{"mode":"natural","outcome":"analysis_unavailable"}))
        with patch("engine.video.detect_silences",return_value=[(2,4)]) as old:
            spans,meta=choose_intervals(Path("never"),8,{"remove_silence":True,"silence_db":-35,"silence_min":.55})
            old.assert_called_once_with(Path("never"),8,-35,.55)
            self.assertEqual(spans,[(0,2.12),(3.88,8)])
            self.assertEqual(meta["mode"],"legacy")

    def test_create_modes_and_legacy_api(self):
        c=TestClient(app,base_url="http://localhost:8765")
        with patch("backend.main.EXEC.submit") as submitted:
            for mode in ("off","natural","dynamic",None):
                config={**SETTINGS}
                if mode is not None:config["cut_mode"]=mode
                r=c.post("/api/projects",data={"config":json.dumps(config)},files={"video":("sample.mp4",b"fixture","video/mp4")})
                self.assertEqual(r.status_code,201,r.text)
                self.assertEqual(get(r.json()["id"])["settings"]["cut_mode"],mode)
            r=c.post("/api/projects",data={"config":json.dumps({**SETTINGS,"cut_mode":"invalid"})},files={"video":("sample.mp4",b"fixture","video/mp4")})
            self.assertEqual(r.status_code,422)
            self.assertEqual(submitted.call_count,4)

    def test_actual_ffmpeg_and_timestamp_pipeline(self):
        # Distinct one-second tones separated by a two-second quiet gap.
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);src=d/"sample.mp4"
            ff("-f","lavfi","-i","color=s=180x320:r=30:d=4",
               "-f","lavfi","-i","sine=frequency=400:duration=1",
               "-f","lavfi","-i","anullsrc=r=44100:cl=mono:d=2",
               "-f","lavfi","-i","sine=frequency=500:duration=1",
               "-filter_complex","[1:a][2:a][3:a]concat=n=3:v=0:a=1[a]","-map","0:v","-map","[a]",
               "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",src)
            digest=hashlib.sha256(src.read_bytes()).hexdigest()
            values={}
            for mode in ("off","natural","dynamic"):
                pid="cut-032-"+uuid.uuid4().hex; f=folder(pid);f.mkdir()
                (f/"original.mp4").write_bytes(src.read_bytes())
                settings={**SETTINGS,"cut_mode":mode,"unmirror":False,"warm_grade":False,"normalize_audio":False}
                put({"id":pid,"created_at":now(),"settings":settings,"original_name":"sample.mp4","original_file":"original.mp4",
                     "status":"queued","stage":"prepare","message":"queued","error":None,"progress":0,"duration":None,
                     "cues":[],"revision":0,"approved_revision":None,"subtitle_source":None,"outputs":[]})
                seen=[]
                def transcribe(pid_,prepared,total,*args):
                    self.assertEqual(prepared,f/"prepared.mp4")
                    self.assertAlmostEqual(total,duration(prepared),places=3)
                    seen.append(total)
                    return [{"start":.1,"end":min(total-.02,.9),"text":"Pertama","words":[]},
                            {"start":total-.8,"end":total-.05,"text":"Kedua","words":[]}]
                with patch("engine.smart_cut.detect_speech",return_value=[(0,1.08),(2.92,4)]) as vad,patch("backend.main.transcribe_prepared",side_effect=transcribe):
                    process_job(pid)
                p=get(pid);self.assertEqual(p["status"],"needs_review",p.get("message"))
                self.assertEqual(len(seen),1)
                self.assertEqual(vad.call_count,0 if mode=="off" else 1)
                self.assertEqual(hashlib.sha256((f/"original.mp4").read_bytes()).hexdigest(),digest)
                info=json.loads((f/"cut_map.json").read_text())
                self.assertEqual(info["mode"],mode);self.assertEqual(info["cut_count"],0 if mode=="off" else 1)
                self.assertAlmostEqual(p["cues"][-1]["end"],p["duration"]-.05)
                self.assertTrue((f/"reviewed.srt").exists())
                summary=TestClient(app,base_url="http://localhost:8765").get(f"/api/projects/{pid}").json()["cut_summary"]
                self.assertEqual(summary["outcome"],"disabled" if mode=="off" else "applied")
                values[mode]=p["duration"]
            print("Prepared durations:",values)
            self.assertAlmostEqual(values["off"],4,delta=.12)
            self.assertGreater(values["off"],values["natural"]+.5)
            self.assertGreater(values["natural"],values["dynamic"]+.08)

    def test_existing_project_unchanged(self):
        pid="legacy-cut-"+uuid.uuid4().hex;f=folder(pid);f.mkdir()
        p={"id":pid,"created_at":now(),"settings":copy.deepcopy(SETTINGS),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":4.,"cues":copy.deepcopy(CUES),"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]}
        put(p);save_review_files(get(pid),original=True);srt=(f/"reviewed.srt").read_bytes()
        before=get(pid)
        self.assertNotIn("cut_summary",TestClient(app,base_url="http://localhost:8765").get(f"/api/projects/{pid}").json())
        self.assertEqual(get(pid),before)
        self.assertEqual((f/"reviewed.srt").read_bytes(),srt)

    @unittest.skipUnless(importlib.util.find_spec("faster_whisper"),"actual bundled VAD dependency unavailable")
    def test_real_bundled_vad(self):
        from engine.smart_cut import detect_speech
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"speech.wav"
            ff("-f","lavfi","-i","flite=text=This is a voice recording for automatic silence detection.", "-af","apad=pad_dur=1.5",f)
            result=detect_speech(f,duration(f))
            self.assertTrue(result)
            print("Real speech segments:",result)

if __name__=="__main__":unittest.main()
