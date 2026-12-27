"""Regression: dense subtitle groups must recover without dropping ASR text."""
import copy
import unittest
from unittest.mock import patch

from backend import main as m, processing_recovery as recovery
from engine.subtitles import validate
from engine.transcription_intelligence import segment_transcript
from tests import test_v080 as fixtures
from tests.test_v0103 import cue, reconstruct, anchors


class SegmentationRecovery(unittest.TestCase):
    def verify(self,raw,chunk=1,total=10,bounds=None):
        before=copy.deepcopy(raw)
        r=segment_transcript(raw,total,chunk,bounds=bounds)
        self.assertEqual(raw,before)
        self.assertEqual("".join(reconstruct(r).split()),"".join(reconstruct(raw).split()))
        self.assertTrue(r)
        lo,hi=bounds or (0,total)
        self.assertTrue(all(lo<=c["start"]<c["end"]<=hi and 0<len(c["text"])<=500 for c in r))
        self.assertTrue(all(a["end"]<=b["start"] for a,b in zip(r,r[1:])))
        v=validate(r,total,r)
        self.assertEqual(reconstruct(v),reconstruct(r))
        for c in r:
            self.assertEqual([w["text"] for w in c["words"]],c["text"].split())
            self.assertTrue(all(c["start"]<=w["start"]<=w["end"]<=c["end"] for w in c["words"]))
        return r

    def test_trailing_zero_overflow_exact_error(self):
        x="x"*500
        raw=[cue(x+" akhir",0,1,anchors(x,[(0,1)]))]
        for chunk in range(6):
            with self.subTest(chunk=chunk):
                r=self.verify(raw,chunk)
                self.assertEqual(len(r),2)
                self.assertTrue(r[0]["words"][0]["estimated"])
                self.assertTrue(r[1]["words"][0]["estimated"])

    def test_leading_zero_overflow(self):
        x,y="x"*500,"y"*500
        r=self.verify([cue(x+" "+y,1,2,anchors(y,[(1,2)]))])
        self.assertEqual(len(r),2)
        self.assertTrue(all(w["estimated"] for c in r for w in c["words"]))

    def test_middle_no_room_for_missing_word(self):
        x,y="x"*500,"y"*500
        raw=[cue(x+" antara "+y,1,3,anchors(x+" "+y,[(1,2),(2,3)]))]
        self.verify(raw)

    def test_all_zero_estimates(self):
        raw=[cue("satu dua tiga",0,1,[dict(text=t,start=.5,end=.5,estimated=True) for t in ("satu","dua","tiga")])]
        r=self.verify(raw)
        self.assertTrue(all(w["estimated"] for c in r for w in c["words"]))
        self.assertTrue(all(w["end"]>w["start"] for c in r for w in c["words"]))

    def test_unaffected_nearby_anchor(self):
        x="x"*500
        before,after=anchors("awal",[(.1,.5)]),anchors("akhir",[(3.2,3.7)])
        raw=[cue("awal",0,.6,before),cue(x+" padat",1,2,anchors(x,[(1,2)])),cue("akhir",3,4,after)]
        r=self.verify(raw)
        self.assertEqual(r[0]["words"],before)
        self.assertEqual(r[-1]["words"],after)

    def test_rounding_to_zero_and_bounded_wider_recovery(self):
        x="x"*500; y="y"*500
        r=self.verify([cue(x+" "+y,2,2.0002)],total=10,bounds=(2,2.005))
        self.assertEqual(len(r),2)
        self.assertTrue(all(w["estimated"] for c in r for w in c["words"]))
        with self.assertRaisesRegex(ValueError,"tidak muat"):
            segment_transcript([cue(x+" "+y,2,2.0002)],10,1,bounds=(2,2.001))

    def test_dense_estimates_relax_word_count(self):
        raw=[cue("a b c d e f",1,1.001)]
        r=self.verify(raw)
        self.assertLess(len(r),6)
        self.assertTrue(all(w["estimated"] for c in r for w in c["words"]))

    def test_partial_bounds_and_positive_anchor(self):
        # A positive anchor that still fits its local allocated window is kept.
        x,y="x"*500,"y"*500
        raw=[cue(x+" "+y+" akhir",2,4,anchors(x+" "+y,[(2.1,2.5),(2.5,4)]))]
        r=self.verify(raw,total=10,bounds=(2,4))
        self.assertEqual(len(r),3)
        self.assertEqual(r[0]["words"][0],raw[0]["words"][0])
        self.assertTrue(r[1]["words"][0]["estimated"])


class RetryIntegration(unittest.TestCase):
    setUp=fixtures.ProductionIntegrationTests.setUp
    login=fixtures.ProductionIntegrationTests.login
    seed=fixtures.ProductionIntegrationTests.seed

    def test_retry_existing_prepared_without_upload(self):
        p=fixtures.project(status="error")
        p.update(stage="transcribe",duration=4,cues=[],error="Tidak cukup durasi untuk membagi subtitle.")
        pid=self.seed(p);root=m.folder(pid)
        (root/"prepared.mp4").write_bytes(b"prepared fixture")
        source=(root/"original.mp4").read_bytes()
        x="x"*500
        raw=[cue(x+" akhir",0,1,anchors(x,[(0,1)])),cue("selesai",2,3)]
        self.login()
        with patch.object(m.EXEC,"submit") as submit:
            r=self.client.post("/api/projects/"+pid+"/retry",headers=self.origin)
            self.assertEqual(r.status_code,202,r.text)
            submit.assert_called_once()
        with patch.object(recovery,"prepared_duration",return_value=4),patch.object(m,"model_ready",return_value=True),patch.object(m.resources,"guard"),patch.object(m,"transcribe",return_value=copy.deepcopy(raw)) as infer,patch.object(m.STORAGE,"check"),patch.object(m.EXEC,"submit"):
            m.process_job(pid)
        q=m.get(pid)
        self.assertEqual(q["status"],"needs_review",q["error"])
        self.assertEqual(infer.call_count,1)
        self.assertEqual(reconstruct(q["cues"]),reconstruct(raw))
        self.assertEqual((root/"original.mp4").read_bytes(),source)
        self.assertEqual((root/"prepared.mp4").read_bytes(),b"prepared fixture")

    def test_unrepresentable_text_is_saved_locally(self):
        p=fixtures.project(status="error")
        pid=self.seed(p);root=m.folder(pid)
        x="x"*1001
        raw=[cue(x,0,.001)]
        with patch.object(m,"model_ready",return_value=True),patch.object(m,"transcribe",return_value=copy.deepcopy(raw)),patch.object(m,"hotwords_for",return_value=""):
            with self.assertRaisesRegex(ValueError,"tidak muat"):
                m.transcribe_prepared(pid,root/"prepared.mp4",.001,p["settings"],0,100)
        import json
        data=json.loads((root/"segmentation_recovery.json").read_text())
        self.assertEqual(data["cues"][0]["text"],x)


if __name__=="__main__":unittest.main()
