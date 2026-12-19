"""Smart Visual Direction: extractive ranking, revision guard, real A/V timeline and zoom."""
from __future__ import annotations
import copy, hashlib, json, math, tempfile, unittest, uuid
from pathlib import Path
from unittest.mock import patch
import numpy as np
from fastapi.testclient import TestClient
from tests.test_visuals import SETTINGS, ff, TEMP
from backend.main import app, folder, put, get, now, save_review_files, render_job, OUTPUT, retranscribe_job
from engine.opening_hook import state, describe, recommend, compose_direction
from engine.visual_direction import schedule, safe_crop, plan, PROFILES, zoom_filter
from engine.creative import analyze, render
from engine.video import duration, probe
from engine.subtitles import parse_srt

CUES=[
    {"start":.1,"end":1.5,"text":"Hari ini kita review produk","words":[]},
    {"start":2.1,"end":3.6,"text":"Ternyata parfum ini tahan lama!","words":[
        {"start":2.1,"end":2.4,"text":"Ternyata"},
        {"start":2.4,"end":2.65,"text":"parfum"},
        {"start":2.65,"end":2.9,"text":"ini"},
        {"start":2.9,"end":3.2,"text":"tahan"},
        {"start":3.2,"end":3.6,"text":"lama!"}]},
    {"start":4.1,"end":5.6,"text":"Klik keranjang untuk cek detail","words":[]},
]
CONFIG={**SETTINGS,"product":"Parfum","problem":"Aroma cepat hilang","style":"Dynamic UGC","motion":True,"auto_zoom":True}

def creative(cues=CUES,total=6,style=CONFIG["style"]):
    return analyze(copy.deepcopy(cues),CONFIG["product"],CONFIG["problem"],CONFIG["framework"],style,total)

