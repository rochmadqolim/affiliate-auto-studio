"""Playback and new-upload limits: real local MP4 plus authenticated HTTP."""
import json
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import main as m, secure_auth as sa, secure_network as net
from engine import video
from engine.upload_validation import validate_source, InvalidSource

class PlaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root=Path(cls.temp.name)
        for length in ("60","60.1","61"):
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=blue:s=64x64:r=10",
                            "-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t",length,
                            "-c:v","libx264","-threads","1","-c:a","aac","-movflags","+faststart",
                            str(cls.root/(length+".mp4"))],check=True)

    def setUp(self):
        self.original_auth,self.original_net=sa.AUTH,net.ACCESS
        auth=sa.AuthStore(self.root/(uuid.uuid4().hex+".sqlite3"));auth.set_pin("591472")
        sa.configure_store(auth);net.configure(net.Access(8765))
        self.addCleanup(sa.configure_store,self.original_auth)
        self.addCleanup(net.configure,self.original_net)
        self.origin={"origin":"http://127.0.0.1:8765"}
        self.client=TestClient(m.app,base_url="http://127.0.0.1:8765",client=("127.0.0.1",12345),follow_redirects=False)
        self.addCleanup(self.client.close)
        self.assertEqual(self.client.post("/auth/login",data={"pin":"591472"},headers=self.origin).status_code,303)
        self.ids=[]
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for pid in self.ids:
            with m.LOCK,m.connect() as con:con.execute("DELETE FROM projects WHERE id=?",(pid,))
            shutil.rmtree(m.folder(pid),ignore_errors=True);shutil.rmtree(m.OUTPUT/pid,ignore_errors=True)
            m.STORAGE.release(pid)
        m.STORAGE.cached=None

    def upload(self,config,content):
        response=self.client.post("/api/projects",data={"config":json.dumps(config)},files={"video":("test.mp4",content,"video/mp4")},headers=self.origin)
        if response.status_code==201:self.ids.append(response.json()["id"])
        return response

    def test_real_duration_boundary(self):
        self.assertEqual(validate_source(self.root/"60.mp4"),60)
        for length in ("60.1","61"):
            with self.assertRaisesRegex(InvalidSource,"maksimal 60 detik"):
                validate_source(self.root/(length+".mp4"))
        with self.assertRaises(InvalidSource):validate_source(self.root/"missing.mp4")

    def test_upload_both_modes_and_reject_without_project(self):
        for config in ({"product":"P","problem":"Q","framework":"AIDA"},{"content_mode":"sharing"}):
            with self.subTest(config=config),patch.object(m.EXEC,"submit") as submit:
                for content in ((self.root/"60.1.mp4").read_bytes(),(self.root/"61.mp4").read_bytes(),b"not a video"):
                    before=set(m.PROJECTS.iterdir());reservations=set(m.STORAGE.reservations)
                    with m.connect() as con:count=con.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
                    self.assertEqual(self.upload(config,content).status_code,422)
                    self.assertEqual(set(m.PROJECTS.iterdir()),before)
                    self.assertEqual(set(m.STORAGE.reservations),reservations)
                    with m.connect() as con:self.assertEqual(con.execute("SELECT COUNT(*) FROM projects").fetchone()[0],count)
                submit.assert_not_called()
                accepted=self.upload(config,(self.root/"60.mp4").read_bytes())
                self.assertEqual(accepted.status_code,201,accepted.text)
                submit.assert_called_once_with(m.process_job,accepted.json()["id"])

    def seed_legacy(self):
        pid=uuid.uuid4().hex;self.ids.append(pid);folder=m.folder(pid);folder.mkdir()
        for name in ("original.mp4","prepared.mp4"):shutil.copyfile(self.root/"61.mp4",folder/name)
        out=m.OUTPUT/pid;out.mkdir();shutil.copyfile(self.root/"61.mp4",out/"final.mp4")
        m.put(dict(id=pid,created_at=m.now(),settings=m.SharingSettings(sharing_title="Legacy",product="Legacy").model_dump(),
                   original_name="old.mp4",original_file="original.mp4",status="error",stage="transcribe",progress=55,
                   message="old",error="old",duration=61.,cues=[],revision=0,approved_revision=None,subtitle_source=None,
                   outputs=[{"id":"out","folder":pid}]))
        return pid

    def test_http_ranges_and_legacy_project(self):
        pid=self.seed_legacy();base="/api/projects/"+pid
        master=m.folder(pid)/"prepared.mp4";data=master.read_bytes()
        before=m.get(pid)
        response=self.client.get(base);self.assertEqual(response.status_code,200)
        meta=response.json()
        self.assertEqual(meta["duration"],61);self.assertEqual(response.headers["cache-control"],"no-store")
        url=base+"/preview?variant=prepared.mp4&version="+meta["preview_version"]
        r=self.client.get(url,headers={"Range":"bytes=0-1"})
        self.assertEqual((r.status_code,r.content),(206,data[:2]))
        self.assertEqual(r.headers["content-range"],f"bytes 0-1/{len(data)}")
        self.assertEqual(r.headers["content-length"],"2")
        self.assertEqual(r.headers["accept-ranges"],"bytes")
        self.assertEqual(r.headers["cache-control"],"private, no-cache, must-revalidate")
        self.assertEqual(r.headers["vary"],"Cookie")
        etag=r.headers["etag"]
        for spec,expected in (("bytes=2-10",data[2:11]),("bytes=-7",data[-7:]),(f"bytes={len(data)-16}-",data[-16:])):
            r=self.client.get(url,headers={"Range":spec,"If-Range":etag})
            self.assertEqual((r.status_code,r.content),(206,expected))
        r=self.client.head(url);self.assertEqual((r.status_code,r.content),(200,b""));self.assertEqual(int(r.headers["content-length"]),len(data))
        r=self.client.get(url,headers={"Range":f"bytes={len(data)}-"})
        self.assertEqual(r.status_code,416);self.assertEqual(r.headers["content-range"],f"bytes */{len(data)}")
        r=self.client.get(url,headers={"Range":"bytes=0-1","If-Range":'"stale"'})
        self.assertEqual((r.status_code,r.content),(200,data))
        r=self.client.get(url,headers={"If-None-Match":etag});self.assertEqual((r.status_code,r.content),(304,b""))
        self.assertEqual(self.client.get(base+"/preview?variant=prepared.mp4&version=wrong").status_code,404)
        proxy=video.preview_path(master,480);proxy.write_bytes(b"proxy representation")
        proxy_meta=self.client.get(base).json();self.assertEqual(proxy_meta["preview_variant"],proxy.name)
        proxy_url=base+"/preview?variant="+proxy.name+"&version="+proxy_meta["preview_version"]
        r=self.client.get(proxy_url,headers={"Range":"bytes=0-4"})
        self.assertEqual((r.status_code,r.content),(206,b"proxy"));self.assertNotEqual(r.headers["etag"],etag)
        self.assertEqual(self.client.get(url,headers={"Range":"bytes=0-1"}).content,data[:2])
        self.assertEqual(self.client.get(base+"/preview",headers={"Range":"bytes=0-1"}).content,data[:2])
        proxy.unlink();self.assertEqual(self.client.get(proxy_url).status_code,404)
        r=self.client.get(base+"/outputs/out/video",headers={"Range":"bytes=0-1"})
        self.assertEqual((r.status_code,r.content),(206,data[:2]))
        self.assertEqual(m.get(pid),before)
        with patch.object(m.EXEC,"submit") as submit:
            r=self.client.post(base+"/retry",headers=self.origin)
            self.assertEqual(r.status_code,202,r.text);submit.assert_called_once_with(m.process_job,pid)
        self.client.post("/auth/logout",headers=self.origin)
        r=self.client.get(url,headers={"If-None-Match":etag})
        self.assertEqual(r.status_code,401);self.assertEqual(r.headers["cache-control"],"no-store")

if __name__=="__main__":unittest.main()
