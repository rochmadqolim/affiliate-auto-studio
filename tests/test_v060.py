"""Transcription Intelligence unit / integration tests; no model download or user data."""
import os
import tempfile
import sqlite3
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from engine.subtitles import validate, _transcribe_local
from engine.transcription_intelligence import (
    segment_words, uncovered_speech, integrate_span, normalize_word,
)
from engine.creative import word_intervals
from backend import transcription_memory as memory
from engine.benchmark_asr import metrics, choose

def cue(start=0,end=1.8,text="aku kramas pagi"):
    w=text.split()
    words=[{"start":start+(end-start)*i/len(w),"end":start+(end-start)*(i+1)/len(w),
            "text":t,"probability":.8} for i,t in enumerate(w)]
    return {"start":start,"end":end,"text":text,"words":words}

class AlignmentTests(unittest.TestCase):
    def test_small_spelling_correction_retains_measured_word_times(self):
        c=cue(); new=validate([{"start":0,"end":1.8,"text":"aku keramas pagi"}],2,[c])[0]
        self.assertEqual([w["start"] for w in new["words"]],[w["start"] for w in c["words"]])
        self.assertEqual(new["words"][1]["text"],"keramas")
        self.assertNotIn("probability",new["words"][1])
        self.assertEqual(word_intervals(new),[(0,.6,0),(.6,1.2,1),(1.2,1.8,2)])
    def test_insertion_uses_estimated_not_claimed_alignment(self):
        c=cue();new=validate([{"start":0,"end":1.8,"text":"aku biasanya kramas pagi"}],2,[c])[0]
        self.assertEqual([w["text"] for w in new["words"]],["aku","biasanya","kramas","pagi"])
        self.assertTrue(new["words"][1]["estimated"])
        self.assertEqual([new["words"][i]["start"] for i in (0,2,3)],[w["start"] for w in c["words"]])
    def test_preserve_split_merge(self):
        c=cue(0,3,"aku keramas pagi")
        split=validate([{"start":0,"end":2,"text":"aku keramas"},{"start":2,"end":3,"text":"pagi"}],3,[c])
        self.assertEqual([len(x["words"]) for x in split],[2,1])
        merged=validate([{"start":0,"end":3,"text":"aku keramas pagi"}],3,split)
        self.assertEqual(len(merged[0]["words"]),3)
    def test_untrusted_word_timestamps_ignored(self):
        self.assertEqual(validate([cue()],2)[0]["words"],[])
    def test_segmentation_preserves_all_tokens(self):
        words=cue(0,4,"Aku suka produk ini tapi harganya mahal.")["words"]
        for w in words:w["start"]=round(w["start"],3);w["end"]=round(w["end"],3)
        groups=segment_words(words)
        self.assertEqual(" ".join(c["text"] for c in groups),"Aku suka produk ini tapi harganya mahal.")
        self.assertTrue(any(c["text"].startswith("tapi") for c in groups))
    def test_spelling_only(self):
        self.assertEqual(normalize_word("Kramas, nggak karna gitu."),"Keramas, nggak karena gitu.")
    def test_gap_detection(self):
        self.assertEqual(uncovered_speech([(0,4)],[cue(0,1),cue(2,3)],4),[(1,2),(3,4)])
    def test_partial_replacement_preserves_neighbors(self):
        before,selected,after=cue(0,1),cue(1,2),cue(2,3)
        replacement=[cue(1.1,1.9,"aku keramas sore")]
        result=integrate_span([before,selected,after],replacement,1,2,3)
        self.assertEqual([result[0],result[-1]],[before,after])
        with self.assertRaises(ValueError):integrate_span([before,selected,after],[],1,2,3)
        with self.assertRaises(ValueError):integrate_span([before,selected,after],[cue(0,2)],1,2,3)
    def test_mock_asr_missing_word_alignment_retains_segment_text(self):
        import sys,numpy as np
        # Fake recognizer deliberately returns a missing word timestamp and a complete segment text.
        model=SimpleNamespace(transcribe=lambda *a,**k:([SimpleNamespace(start=0,end=1.6,text="aku kramas pagi",
            words=[SimpleNamespace(word="aku",start=0,end=.3,probability=.9),
                   SimpleNamespace(word="kramas",start=.4,end=.8,probability=.8)])],SimpleNamespace(duration=2)))
        module=SimpleNamespace(WhisperModel=lambda *a,**k:model)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/"model.bin").touch()
            audio=SimpleNamespace(returncode=0,stdout=np.zeros(32000,dtype=np.float32).tobytes(),stderr=b"")
            with patch.dict(sys.modules,{"faster_whisper":module}),patch("engine.subtitles.subprocess.run",return_value=audio) as ff:
                result=_transcribe_local(p/"fake.mp4",p,lambda *a:None,recover=False)
            self.assertIn("aresample=async=1:first_pts=0:osr=16000",ff.call_args.args[0])
            self.assertEqual(result[0]["text"],"aku keramas pagi")
            words=result[0]["words"]
            self.assertEqual([w["text"] for w in words],["aku","keramas","pagi"])
            self.assertEqual((words[0]["start"],words[0]["end"],words[1]["start"],words[1]["end"]),(0,.3,.4,.8))
            self.assertTrue(words[2]["estimated"])

