"""Smart segmentation, observed/estimated timing and authenticated recovery."""
import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import main as m, processing_recovery as recovery
from engine import subtitle_studio as studio
from engine.benchmark_asr import metrics
from engine.creative import word_intervals
from engine.opening_hook import shift_item
from engine.subtitles import validate
from engine.transcription_intelligence import segment_transcript, words_on_screen
from engine.word_timing import repair_words
from tests import test_v080 as fixtures


def cue(text,start=0,end=6,words=None):
    return dict(text=text,start=start,end=end,words=words or [])


def reconstruct(cues):
    return " ".join(c["text"] for c in cues)


def anchors(text,spans):
    return [dict(text=t,start=a,end=b,probability=.9) for t,(a,b) in zip(text.split(),spans)]


class SegmentationTests(unittest.TestCase):
    def test_chunks_and_full_sentence(self):
        text="Kalau kamu sering pakai hair styling, coba shampo ini."
        c=cue(text,end=4.5)
        for chunk in range(1,6):
            r=segment_transcript([c],5,chunk)
            self.assertEqual(reconstruct(r),text)
            self.assertTrue(all(len(x["text"].split())<=chunk for x in r))
            self.assertEqual(validate(r,5,r),r)
            self.assertTrue(all(w["estimated"] for x in r for w in x["words"]))
        self.assertEqual(len(segment_transcript([c],5,0)),1)
        c2=cue("Rambut terasa lebih bersih.",5,7)
        c3=cue("Coba sendiri.",7.7,8.5)
        r=segment_transcript([c,c2,c3],10,0)
        self.assertEqual([x["text"] for x in r],[c["text"],c2["text"],c3["text"]])
        self.assertEqual(words_on_screen({}),3)
        self.assertEqual(words_on_screen({"content_mode":"sharing"}),5)
        self.assertEqual(words_on_screen({"subtitle_studio":{"chunk":0}}),0)

    def test_empty_11_and_oversize_tokens_never_break_valid_neighbors(self):
        base=[cue("halo",i,i+.6) for i in range(10)]
        long=" ".join(["panjang"]*100)
        source=base+[cue("   ",10,10.3),cue(long,11,20),cue("X"*1201,21,25),cue("selesai",26,27)]
        original=copy.deepcopy(source)
        for chunk in (0,1,3,5):
            r=segment_transcript(source,27,chunk)
            self.assertEqual("".join(reconstruct(r).split()),"".join(reconstruct(source).split()))
            self.assertTrue(all(0<len(c["text"])<=500 for c in r))
            self.assertTrue(all(c["start"]<c["end"] for c in r))
            self.assertTrue(all(a["end"]<=b["start"]+.001 for a,b in zip(r,r[1:])))
            validate(r,27,r)
        self.assertEqual(source,original)
        with self.assertRaisesRegex(ValueError,"teks wajib diisi"):validate([cue(" ",0,1)],1)
        with self.assertRaisesRegex(ValueError,"teks wajib diisi"):validate([cue(long,0,1)],1)

    def test_observed_words_preserved_and_pauses_not_filled(self):
        a=anchors("Aku memang suka",[(.1,.4),(.7,1.3),(1.9,2.3)])
        r=segment_transcript([cue("Aku memang suka",0,2.5,a)],3,1)
        self.assertEqual([w for c in r for w in c["words"]],a)
        self.assertEqual([(c["start"],c["end"]) for c in r],[(.1,.4),(.7,1.3),(1.9,2.3)])
        c=cue("Aku memang suka",0,2.5,a)
        self.assertIn((.4,.7,-1),word_intervals(c))
        self.assertIn((1.3,1.9,-1),word_intervals(c))
        # Render and native ASS preview both use the same exact boundaries.
        ass=studio.build([c],studio.default_style())
        self.assertIn("0:00:00.10,0:00:00.40",ass)
        self.assertIn("0:00:00.70,0:00:01.30",ass)

    def test_partial_alignment_and_explicit_estimates(self):
        old=cue("aku suka",0,2,anchors("aku suka",[(.1,.4),(1.4,1.8)]))
        new=validate([cue("aku sangat suka",0,2)],2,[old])[0]
        self.assertEqual(new["words"][0],old["words"][0])
        self.assertEqual(new["words"][2],old["words"][1])
        self.assertEqual(new["words"][1],dict(text="sangat",start=.4,end=1.4,estimated=True))
        self.assertEqual(word_intervals(new)[2],(.4,1.4,1))
        # No free interval: do not steal another word's observed time.
        old["words"][1]["start"]=.4
        new=validate([cue("aku sangat suka",0,2)],2,[old])[0]
        self.assertEqual(new["words"][1]["start"],new["words"][1]["end"])
        self.assertFalse(any(i==1 for _,_,i in word_intervals(new)))
        shifted=shift_item(new,3)
        self.assertEqual(len(shifted["words"]),3)
        self.assertEqual(shifted["words"][1]["start"],3.4)
        self.assertEqual(shifted["words"][1]["end"],3.4)

    def test_weighted_estimates_and_acoustic_bounds(self):
        vals=repair_words(0,2,"ini kelembapan",[],estimate_all=True)
        self.assertLess(vals[0]["end"]-vals[0]["start"],vals[1]["end"]-vals[1]["start"])
        vals=repair_words(0,2,"ini kelembapan",[],estimate_all=True,speech=[(.3,1.7)])
        self.assertEqual((vals[0]["start"],vals[-1]["end"]),(.3,1.7))
        self.assertTrue(all(w["estimated"] for w in vals))
        ref={"text":"ini kelembapan","words":vals}
        self.assertEqual(metrics(ref,[cue(ref["text"],0,2,vals)])["timing_errors"],[])

    def test_valid_anchor_despite_corrupt_neighbor(self):
        old=[dict(text="ini",start=.1,end=.5,probability="invalid"),dict(text="rusak",start=2,end=1),dict(text="bagus",start=1.2,end=1.9)]
        vals=repair_words(0,2,"ini rusak bagus",old,estimate_all=True)
        self.assertEqual((vals[0]["start"],vals[0]["end"]),(.1,.5))
        self.assertEqual((vals[2]["start"],vals[2]["end"]),(1.2,1.9))
        self.assertTrue(vals[1]["estimated"])


