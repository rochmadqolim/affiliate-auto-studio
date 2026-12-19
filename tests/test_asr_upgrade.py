"""ASR upgrade regressions; real Small-ID CPU smoke test when model exists."""
from __future__ import annotations
import hashlib, json, os, subprocess, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1]
TEMP=tempfile.TemporaryDirectory(prefix="aas-asr-upgrade-")
DATA=Path(TEMP.name)
os.environ["AAS_DATA_DIR"]=str(DATA)
os.environ["AAS_MODELS_DIR"]=str(DATA/"models")
os.environ["AAS_FFMPEG_THREADS"]="2"
from backend.main import app, EXEC, MODELS, folder, put, now, save_review_files, hotwords_for
from engine.model_catalog import MODELS_CATALOG, model_path, model_ready
from engine.subtitles import transcribe

def wait(client,pid):
    deadline=time.monotonic()+150
    while time.monotonic()<deadline:
        p=client.get("/api/projects/"+pid).json()
        if p["status"] not in {"queued","processing","rendering"}:
            return p
        time.sleep(.2)
    raise AssertionError("Transcription timed out.")

def make_model_stub(name):
    path=model_path(MODELS,name)
    path.mkdir(parents=True,exist_ok=True)
    for f in ("model.bin","tokenizer.json","config.json"):
        (path/f).write_text("test stub",encoding="utf-8")
    return path

class ASRUpgrade(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(model_path(MODELS,"small-id"),MODELS/"faster-whisper-small-id"/"ct2-int8")
        self.assertIn("large-v3-turbo",MODELS_CATALOG)
        self.assertEqual(hotwords_for({"product":"Parfum","vocabulary":"Eau de Parfum, Shopee","problem":"Jangan masukkan seluruh naskah"}),"Parfum, Eau de Parfum, Shopee")
        self.assertFalse(model_ready(MODELS,"medium"))
        make_model_stub("small-id")
        self.assertTrue(model_ready(MODELS,"small-id"))

    def test_retranscribe_preserves_and_invalidates(self):
        make_model_stub("small-id")
        pid="test-retranscribe"
        f=folder(pid); f.mkdir()
        prepared=f/"prepared.mp4"
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i",
                        "color=c=black:s=360x640:r=30:d=3","-f","lavfi","-i","sine=frequency=220:duration=3",
                        "-shortest","-c:v","libx264","-threads","2","-c:a","aac",str(prepared)],check=True)
        original=f/"original.mp4"
        original.write_bytes(prepared.read_bytes())
        hash_before=hashlib.sha256(prepared.read_bytes()).hexdigest()
        p={"id":pid,"created_at":now(),"settings":{"product":"Parfum","problem":"Aroma mudah hilang",
                 "framework":"PAS","model":"small","vocabulary":"","style":"Cinematic Editorial",
                 "caption_mode":"word","motion":True,"auto_zoom":True,"music":None,"music_volume":10},
           "original_name":"original.mp4","original_file":"original.mp4","status":"approved","stage":"review",
           "progress":100,"message":"Subtitle disetujui.","error":None,"duration":3.,
           "cues":[{"start":0.1,"end":2.,"text":"Versi subtitle lama","words":[]}],
           "revision":1,"approved_revision":1,"subtitle_source":"whisper","outputs":[]}
        save_review_files(p,original=True); put(p)
        old_srt=(f/"original.srt").read_bytes()
        old_review=(f/"reviewed.srt").read_bytes()
        new_cues=[{"start":0.2,"end":1.6,"text":"Parfum tahan lama","words":[
            {"start":.2,"end":.6,"text":"Parfum"},{"start":.7,"end":1.0,"text":"tahan"},{"start":1.05,"end":1.6,"text":"lama"}]}]
        with TestClient(app,base_url="http://localhost:8765") as c:
            self.assertIn("small-id",c.get("/api/health").json()["models"])
            self.assertEqual(c.post(f"/api/projects/{pid}/retranscribe",json={"revision":0,"model":"small-id"}).status_code,409)
            self.assertEqual(c.post(f"/api/projects/{pid}/retranscribe",json={"revision":1,"model":"medium"}).status_code,400)
            with patch("backend.main.transcribe_prepared",return_value=new_cues) as infer:
                response=c.post(f"/api/projects/{pid}/retranscribe",json={"revision":1,"model":"small-id","vocabulary":"Eau de Parfum"})
                self.assertEqual(response.status_code,202,response.text)
                result=wait(c,pid)
                self.assertEqual(infer.call_count,1)
            self.assertEqual(result["status"],"needs_review")
            self.assertEqual(result["revision"],2)
            self.assertIsNone(result["approved_revision"])
            self.assertEqual(result["settings"]["model"],"small-id")
            self.assertEqual(result["settings"]["vocabulary"],"Eau de Parfum")
            self.assertEqual(result["cues"],new_cues)
            bid=result["transcript_backups"][0]["id"]
            self.assertEqual(c.get(f"/api/projects/{pid}/transcript-backups/{bid}").content,old_review)
            self.assertEqual((f/"original.srt").read_bytes(),old_srt)
            self.assertEqual(hashlib.sha256(prepared.read_bytes()).hexdigest(),hash_before)
            self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(),hash_before)
            self.assertEqual(c.post(f"/api/projects/{pid}/render",json={"revision":2}).status_code,409)
            approved=c.post(f"/api/projects/{pid}/approve",json={"revision":2}).json()
            self.assertEqual(approved["approved_revision"],2)
            with patch("backend.main.transcribe_prepared",side_effect=RuntimeError("synthetic inference failure")):
                self.assertEqual(c.post(f"/api/projects/{pid}/retranscribe",json={"revision":2,"model":"small-id"}).status_code,202)
                result=wait(c,pid)
            self.assertEqual(result["revision"],2)
            self.assertEqual(result["approved_revision"],2)
            self.assertEqual(result["cues"],new_cues)
            self.assertIn("synthetic inference failure",result["error"])
            self.assertEqual(len(result["transcript_backups"]),1)
            print("API: revision guard, model availability, backup, approval invalidation, failed inference preservation PASS.")

    @unittest.skipUnless(model_ready(ROOT/"models","small-id"),"Download small-id to exercise real CPU inference")
    def test_real_small_id_cpu(self):
        audio=DATA/"synthetic-speech.wav"
        # Flite pronunciation is synthetic and not representative of Indonesian speech.
        # This is an execution/word timestamps smoke test, not an accuracy benchmark.
        try:
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i",
                            "flite=text=Parfum ini tahan lama. Nama produk saya parfum.:voice=kal",
                            "-ar","16000",str(audio)],check=True,capture_output=True)
        except subprocess.CalledProcessError:
            self.skipTest("FFmpeg build has no flite")
        cues=transcribe(audio,model_path(ROOT/"models","small-id"),lambda p,m:None,hotwords="Parfum")
        self.assertTrue(cues,"Small-ID returned no cues on synthesized speech")
        self.assertTrue(any(c["words"] for c in cues),"Missing word timestamps")
        print(f"Small-ID real CPU INT8 inference: {len(cues)} cues, {sum(len(c['words']) for c in cues)} word timestamps. Synthetic speech only.")

if __name__=="__main__":
    try:
        unittest.main()
    finally:
        EXEC.shutdown(wait=True)
        TEMP.cleanup()
