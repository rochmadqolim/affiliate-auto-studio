"""Performance/recovery regressions. Real FFmpeg; Whisper inference mocked."""
import copy
import json
import os
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from engine import resources as r, video
from backend import processing_recovery as recovery

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        from backend import main
        self.m=main
        self.pid=uuid.uuid4().hex
        self.root=main.folder(self.pid);self.root.mkdir()
        self.p={"id":self.pid,"created_at":main.now(),"settings":main.SharingSettings(sharing_title="Test",cut_mode="off").model_dump(),
                "original_name":"sample.mp4","original_file":"original.mp4","status":"error","stage":"transcribe",
                "message":r.memory_message("small-id",1195*r.MIB),"error":r.memory_message("small-id",1195*r.MIB),
                "progress":55,"duration":2.,"cues":[],"revision":0,"approved_revision":None,"subtitle_source":None,"outputs":[]}
        (self.root/"original.mp4").write_bytes(b"source")
        main.put(self.p)
        self.addCleanup(self.cleanup)
    def cleanup(self):
        import shutil
        with self.m.LOCK,self.m.connect() as con:con.execute("DELETE FROM projects WHERE id=?",(self.pid,))
        shutil.rmtree(self.root,ignore_errors=True)
        self.m.STORAGE.release(self.pid)
    def media(self):
        original=self.root/"original.mp4"
        subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=blue:s=180x320:r=30:d=2","-f","lavfi","-i","sine=frequency=220:duration=2","-t","2","-c:v","libx264","-threads","2","-c:a","aac",str(original)],check=True)
        return video.prepare(original,self.root,self.p["settings"],lambda *a:None)
    def test_legacy_error_live_projection_read_only(self):
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,1195*r.MIB)):
            low=self.m.public(self.m.get(self.pid))
        self.assertEqual(low["status"],"waiting_memory")
        self.assertFalse(low["recovery"]["retry"])
        self.assertIn("1195 MB",low["message"])
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,1600*r.MIB)):
            high=self.m.public(self.m.get(self.pid))
        self.assertEqual(high["status"],"ready_to_retry")
        self.assertTrue(high["recovery"]["retry"])
        self.assertIn("1600 MB",high["message"])
        self.assertNotIn("1195 MB",high["message"])
        self.assertEqual(self.m.get(self.pid)["error"],self.p["error"])
        self.assertEqual(self.m.get(self.pid)["status"],"error")
        self.assertEqual(self.m.get(self.pid)["updated_at"],self.p["updated_at"])
    def test_memory_constrained_thread_caps(self):
        profile=r.choose_profile(4*r.GIB,1300*r.MIB,8)
        self.assertEqual((profile.name,profile.whisper_threads,profile.ffmpeg_threads),("eco",1,1))
        self.assertEqual(r.choose_profile(4*r.GIB,1800*r.MIB,8).whisper_threads,2)
    def test_missing_model_preserves_manual_import_path(self):
        self.media()
        with patch.object(self.m,"model_ready",return_value=False),patch.object(r,"memory_bytes",return_value=(4*r.GIB,1800*r.MIB)):
            self.m.process_job(self.pid)
        p=self.m.get(self.pid)
        self.assertEqual(p["stage"],"transcribe")
        self.assertEqual(p["status"],"error")
        self.assertTrue(self.m.public(p)["has_preview"])
        self.assertIn("belum tersedia",p["error"])
    def test_preflight_before_heavy_work(self):
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,1195*r.MIB)),patch.object(self.m,"model_ready",return_value=True),patch.object(self.m,"prepare") as prep,patch.object(self.m,"transcribe_prepared") as asr:
            self.m.process_job(self.pid)
        prep.assert_not_called();asr.assert_not_called()
        p=self.m.get(self.pid)
        self.assertEqual(p["memory_stage"],"small-id")
        self.assertEqual(p["status"],"error")
        self.assertEqual(p["processing_report"]["stages"][0]["name"],"preflight")
        self.assertTrue((self.root/"original.mp4").exists())
        self.assertNotIn(self.pid,self.m.STORAGE.reservations)
    def test_legacy_prepared_retry_and_deferred_preview(self):
        prepared=self.media();old=prepared.read_bytes()
        cues=[{"start":.2,"end":1.2,"text":"Halo dunia","words":[]}]
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,1800*r.MIB)),patch.object(self.m,"model_ready",return_value=True),patch.object(self.m,"prepare") as prep,patch.object(self.m,"transcribe_prepared",return_value=cues) as asr,patch.object(self.m.EXEC,"submit") as submit:
            self.m.process_job(self.pid)
        prep.assert_not_called();asr.assert_called_once()
        submit.assert_called_once_with(self.m.deferred_preview,self.pid)
        p=self.m.get(self.pid)
        self.assertEqual(p["status"],"needs_review")
        self.assertIsNone(p["error"])
        self.assertEqual(p["cues"],cues)
        self.assertTrue(p["processing_report"]["ok"])
        self.assertEqual(prepared.read_bytes(),old)
        self.assertTrue((self.root/"original.srt").exists())
        self.assertFalse((self.root/"processing_checkpoint.json").exists())
    def test_retry_checkpoint_after_failed_review_save(self):
        self.media()
        cues=[{"start":.2,"end":1.2,"text":"Halo dunia","words":[]}]
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,1800*r.MIB)),patch.object(self.m,"model_ready",return_value=True),patch.object(self.m,"transcribe_prepared",return_value=cues),patch.object(self.m,"save_review_files",side_effect=OSError("simulated disk failure")):
            self.m.process_job(self.pid)
        self.assertTrue((self.root/"processing_checkpoint.json").is_file())
        self.assertEqual(self.m.get(self.pid)["status"],"error")
        with patch.object(r,"memory_bytes",return_value=(4*r.GIB,900*r.MIB)),patch.object(self.m,"prepare") as prep,patch.object(self.m,"transcribe_prepared") as asr,patch.object(self.m.EXEC,"submit"):
            self.m.process_job(self.pid)
        prep.assert_not_called();asr.assert_not_called()
        self.assertEqual(self.m.get(self.pid)["status"],"needs_review")
    def test_bad_checkpoint_not_reused(self):
        self.media();recovery.record_prepared(self.p,self.root)
        self.assertIsNotNone(recovery.prepared_duration(self.p,self.root))
        with (self.root/"original.mp4").open("ab") as f:f.write(b"changed")
        self.assertIsNone(recovery.prepared_duration(self.p,self.root))
    def test_retry_auth_and_queue(self):
        import httpx,asyncio
        from backend import secure_auth as sa,secure_network as net
        with tempfile.TemporaryDirectory() as tmp:
            oldauth,oldaccess=sa.AUTH,net.ACCESS
            auth=sa.AuthStore(Path(tmp)/"auth.sqlite3");auth.set_pin("591472")
            sa.configure_store(auth);net.configure(net.Access(8765))
            async def run():
                origin={"origin":"http://127.0.0.1:8765"}
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self.m.app,client=("127.0.0.1",12345)),base_url="http://127.0.0.1:8765") as c:
                    url="/api/projects/"+self.pid
                    self.assertEqual((await c.get(url)).status_code,401)
                    self.assertEqual((await c.post("/auth/login",data={"pin":"591472"},headers=origin)).status_code,303)
                    with patch.object(r,"memory_bytes",return_value=(4*r.GIB,1600*r.MIB)),patch.object(self.m.EXEC,"submit") as submit:
                        self.assertEqual((await c.get(url)).json()["status"],"ready_to_retry")
                        self.assertEqual((await c.get("/api/projects")).json()[0]["status"],"ready_to_retry")
                        submit.assert_not_called()
                        self.assertEqual((await c.post(url+"/retry",headers=origin)).status_code,202)
                        self.assertEqual((await c.post(url+"/retry",headers=origin)).status_code,409)
                        submit.assert_called_once_with(self.m.process_job,self.pid)
            try:asyncio.run(run())
            finally:sa.configure_store(oldauth);net.configure(oldaccess)

if __name__=="__main__":unittest.main()