class IntegrationTests(unittest.TestCase):
    setUp=fixtures.ProductionIntegrationTests.setUp
    login=fixtures.ProductionIntegrationTests.login
    seed=fixtures.ProductionIntegrationTests.seed

    def test_retry_validation_error_without_upload_and_mode_specific(self):
        for mode in ("affiliate","sharing"):
            p=fixtures.project(mode=mode,status="error")
            p.update(stage="transcribe",duration=15,cues=[],error="Cue 11: teks wajib diisi (maksimal 500 karakter).")
            pid=self.seed(p);root=m.folder(pid)
            (root/"prepared.mp4").write_bytes(b"prepared fixture")
            source=(root/"original.mp4").read_bytes()
            raw=[cue("halo",i,i+.6) for i in range(10)]+[cue(" ",10,10.5),cue("ini adalah subtitle yang panjang sekali dan bagus",11,14)]
            if mode=="affiliate":self.login()
            with patch.object(m.EXEC,"submit") as submit:
                r=self.client.post("/api/projects/"+pid+"/retry",headers=self.origin)
                self.assertEqual(r.status_code,202,r.text)
                submit.assert_called_once()
            with patch.object(recovery,"prepared_duration",return_value=15),patch.object(m,"model_ready",return_value=True),patch.object(m.resources,"guard"),patch.object(m,"transcribe",return_value=copy.deepcopy(raw)) as infer,patch.object(m.STORAGE,"check"),patch.object(m.EXEC,"submit"):
                m.process_job(pid)
            q=m.get(pid)
            self.assertEqual(q["status"],"needs_review",q["error"])
            self.assertEqual(infer.call_count,1)
            self.assertTrue(all(0<len(c["text"].split())<=(5 if mode=="sharing" else 3) for c in q["cues"]))
            self.assertEqual(reconstruct(q["cues"])," ".join(c["text"] for c in raw if c["text"].strip()))
            self.assertEqual((root/"original.mp4").read_bytes(),source)
            self.assertEqual((root/"prepared.mp4").read_bytes(),b"prepared fixture")

    def test_explicit_resegment_keeps_old_approval_until_action_and_backup(self):
        p=fixtures.project(status="approved");p["duration"]=5
        text="Kalau kamu sering pakai hair styling coba shampo ini."
        p["cues"]=[cue(text,0,4.5)]
        studio.save_config(p["settings"],{**studio.default_style(),"chunk":3})
        pid=self.seed(p);root=m.folder(pid);(root/"prepared.mp4").write_bytes(b"prepared")
        m.save_review_files(m.get(pid),original=True)
        original=(root/"original.srt").read_bytes()
        self.login()
        base="/api/projects/"+pid
        self.assertEqual(self.client.get(base).json()["cues"],p["cues"])
        self.assertEqual(m.get(pid)["approved_revision"],1)
        self.assertEqual(self.client.post(base+"/review/resegment",json={"revision":0},headers=self.origin).status_code,409)
        r=self.client.post(base+"/review/resegment",json={"revision":1},headers=self.origin)
        self.assertEqual(r.status_code,200,r.text)
        q=r.json()
        self.assertEqual(q["revision"],2)
        self.assertIsNone(q["approved_revision"])
        self.assertEqual(reconstruct(q["cues"]),text)
        self.assertEqual([len(c["text"].split()) for c in q["cues"]],[3,3,3])
        self.assertEqual(len(q["transcript_backups"]),1)
        self.assertEqual((root/"original.srt").read_bytes(),original)
        r=self.client.post(base+"/review/resegment",json={"revision":2},headers=self.origin)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["revision"],2)
        self.assertEqual(len(r.json()["transcript_backups"]),1)
        # Strict manually entered empty text stays rejected.
        r=self.client.put(base+"/review",json={"revision":2,"cues":[{"start":0,"end":1,"text":"   "}]},headers=self.origin)
        self.assertEqual(r.status_code,422)

if __name__=="__main__":unittest.main()
