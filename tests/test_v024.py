"""Delete Project safety and compatibility; all files in isolated test data."""
import unittest, threading, uuid
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
from tests.test_visuals import SETTINGS,CUES,TEMP
from backend.main import app,put,folder,now,get,OUTPUT,PROJECTS,LOG_HANDLER,VISUAL_LOCK,connect

class DeleteTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app,base_url="http://127.0.0.1:8765")
        self.pid="delete-"+uuid.uuid4().hex
        self.out=OUTPUT/("output-"+uuid.uuid4().hex)
        self.out.mkdir()
        (self.out/"final.mp4").write_bytes(b"final")
        (self.out/"cover.jpg").write_bytes(b"cover")
        self.project=folder(self.pid);self.project.mkdir()
        (self.project/"original.mp4").write_bytes(b"original")
        (self.project/"reviewed.srt").write_text("review")
        self.data={"id":self.pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"rendered","stage":"done","message":"done","error":None,"progress":100,"duration":15.0,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[{"id":"1","folder":self.out.name,"revision":3,"created_at":now(),"has_cover":True}]}
        put(self.data)
        self.url="/api/projects/"+self.pid
    def test_default_retains_outputs_and_refreshes_list(self):
        r=self.client.delete(self.url);self.assertEqual(r.status_code,200,r.text)
        self.assertFalse(self.project.exists())
        self.assertEqual((self.out/"final.mp4").read_bytes(),b"final")
        self.assertEqual((self.out/"cover.jpg").read_bytes(),b"cover")
        self.assertEqual(self.client.get(self.url).status_code,404)
        self.assertFalse(any(p["id"]==self.pid for p in self.client.get("/api/projects").json()))
        self.assertEqual(self.client.delete(self.url).status_code,404)
        self.assertIn("delete complete project="+self.pid, (LOG_HANDLER.directory/(LOG_HANDLER.day.isoformat()+".log")).read_text())
    def test_explicit_output_deletion(self):
        other=OUTPUT/"unrelated";other.mkdir(exist_ok=True)
        r=self.client.delete(self.url+"?delete_outputs=true");self.assertEqual(r.status_code,200,r.text)
        self.assertFalse(self.project.exists());self.assertFalse(self.out.exists());self.assertTrue(other.exists())
    def test_busy_guard(self):
        for state in ("queued","processing","rendering"):
            put({**self.data,"status":state})
            self.assertEqual(self.client.delete(self.url+"?delete_outputs=true").status_code,409)
            self.assertTrue(self.project.exists());self.assertTrue(self.out.exists())
    def test_visual_guard(self):
        with VISUAL_LOCK:
            self.assertEqual(self.client.delete(self.url).status_code,409)
        self.assertTrue(self.project.exists())
    def test_unsafe_path(self):
        for bad in ("../outside","/tmp","..","C:\\data","x/../y","x."):
            put({**self.data,"outputs":[{"folder":bad}]})
            self.assertEqual(self.client.delete(self.url+"?delete_outputs=true").status_code,409)
            self.assertTrue(self.project.exists())
    def test_symlink_target(self):
        self.project.rename(self.project.with_name(self.pid+"-actual"))
        actual=self.project.with_name(self.pid+"-actual")
        try:self.project.symlink_to(actual,target_is_directory=True)
        except OSError:self.skipTest("symlink not available")
        self.assertEqual(self.client.delete(self.url).status_code,409)
        self.assertTrue((actual/"original.mp4").exists())
    def test_shared_outputs(self):
        put({**self.data,"id":self.pid+"-other"})
        self.assertEqual(self.client.delete(self.url+"?delete_outputs=true").status_code,409)
        self.assertTrue(self.project.exists());self.assertTrue(self.out.exists())
    def test_move_failure_rolls_back(self):
        original=Path.rename
        def fail(path,dest):
            if path==self.out:raise PermissionError("locked output")
            return original(path,dest)
        with patch.object(Path,"rename",fail):
            self.assertEqual(self.client.delete(self.url+"?delete_outputs=true").status_code,409)
        self.assertEqual((self.project/"original.mp4").read_bytes(),b"original")
        self.assertTrue(self.out.exists());self.assertEqual(get(self.pid)["approved_revision"],3)
    def test_database_failure_rolls_back_all_moves(self):
        with connect() as con:
            con.execute("CREATE TRIGGER reject_delete BEFORE DELETE ON projects BEGIN SELECT RAISE(ABORT, 'injected db failure'); END")
        try:
            self.assertEqual(self.client.delete(self.url+"?delete_outputs=true").status_code,409)
            self.assertTrue((self.project/"original.mp4").exists())
            self.assertTrue((self.out/"cover.jpg").exists())
            self.assertEqual(get(self.pid)["approved_revision"],3)
        finally:
            with connect() as con:con.execute("DROP TRIGGER reject_delete")
    def test_cleanup_failure_reported(self):
        with patch("backend.main.shutil.rmtree",side_effect=PermissionError("locked")):
            r=self.client.delete(self.url)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(r.json()["cleanup_pending"]),1)
        self.assertTrue(Path(r.json()["cleanup_pending"][0]).exists())
        self.assertEqual(self.client.get(self.url).status_code,404)
    def test_missing_folder(self):
        import shutil
        shutil.rmtree(self.project)
        self.assertEqual(self.client.delete(self.url).status_code,200)
        self.assertTrue(self.out.exists())

if __name__=="__main__":unittest.main()
