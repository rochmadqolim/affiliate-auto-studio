"""Compact live cover layers, revision safety, no video re-encoding."""
import io,tempfile,unittest,uuid
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from fastapi.testclient import TestClient

class LayerTests(unittest.TestCase):
    def setUp(self):
        from backend import main as m,secure_auth as sa,secure_network as net
        from engine.thumbnail_studio import make
        self.m=m;self.pid=uuid.uuid4().hex;self.f=m.folder(self.pid);self.f.mkdir()
        root=self.f/"smart_thumbnail";root.mkdir()
        ident="c"*32;Image.new("RGB",(540,960),"#224466").save(root/(ident+".png"))
        (self.f/"prepared.mp4").write_bytes(b"unchanged media fixture")
        self.authdir=tempfile.TemporaryDirectory();self.addCleanup(self.authdir.cleanup)
        auth=sa.AuthStore(Path(self.authdir.name)/"auth.sqlite3");auth.set_pin("591472")
        previous=(sa.AUTH,net.ACCESS);sa.configure_store(auth);net.configure(net.Access(8765))
        self.addCleanup(sa.configure_store,previous[0]);self.addCleanup(net.configure,previous[1])
        settings=m.Settings(product="Test",problem="Test").model_dump()
        settings["thumbnail_studio"]=make("Triple Impact","Cover Demo",source="upload",time=0,upload=ident).model_dump()
        settings["video_cover"]=dict(enabled=True,type="overlay",duration=1.5,transition="fade")
        p=dict(id=self.pid,created_at=m.now(),settings=settings,original_name="demo.mp4",original_file="demo.mp4",
               status="approved",stage="review",progress=100,message="OK",error=None,duration=60.,cues=[dict(start=.1,end=1.5,text="Cover Demo",words=[])],
               revision=1,approved_revision=1,subtitle_source="reviewed",outputs=[],thumbnail_revision=3)
        m.put(p);self.addCleanup(self.cleanup)
        async def local(scope,receive,send):
            if scope["type"]=="http":scope={**scope,"client":("127.0.0.1",54321),"server":("127.0.0.1",8765)}
            await m.app(scope,receive,send)
        self.client=TestClient(local,base_url="http://127.0.0.1:8765")
        self.url=f"/api/projects/{self.pid}/smart/studio/video-layer?revision="
        self.assertEqual(self.client.get(self.url+"3").status_code,401)
        self.assertEqual(self.client.post("/auth/login",data={"pin":"591472"},headers={"origin":"http://127.0.0.1:8765"},follow_redirects=False).status_code,303)

    def cleanup(self):
        import shutil
        with self.m.LOCK,self.m.connect() as con:con.execute("DELETE FROM projects WHERE id=?",(self.pid,))
        shutil.rmtree(self.f,ignore_errors=True)

    def test_layers_both_modes_alpha_and_no_encoding(self):
        for mode in ("affiliate","sharing"):
            for kind in ("overlay","static","motion"):
                with self.subTest(mode=mode,kind=kind):
                    p=self.m.get(self.pid)
                    p["settings"]["content_mode"]=mode
                    p["settings"]["video_cover"]["type"]=kind
                    self.m.put(p)
                    with patch("engine.video.run_ffmpeg",side_effect=AssertionError("Do not encode video")) as encode:
                        r=self.client.get(self.url+"3")
                    self.assertEqual(r.status_code,200,r.text[:250] if r.status_code!=200 else "")
                    self.assertEqual(r.headers["cache-control"],"no-store")
                    im=Image.open(io.BytesIO(r.content))
                    self.assertEqual(im.size,(540,960))
                    if kind=="overlay":
                        self.assertEqual(r.headers["content-type"],"image/png")
                        self.assertEqual(im.mode,"RGBA");self.assertEqual(im.getpixel((0,0))[3],0)
                        self.assertGreater(im.getchannel("A").getextrema()[1],0)
                    else:self.assertEqual(r.headers["content-type"],"image/jpeg")
                    encode.assert_not_called()
                    self.assertEqual(self.m.get(self.pid)["thumbnail_revision"],3)
        self.assertEqual((self.f/"prepared.mp4").read_bytes(),b"unchanged media fixture")

    def test_stale_revision_disabled_and_busy(self):
        self.assertEqual(self.client.get(self.url+"2").status_code,409)
        p=self.m.get(self.pid);p["settings"]["video_cover"]["enabled"]=False;self.m.put(p)
        self.assertEqual(self.client.get(self.url+"3").status_code,422)
        p["settings"]["video_cover"]["enabled"]=True;p["status"]="rendering";self.m.put(p)
        self.assertEqual(self.client.get(self.url+"3").status_code,409)

if __name__=="__main__":unittest.main()