class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:");memory.init(self.db)
    def tearDown(self):self.db.close()
    def test_learn_distinct_projects_only_and_dismiss(self):
        old=[cue(text="aku kramas pagi")];new=[cue(text="aku keramas pagi")]
        memory.learn(self.db,"a",old,new);memory.learn(self.db,"a",old,new)
        self.assertEqual(memory.state(self.db)["entries"][0]["projects"],1)
        self.assertEqual(memory.terms(self.db,""),[])
        memory.learn(self.db,"b",old,new)
        self.assertIn("keramas",memory.terms(self.db,""))
        memory.learn(self.db,"b",old,old)
        self.assertEqual(memory.terms(self.db,""),[])
        memory.dismiss(self.db,"kramas","keramas")
        memory.learn(self.db,"c",old,new);self.assertEqual(memory.state(self.db)["entries"],[])
    def test_reject_insert_and_paraphrase(self):
        old=[cue(text="aku kramas pagi")]
        for new in ("aku kramas sekali pagi","dia suka produk"):
            self.assertEqual(memory.candidates(old,[cue(text=new)]),set())
    def test_manual_and_toggle(self):
        memory.add_term(self.db,"Skin barrier")
        self.assertIn("Skin barrier",memory.terms(self.db,""))
        memory.set_enabled(self.db,False)
        self.assertEqual(memory.terms(self.db,""),[])
        memory.dismiss(self.db,"@manual","Skin barrier")
        memory.set_enabled(self.db,True)
        self.assertEqual(memory.terms(self.db,""),[])

class BenchmarkTests(unittest.TestCase):
    def test_metrics_and_gate(self):
        r=metrics({"text":"aku keramas pagi"},[cue(text="aku kramas pagi")])
        self.assertEqual((r["edits"],r["reference_words"]),(1,3))
        base={"model":"small-id","complete":True,"wer":.2,"seconds":10,"timing_mae":.1,"timing_coverage":1.}
        better={**base,"model":"medium","wer":.1,"seconds":19}
        slow={**better,"seconds":31}
        late={**better,"timing_mae":.2}
        self.assertEqual(choose([base,better]),"medium")
        self.assertEqual(choose([base,slow]),"small-id")
        self.assertEqual(choose([base,late]),"small-id")
        self.assertIsNone(choose([better]))


class EndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_authenticated_approval_and_partial_retry(self):
        import asyncio,json,uuid,httpx
        from backend import main,secure_auth as sa,secure_network as net
        from engine.model_catalog import model_path
        # Must run with isolated AAS_DATA_DIR, not production.
        if not os.environ.get("AAS_DATA_DIR"):
            self.skipTest("Set AAS_DATA_DIR to isolated temporary data for integration.")
        with tempfile.TemporaryDirectory() as d:
            auth=sa.AuthStore(Path(d)/"auth.sqlite3");auth.set_pin("591472")
            previous_auth,previous_access=sa.AUTH,net.ACCESS
            sa.configure_store(auth);net.configure(net.Access(8765))
            pid=uuid.uuid4().hex;root=main.folder(pid);root.mkdir()
            (root/"prepared.mp4").write_bytes(b"test-only-media")
            old=[cue(0,1,"aku kramas pagi"),cue(1,2,"produk bagus sekali"),cue(2,3,"sampai jumpa lagi")]
            main.put({"id":pid,"created_at":main.now(),"settings":main.Settings(product="P",problem="X").model_dump(),
                      "original_name":"test.mp4","original_file":"original.mp4","status":"needs_review","stage":"review",
                      "duration":3,"progress":100,"message":"test","error":None,"cues":old,"learning_baseline":old,
                      "revision":1,"approved_revision":None,"subtitle_source":"whisper","outputs":[]})
            origin={"origin":"http://127.0.0.1:8765"}
            try:
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app,client=("127.0.0.1",54321)),
                                              base_url="http://127.0.0.1:8765") as client:
                    self.assertEqual((await client.get("/api/transcription-memory")).status_code,401)
                    self.assertEqual((await client.post("/auth/login",data={"pin":"591472"},headers=origin)).status_code,303)
                    response=await client.put(f"/api/projects/{pid}/review",headers=origin,
                        json={"revision":1,"cues":[{"start":c["start"],"end":c["end"],"text":c["text"].replace("kramas","keramas")} for c in old]})
                    self.assertEqual(response.status_code,200,response.text)
                    self.assertEqual(len(response.json()["cues"][0]["words"]),3)
                    self.assertEqual((await client.post(f"/api/projects/{pid}/approve",headers=origin,json={"revision":2})).status_code,200)
                    state=(await client.get("/api/transcription-memory")).json()
                    self.assertTrue(any(x["target"]=="keramas" for x in state["entries"]))
                    replacement=[cue(1.1,1.9,"produk bagus banget")]
                    with patch.object(main,"model_ready",return_value=True),patch.object(main,"transcribe_prepared",return_value=replacement):
                        response=await client.post(f"/api/projects/{pid}/retranscribe-segment",headers=origin,json={"revision":2,"cue_index":1})
                        self.assertEqual(response.status_code,202,response.text)
                        for _ in range(100):
                            current=main.get(pid)
                            if current["status"] not in main.BUSY:break
                            await asyncio.sleep(.05)
                    self.assertEqual(current["revision"],3,current)
                    self.assertEqual(current["cues"][1],replacement[0])
                    self.assertEqual(current["cues"][0]["text"],"aku keramas pagi")
                    self.assertEqual(current["cues"][-1]["text"],old[-1]["text"])
                    self.assertIsNone(current["approved_revision"])
                    self.assertEqual(len(current["transcript_backups"]),1)
                    self.assertEqual((await client.post("/api/transcription-memory/add",headers=origin,json={"term":"Skin barrier"})).status_code,200)
                    self.assertEqual((await client.put("/api/transcription-memory",headers=origin,json={"enabled":False})).status_code,200)
            finally:
                sa.configure_store(previous_auth);net.configure(previous_access)

if __name__=="__main__":unittest.main()
