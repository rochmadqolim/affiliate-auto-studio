"""ASR hallucination safeguards: deterministic PCM, mock decoder/VAD, real FFmpeg optional."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import numpy as np

from engine.speech_validation import SpeechEvidence, validate_speech
from engine.subtitles import _transcribe_local, parse_srt, validate
from backend import processing_recovery as recovery

RATE=16000

def pcm(seconds=12):
    return np.zeros(round(seconds*RATE), dtype=np.float32)

def signal(audio,a,b,amplitude=.2):
    # Deterministic nonzero waveform, not a model accuracy sample.
    i,j=round(a*RATE),round(b*RATE)
    audio[i:j]=amplitude*np.sin(np.arange(j-i)*2*np.pi*220/RATE)

def cue(a,b,text,prob=.95,evidence=(.1,-.2),aligned=True):
    tokens=text.split()
    boundaries=np.linspace(a,b,len(tokens)+1)
    words=[{"start":round(float(boundaries[i]),3),"end":round(float(boundaries[i+1]),3),
            "text":t,"probability":prob} for i,t in enumerate(tokens)] if aligned else []
    return {"start":a,"end":b,"text":text,"words":words,"_decoder_evidence":evidence}

def segment(c):
    return SimpleNamespace(start=c["start"],end=c["end"],text=c["text"],
                           words=[SimpleNamespace(word=w["text"],start=w["start"],end=w["end"],probability=w.get("probability")) for w in c["words"]],
                           no_speech_prob=c["_decoder_evidence"][0],avg_logprob=c["_decoder_evidence"][1])

class SpeechValidationTests(unittest.TestCase):
    def test_hallucination_any_position_same_phrase_spoken_preserved(self):
        a=pcm()
        signal(a,2,4); signal(a,7,9)
        real1=cue(2.1,3.9,"Terima kasih sudah menonton")
        real2=cue(7.1,8.9,"Jangan lupa like comment subscribe")
        cues=[cue(.1,1.4,"Halo selamat datang"),real1,
              cue(4.9,6.2,"Ini adalah contoh tambahan"),real2,
              cue(9.8,11.5,"Jangan lupa like comment subscribe")]
        original=copy.deepcopy(cues)
        result,removed,trimmed=validate_speech(cues,SpeechEvidence(a,[(2,4),(7,9)],0,12))
        self.assertEqual(result,[real1,real2]);self.assertEqual((removed,trimmed),(3,0))
        self.assertEqual(cues,original)
    def test_noise_requires_independent_low_confidence(self):
        a=pcm()
        for i in range(4):signal(a,i*3+.4,i*3+2.6,.012)
        hallucination=cue(.6,2.3,"like dan subscribe",.25,(.9,-.95))
        high=cue(3.6,5.3,"terima kasih",.98,(.1,-.1))
        missing=cue(6.6,8.3,"ucapan tidak jelas",.3,(None,None))
        uncertain=cue(9.6,11.3,"kata kurang yakin",.2,(.2,-1.3))
        result,n,_=validate_speech([hallucination,high,missing,uncertain],SpeechEvidence(a,[],0,12))
        self.assertEqual(result,[high,missing,uncertain]);self.assertEqual(n,1)
    def test_confident_hallucination_near_silence_strong_no_speech(self):
        a=pcm(5);signal(a,.3,2.5,.003)
        false=cue(.8,2,"Terima kasih sudah menonton",.99,(.94,-.1))
        self.assertEqual(validate_speech([false],SpeechEvidence(a,[],0,5)),([],1,0))
    def test_potential_quiet_or_missed_voice_preserved(self):
        a=pcm()
        # Low confidence and quiet, but confirmed voice; or undecided VAD
        # with sufficiently strong audio evidence. Neither may be removed.
        signal(a,2,4,.005);signal(a,7,9,.12)
        first=cue(2,3,"terima kasih",.15,(.95,-1.4))
        second=cue(7,8,"subscribe channel",.15,(.95,-1.4))
        self.assertEqual(validate_speech([first,second],SpeechEvidence(a,[(2,4)],0,12)),([first,second],0,0))
    def test_short_and_near_speech_protected(self):
        a=pcm(5)
        signal(a,2,2.15,.001)
        cues=[cue(1.8,1.99,"like"),cue(2.02,2.15,"ya"),cue(2.17,2.35,"oke")]
        self.assertEqual(validate_speech(cues,SpeechEvidence(a,[(2,2.15)],0,5)),(cues,0,0))
    def test_mixed_cue_trims_only_proven_edges_preserves_word_timing(self):
        a=pcm(8);signal(a,2.4,4.5)
        c=cue(0,7.2,"Halo semua ini memang bagus like subscribe",aligned=True)
        # Explicit independent boundaries: two hallucinated edges and three real words.
        spans=[(.3,.65),(.8,1.15),(2.5,3),(3,3.5),(3.5,4.1),(5.2,5.7),(6,6.5)]
        for w,(x,y) in zip(c["words"],spans):w.update(start=x,end=y)
        result,n,trim=validate_speech([c],SpeechEvidence(a,[(2.4,4.5)],0,8))
        self.assertEqual((n,trim),(0,4));self.assertEqual(result[0]["text"],"ini memang bagus")
        self.assertEqual(result[0]["words"],c["words"][2:5]);self.assertEqual((result[0]["start"],result[0]["end"]),(2.5,4.1))
        self.assertEqual(len(c["words"]),7);self.assertEqual(c["start"],0)
    def test_single_word_edge_and_unaligned_mixed_text_kept(self):
        a=pcm(6);signal(a,1,2)
        aligned=cue(1,5,"Aku suka subscribe")
        # The first two are genuine; last is uncertain. A single edge is never trimmed.
        for w,(x,y) in zip(aligned["words"],[(1,1.5),(1.5,2),(4,4.6)]):w.update(start=x,end=y)
        unaligned=cue(1,5,"Teks tidak lengkap",aligned=False)
        self.assertEqual(validate_speech([aligned,unaligned],SpeechEvidence(a,[(1,2)],0,6)),([aligned,unaligned],0,0))
    def test_bad_vad_evidence_rejected(self):
        a=pcm(3)
        for intervals in ([(2,1)],[(0,4)],[(float("nan"),1)]):
            with self.assertRaises(ValueError):SpeechEvidence(a,intervals,0,3)
    def test_import_and_manual_caption_validation_unchanged(self):
        text="Terima kasih sudah menonton. Like dan subscribe."
        cues=parse_srt("1\n00:00:01,000 --> 00:00:03,000\n"+text+"\n")
        self.assertEqual(validate(cues,4)[0]["text"],text)

class WorkerTests(unittest.TestCase):
    def run_worker(self,a,responses,vad,*,start=None,end=None,recover=True,real_ffmpeg=False):
        model=SimpleNamespace(transcribe=Mock(side_effect=[([segment(c) for c in cs],None) for cs in responses]))
        whisper=SimpleNamespace(WhisperModel=Mock(return_value=model))
        callback=Mock(side_effect=vad) if isinstance(vad,Exception) else Mock(return_value=vad)
        vad_module=SimpleNamespace(VadOptions=SimpleNamespace,get_speech_timestamps=callback)
        messages=[]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);mp=p/"faster-whisper-small-id"/"ct2-int8";mp.mkdir(parents=True);(mp/"model.bin").touch()
            with patch.dict(sys.modules,{"faster_whisper":whisper,"faster_whisper.vad":vad_module}):
                if real_ffmpeg:
                    wav=p/"sample.wav"
                    import wave
                    with wave.open(str(wav),"wb") as w:
                        w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE)
                        w.writeframes((a*32767).astype("<i2").tobytes())
                    result=_transcribe_local(wav,mp,lambda f,m:messages.append((f,m)),start=start,end=end,recover=recover)
                else:
                    ff=SimpleNamespace(returncode=0,stdout=a.astype("<f4").tobytes(),stderr=b"")
                    with patch("engine.subtitles.subprocess.run",return_value=ff):
                        result=_transcribe_local(p/"video.mp4",mp,lambda f,m:messages.append((f,m)),start=start,end=end,recover=recover)
        for c in result:self.assertEqual(set(c),{"start","end","text","words"})
        self.assertEqual(messages[-1],(1,"Transkripsi selesai"))
        return result,model.transcribe,callback,messages

    def test_real_pcm_worker_single_vad_without_new_decode(self):
        a=pcm(8);signal(a,1,3)
        cues=[cue(1,3,"like dan subscribe"),cue(5,7,"Terima kasih sudah menonton")]
        r,asr,vad,msg=self.run_worker(a,[cues],[{"start":RATE,"end":3*RATE}],real_ffmpeg=True)
        self.assertEqual(" ".join(c["text"] for c in r),"like dan subscribe")
        self.assertEqual(r[0]["words"],cues[0]["words"])
        self.assertEqual(asr.call_count,1);self.assertEqual(vad.call_count,1)
        self.assertEqual(asr.call_args.kwargs["vad_filter"],False)
        self.assertEqual(asr.call_args.kwargs["beam_size"],1)
        self.assertTrue(any("1 cue" in m for _,m in msg))
    def test_vad_failure_preserves_and_no_extra_decode(self):
        a=pcm(4);c=cue(.5,3,"Terima kasih sudah menonton")
        with self.assertLogs("aas.transcription",level="WARNING"):
            result,asr,vad,_=self.run_worker(a,[[c]],RuntimeError("VAD unavailable"))
        self.assertEqual(" ".join(x["text"] for x in result),c["text"])
        self.assertEqual(asr.call_count,1);self.assertEqual(vad.call_count,1)
    def test_gap_recovery_retained_and_one_vad(self):
        a=pcm(6);signal(a,.5,1.5);signal(a,3,4)
        main=cue(.5,1.5,"awal benar");hallucination=cue(5,5.9,"like subscribe")
        # Recovery timestamps relative to the speech island.
        recovered=cue(.1,.9,"bagian hilang")
        r,asr,vad,_=self.run_worker(a,[[main,hallucination],[recovered]],
            [{"start":round(.5*RATE),"end":round(1.5*RATE)},{"start":3*RATE,"end":4*RATE}])
        self.assertEqual(" ".join(c["text"] for c in r),"awal benar bagian hilang")
        self.assertEqual((r[-1]["start"],r[-1]["end"]),(3.1,3.9))
        self.assertEqual(asr.call_count,2);self.assertEqual(vad.call_count,1)
    def test_partial_retry_retains_offset_and_filters_silence(self):
        a=pcm(8);signal(a,3.25,4)
        # Partial inference starts at 2.75, VAD at 2.6; different offsets.
        real=cue(.5,1.25,"ini benar")
        false=cue(2,2.8,"like subscribe")
        speech=[{"start":round(.65*RATE),"end":round(1.4*RATE)}]
        r,asr,vad,_=self.run_worker(a,[[real,false]],speech,start=3,end=6,recover=False)
        self.assertEqual(" ".join(c["text"] for c in r),"ini benar")
        self.assertEqual((r[0]["start"],r[-1]["end"]),(3.25,4.))
        self.assertEqual(asr.call_count,1);self.assertEqual(vad.call_count,1)
    def test_silent_clip_returns_no_invented_cues(self):
        a=pcm(3)
        r,asr,vad,_=self.run_worker(a,[[cue(.2,2.8,"Terima kasih sudah menonton")]],[])
        self.assertEqual(r,[]);self.assertEqual(asr.call_count,1);self.assertEqual(vad.call_count,1)

class ExistingProjectTests(unittest.TestCase):
    def test_empty_full_and_partial_retry_preserve_reviewed_text(self):
        from backend import main as m
        original={"id":"fixture","cues":[{"start":.5,"end":1.5,"text":"Review manual","words":[]}],
                  "duration":3.,"revision":4,"approved_revision":4,
                  "settings":{"model":"small-id"}}
        before=copy.deepcopy(original)
        with patch.object(m,"get",return_value=original),patch.object(m,"duration",return_value=3.),             patch.object(m,"transcribe_prepared",return_value=[]),patch.object(m,"backup_transcript") as backup,             patch.object(m,"save_review_files") as save,patch.object(m,"put") as put,             patch.object(m,"update") as update,patch.object(m.STORAGE,"release"):
            m.retranscribe_job("fixture",original["settings"],"approved","review")
            self.assertEqual(update.call_args.kwargs["status"],"approved")
            self.assertIn("sebelumnya tetap disimpan",update.call_args.kwargs["error"])
            m.segment_retranscribe_job("fixture",original["settings"],4,0,"approved","review")
            self.assertEqual(update.call_args.kwargs["status"],"approved")
            self.assertEqual(original,before)
            backup.assert_not_called();save.assert_not_called();put.assert_not_called()

class CheckpointTests(unittest.TestCase):
    def test_old_uncommitted_asr_checkpoint_recomputed_but_prepared_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);prepared=root/"prepared.mp4";prepared.write_bytes(b"prepared fixture")
            p={"settings":{"model":"small-id"}}
            cues=[{"start":.5,"end":1.5,"text":"Halo","words":[]}]
            identity=recovery.transcript_identity(p,root,"")
            old={k:v for k,v in identity.items() if k!="validation_revision"}
            (root/"processing_checkpoint.json").write_text(json.dumps({"identity":old,"cues":cues}),encoding="utf-8")
            self.assertIsNone(recovery.load_transcript(p,root,3,""))
            self.assertEqual(prepared.read_bytes(),b"prepared fixture")
            recovery.record_transcript(p,root,cues,"")
            self.assertEqual(recovery.load_transcript(p,root,3,""),cues)

if __name__=="__main__":unittest.main()