class HookTests(unittest.TestCase):
    def test_extractive_recommendation_and_no_weak_guess(self):
        rec=recommend(CUES,6)
        self.assertEqual(rec["cue_index"],1)
        self.assertEqual(rec["text"],CUES[1]["text"])
        self.assertEqual(rec["action"],"cold_copy")
        self.assertEqual(describe(CUES,0,6)["action"],"already_opening")
        self.assertIsNone(recommend([CUES[0],CUES[2]],6))
        self.assertIsNone(recommend([{"start":1,"end":2.5,"text":"dan ternyata ini tahan lama"}],6))
        self.assertIsNone(describe(CUES,3,6))
        self.assertIsNone(describe([{"start":0,"end":20,"text":"long cue"}],0,20))

    def test_shift_deep_copy_and_duration(self):
        original=creative()
        before=copy.deepcopy(original)
        hook=describe(CUES,1,6)
        d,total=compose_direction(original,hook,6)
        self.assertEqual(original,before)
        self.assertAlmostEqual(total,7.5)
        self.assertEqual([c["text"] for c in d["captions"]],[CUES[1]["text"],*[c["text"] for c in CUES]])
        self.assertAlmostEqual(d["captions"][0]["start"],0)
        self.assertAlmostEqual(d["captions"][0]["words"][-1]["end"],1.5)
        self.assertAlmostEqual(d["captions"][2]["words"][0]["start"],3.6)
        for old,new in zip(before["events"],d["events"]):
            self.assertAlmostEqual(new["start"],old["start"]+1.5)
            self.assertAlmostEqual(new["end"],old["end"]+1.5)
        for selection in (None,describe(CUES,0,6)):
            same,total=compose_direction(original,selection,6)
            self.assertEqual(total,6)
            self.assertEqual(same["captions"],original["captions"])
            self.assertEqual(same["events"],original["events"])

    def test_zoom_schedule_cooldown_and_safety(self):
        cues=[{"start":i*2.,"end":i*2+1.7,"text":"Ternyata hasilnya lebih awet dan praktis","words":[]} for i in range(15)]
        for style,(maximum,cooldown,fallback) in PROFILES.items():
            d=creative(cues,30,style)
            events=schedule(d,30)
            self.assertTrue(events)
            self.assertLess(len(events),len(cues))
            self.assertTrue(all(b["start"]>=a["end"]+cooldown for a,b in zip(events,events[1:])))
            self.assertTrue(all(e["zoom"]<=maximum for e in events))
            p=plan(Path("unused"),d,30,{**CONFIG,"motion":False})
            self.assertEqual(p,[])
            p=plan(Path("unused"),d,30,{**CONFIG,"auto_zoom":False})
            self.assertEqual(p,[])
            crop=safe_crop([(.04,.15,.23,.3),(.05,.16,.23,.3)],maximum,fallback)
            self.assertEqual(crop["framing"],"face_aware")
            z=1+crop["zoom"];left=(1-1/z)*crop["anchor_x"]
            self.assertLessEqual(left,.04)
            self.assertGreaterEqual(left+1/z,.28)
            self.assertEqual(safe_crop([(.0,.2,.2,.3)],maximum,fallback)["zoom"],0)
            self.assertEqual(safe_crop([],maximum,fallback)["zoom"],fallback)
        self.assertEqual(schedule(creative([{"start":0,"end":2,"text":"Hari ini kita review","words":[]}],2),2),[])

    def test_detector_source_mapping_and_multiple_faces(self):
        d,total=compose_direction(creative(),describe(CUES,1,6),6)
        with patch.dict("sys.modules",{"cv2":object()}),patch("engine.visual_direction.detect_box_samples",return_value=([(.2,.2,.3,.3)]*3,"detected")) as detect:
            events=plan(Path("source"),d,total,CONFIG)
            self.assertEqual(events[0]["role"],"hook")
            self.assertTrue(all(2.1<t<3.6 for t in detect.call_args_list[0].args[1]))
            self.assertEqual(events[0]["framing"],"face_aware")
            self.assertIn("pow(sin",zoom_filter(events)[-1])
        with patch.dict("sys.modules",{"cv2":object()}),patch("engine.visual_direction.detect_box_samples",return_value=([],"multiple_faces")):
            self.assertTrue(all(e["zoom"]==0 for e in plan(Path("source"),d,total,CONFIG)))

class HookIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=Path(TEMP.name)
        cls.source=cls.root/"cold-source.mp4"
        args=[]
        for color,freq in (("red",330),("green",660),("blue",990)):
            args+=["-f","lavfi","-i",f"color=c={color}:s=1080x1920:r=30:d=2","-f","lavfi","-i",f"sine=frequency={freq}:sample_rate=48000:duration=2"]
        ff(*args,"-filter_complex","[0:v][1:a][2:v][3:a][4:v][5:a]concat=n=3:v=1:a=1[v][a]","-map","[v]","-map","[a]","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac",cls.source)
        cls.music=cls.root/"background.wav"
        ff("-f","lavfi","-i","sine=frequency=150:sample_rate=48000:duration=1",cls.music)

    def setUp(self):
        self.pid="hook-"+uuid.uuid4().hex
        self.f=folder(self.pid);self.f.mkdir()
        (self.f/"prepared.mp4").write_bytes(self.source.read_bytes())
        put({"id":self.pid,"created_at":now(),"settings":copy.deepcopy(CONFIG),"original_name":"test.mp4","original_file":"original.mp4",
             "status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":duration(self.source),
             "cues":copy.deepcopy(CUES),"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
        save_review_files(get(self.pid),original=True)
        self.client=TestClient(app,base_url="http://localhost:8765")
        self.url="/api/projects/"+self.pid

    def choose(self,index,revision=3):
        return self.client.put(self.url+"/opening-hook",json={"revision":revision,"cue_index":index})

    def test_api_revision_guard_and_unchanged_review(self):
        before=get(self.pid);srt=(self.f/"reviewed.srt").read_bytes()
        response=self.client.get(self.url).json()
        self.assertEqual(response["opening_hook"]["recommended"]["cue_index"],1)
        self.assertIsNone(response["opening_hook"]["selected"])
        self.assertEqual(get(self.pid),before)
        self.assertEqual(self.choose(1,2).status_code,409)
        self.assertEqual(self.choose(99).status_code,422)
        self.assertEqual(self.choose(-1).status_code,422)
        self.assertEqual(self.choose(1.5).status_code,422)
        self.assertEqual(self.choose(1).status_code,200)
        self.assertEqual(get(self.pid)["approved_revision"],3)
        self.assertEqual((self.f/"reviewed.srt").read_bytes(),srt)
        self.assertEqual(self.choose(None).status_code,200)
        self.assertIsNone(self.client.get(self.url).json()["opening_hook"]["selected"])
        self.choose(1)
        p=get(self.pid);p["status"]="rendering";put(p)
        self.assertEqual(self.choose(0).status_code,409)
        p["status"]="approved";put(p)
        changed=copy.deepcopy(CUES);changed[1]["text"]="Ternyata hasilnya berbeda!"
        r=self.client.put(self.url+"/review",json={"revision":3,"cues":changed})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["revision"],4)
        self.assertIsNone(r.json()["opening_hook"]["selected"])
        self.assertIsNone(r.json()["approved_revision"])
        self.assertEqual(self.choose(1).status_code,409)
        self.assertEqual(self.client.post(self.url+"/render",json={"revision":4}).status_code,409)

    def test_import_and_failed_retranscription(self):
        self.choose(1)
        with patch("backend.main.transcribe_prepared",side_effect=RuntimeError("stub failure")):
            retranscribe_job(self.pid,{"model":"base"},"approved","review")
        self.assertEqual(state(get(self.pid))["selected"]["cue_index"],1)
        r=self.client.post(self.url+"/import-srt",json={"revision":3,"text":"1\n00:00:01,000 --> 00:00:02,500\nIni subtitle baru\n"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertIsNone(r.json()["opening_hook"]["selected"])
        self.assertIsNone(r.json()["approved_revision"])

    def test_successful_retranscription_resets_hook(self):
        self.choose(1)
        with patch("backend.main.transcribe_prepared",return_value=copy.deepcopy(CUES)):
            retranscribe_job(self.pid,{"model":"base"},"approved","review")
        p=get(self.pid)
        self.assertEqual(p["revision"],4)
        self.assertIsNone(state(p)["selected"])
        self.assertIsNone(p["approved_revision"])

    def test_real_zoom_peak_and_rest(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=root/"grid.mp4"
            ff("-f","lavfi","-i","color=c=black:s=1080x1920:r=30:d=4",
               "-f","lavfi","-i","sine=frequency=320:duration=4","-vf","drawbox=x=200:y=500:w=200:h=200:color=white:t=fill",
               "-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac","-shortest",source)
            cues=[{"start":1.,"end":3.,"text":"Parfum ini sangat tahan lama","words":[]}]
            d=creative(cues,4)
            with patch.dict("sys.modules",{"cv2":object()}),patch("engine.visual_direction.detect_box_samples",return_value=([(.15,.22,.23,.22)]*3,"detected")):
                final=render(source,root/"out",d,CONFIG,4.,None,None)
            def extent(t):
                raw=ff("-ss",t,"-i",final,"-frames:v",1,"-vf","crop=1080:600:0:350","-pix_fmt","rgb24","-f","rawvideo","-threads","1","pipe:1")
                img=np.frombuffer(raw,dtype=np.uint8).reshape(600,1080,3)
                ys,xs=np.where(img.min(axis=2)>220)
                return xs.min(),xs.max(),ys.min(),ys.max()
            a,b,c=extent(.5),extent(2.),extent(3.5)
            self.assertAlmostEqual(a[1]-a[0],199,delta=3)
            self.assertGreater(b[1]-b[0],214)
            self.assertAlmostEqual(c[1]-c[0],199,delta=3)
            self.assertAlmostEqual(a[0],c[0],delta=2)
            print("Actual zoom: white target width",a[1]-a[0],b[1]-b[0],c[1]-c[0])

    def test_real_cold_copy_audio_video_cues_and_render_job(self):
        r=self.choose(1);self.assertEqual(r.status_code,200,r.text)
        source_hash=hashlib.sha256((self.f/"prepared.mp4").read_bytes()).hexdigest()
        reviewed=(self.f/"reviewed.srt").read_bytes()
        with patch("backend.main.generate",return_value={}):
            render_job(self.pid)
        p=get(self.pid)
        self.assertEqual(p["status"],"rendered",p.get("error"))
        self.assertEqual(p["approved_revision"],3)
        self.assertEqual(hashlib.sha256((self.f/"prepared.mp4").read_bytes()).hexdigest(),source_hash)
        self.assertEqual((self.f/"reviewed.srt").read_bytes(),reviewed)
        out=OUTPUT/p["outputs"][-1]["folder"];final=out/p["outputs"][-1]["video_filename"]
        self.assertAlmostEqual(duration(final),duration(self.source)+1.5,delta=.10)
        streams=probe(final)["streams"]
        video=next(s for s in streams if s["codec_type"]=="video")
        self.assertEqual((video["width"],video["height"],video["r_frame_rate"]),(1080,1920,"30/1"))
        audio=next(s for s in streams if s["codec_type"]=="audio")
        self.assertLess(abs(float(video["duration"])-float(audio["duration"])),.065)
        def sample(t,expected_color,expected_freq):
            rgb=ff("-ss",t,"-i",final,"-frames:v",1,"-vf","crop=16:16:100:100","-f","rawvideo","-pix_fmt","rgb24","-threads","1","pipe:1")
            self.assertEqual(np.frombuffer(rgb,dtype=np.uint8).reshape(-1,3).mean(axis=0).argmax(),expected_color)
            raw=ff("-ss",t,"-i",final,"-t",.18,"-vn","-ac",1,"-ar",48000,"-f","f32le","pipe:1")
            pcm=np.frombuffer(raw,dtype=np.float32)
            freq=np.argmax(abs(np.fft.rfft(pcm*np.hanning(len(pcm)))))*48000/len(pcm)
            self.assertAlmostEqual(freq,expected_freq,delta=12)
        for args in ((.4,1,660),(1.8,0,330),(3.9,1,660),(6.0,2,990)):sample(*args)
        result=parse_srt((out/"reviewed.srt").read_text())
        self.assertEqual(result[0]["text"],CUES[1]["text"])
        self.assertAlmostEqual(result[2]["start"],3.6)
        d=json.loads((out/"creative_direction.json").read_text())
        self.assertTrue(d["zoom_events"])
        self.assertEqual(d["opening_hook"]["action"],"cold_copy")
        self.assertEqual(p["outputs"][-1]["opening_hook"]["added_seconds"],1.5)
        print("Cold Copy: video colors and dominant audio frequencies match prefix + full original; duration",duration(final))

    def test_cold_copy_with_music_and_zoom_off(self):
        d,total=compose_direction(creative(),describe(CUES,1,6),duration(self.source))
        with tempfile.TemporaryDirectory() as temp:
            final=render(self.source,Path(temp),d,{**CONFIG,"auto_zoom":False},total,self.music,None)
            self.assertAlmostEqual(duration(final),total,delta=.10)
            self.assertEqual(json.loads((Path(temp)/"creative_direction.json").read_text())["zoom_events"],[])
            self.assertEqual(len([s for s in probe(final)["streams"] if s["codec_type"]=="audio"]),1)

if __name__=="__main__":unittest.main()
