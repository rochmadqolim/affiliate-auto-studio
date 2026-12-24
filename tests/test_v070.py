import copy, tempfile, unittest, subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from engine.video_cover import VideoCover, append_graph, output_captions, added_seconds
from engine.creative import analyze, build_ass
from engine.video import run_ffmpeg, probe
from pydantic import ValidationError

class CoverTests(unittest.TestCase):
    def test_contract_and_clean_opening(self):
        self.assertEqual(VideoCover().model_dump(),dict(enabled=False,type="overlay",duration=1.5,transition="cut"))
        with self.assertRaises(ValidationError):VideoCover(duration=0.2)
        cues=[dict(start=0,end=1,text="Produk X"),dict(start=1,end=2.5,text="Kulit kering"),dict(start=4,end=5,text="Cek detail produk")]
        d=analyze(copy.deepcopy(cues),"Produk X","Kulit kering","PAS","Cinematic Editorial",6)
        settings=dict(style="Cinematic Editorial",caption_mode="phrase",motion=True,auto_zoom=True)
        ass=build_ass(d,settings)
        accents=[x for x in ass.splitlines() if ",Accent," in x]
        self.assertFalse(any("Produk X" in x or "Kulit kering" in x for x in accents))
        self.assertTrue(any("Cek detail produk" in x for x in accents))
        self.assertTrue(any(e["zoom"] for e in d["events"]))
        for kind in ("static","motion","overlay"):
            c={"video_cover":dict(enabled=True,type=kind)}
            self.assertEqual(output_captions(cues,c)[0]["start"],added_seconds(c))
        self.assertEqual(cues[0]["start"],0)

    def test_all_six_real_ffmpeg_combinations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/"source.mp4"
            subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","color=blue:s=180x320:r=30:d=2","-f","lavfi","-i","sine=frequency=220:sample_rate=48000:duration=2","-t","2","-c:v","libx264","-threads","1","-c:a","aac",str(source)],check=True)
            still=root/"cover.png";Image.new("RGB",(180,320),"red").save(still)
            overlay=root/"overlay.png";im=Image.new("RGBA",(180,320));ImageDraw.Draw(im).rectangle((0,0,89,319),fill="red");im.save(overlay)
            def rgb(path,t,x):
                raw=subprocess.check_output(["ffmpeg","-hide_banner","-loglevel","error","-ss",str(t),"-i",str(path),"-vf","format=rgb24","-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
                i=(160*180+x)*3
                return tuple(raw[i:i+3])
            for kind in ("static","motion","overlay"):
                for transition in ("cut","fade"):
                    with self.subTest(kind=kind,transition=transition):
                        settings={"video_cover":dict(enabled=True,type=kind,duration=1.5,transition=transition)}
                        args=["-i",str(source)]
                        graph=["[0:v]setpts=PTS-STARTPTS[v0]","[0:a]aresample=48000,asetpts=PTS-STARTPTS[a0]"]
                        v,a,total=append_graph(args,graph,"[v0]","[a0]",settings,2,overlay if kind=="overlay" else still,1,180,320)
                        name=kind+transition+".mp4"
                        run_ffmpeg(args+["-filter_complex",";".join(graph),"-map",v,"-map",a,"-t",str(total),"-c:v","libx264","-threads","1","-preset","ultrafast","-pix_fmt","yuv420p","-c:a","aac",name],root,total)
                        f=root/name
                        meta=probe(f)
                        streams={s["codec_type"]:s for s in meta["streams"]}
                        self.assertAlmostEqual(float(streams["video"]["duration"]),total,delta=.04)
                        self.assertAlmostEqual(float(streams["audio"]["duration"]),total,delta=.05)
                        # Technical tone fixture: prefix must contain silence,
                        # while original narration signal remains after the join.
                        import array
                        def peak(t):
                            raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(t),"-i",str(f),"-t","0.1","-vn","-f","s16le","pipe:1"])
                            return max(map(abs,array.array("h",raw)),default=0)
                        self.assertGreater(peak(1.7),500)
                        if kind!="overlay":self.assertLess(peak(.2),50)
                        else:self.assertGreater(peak(.2),500)
                        self.assertGreater(rgb(f,.2,40)[0],180)
                        if kind=="overlay":self.assertGreater(rgb(f,.2,140)[2],180)
                        self.assertGreater(rgb(f,1.6,40)[2],180)
                        if transition=="fade":
                            r,g,b=rgb(f,1.35,40)
                            self.assertGreater(r,45);self.assertGreater(b,45)

class ProjectCoverTests(unittest.TestCase):
    def test_saved_config_preview_and_real_render_both_modes(self):
        # Reuse isolated API fixture and real 1080p prepared media.
        from tests.test_v052 import ThumbnailStudioTests
        from backend.main import get,put,render_job,OUTPUT
        from engine.video import probe
        fixture=ThumbnailStudioTests("test_save_revision_and_final_bytes")
        from tests import test_v025
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from backend import secure_network as net, secure_auth as sa
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        auth=sa.AuthStore(Path(tmp.name)/"auth.sqlite3");auth.set_pin("591472")
        sa.configure_store(auth);net.configure(net.Access(8765))
        def authenticated(app,*args,**kwargs):
            async def local(scope,receive,send):
                if scope["type"]=="http":scope={**scope,"client":("127.0.0.1",54321),"server":("127.0.0.1",8765)}
                await app(scope,receive,send)
            client=TestClient(local,base_url="http://127.0.0.1:8765")
            self.assertEqual(client.post("/auth/login",data={"pin":"591472"},headers={"origin":"http://127.0.0.1:8765"},follow_redirects=False).status_code,303)
            return client
        with patch.object(test_v025,"TestClient",authenticated):fixture.setUp()
        p=get(fixture.pid); p["duration"]=2
        p["cues"]=[dict(start=.2,end=1.2,text="Test cover",words=[])]
        put(p)
        source=fixture.fixture.f/"prepared.mp4"
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","color=blue:s=1080x1920:r=30:d=2","-f","lavfi","-i","sine=frequency=220:sample_rate=48000:duration=2","-t","2","-c:v","libx264","-threads","2","-preset","ultrafast","-c:a","aac",str(source)],check=True)
        d=fixture.design()
        c=dict(enabled=True,type="overlay",duration=1.5,transition="fade")
        body={**fixture.body(d),"video_cover":c}
        r=fixture.client.put(fixture.url,json=body)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(fixture.client.get(fixture.url).json()["video_cover"],c)
        self.assertEqual(fixture.client.put(fixture.url,json=body).status_code,409)
        r=fixture.client.get(fixture.url+"/video-preview?revision=1")
        self.assertEqual(r.status_code,200,r.text[:200] if r.status_code!=200 else "")
        self.assertIn("video/mp4",r.headers["content-type"])
        render_job(fixture.pid)
        p=get(fixture.pid);self.assertEqual(p["status"],"rendered",p.get("error"))
        o=p["outputs"][-1];self.assertEqual(o["duration"],2)
        self.assertTrue((OUTPUT/o["folder"]/o["cover_filename"]).is_file())
        c=dict(enabled=True,type="static",duration=1.5,transition="fade")
        p["settings"].update(content_mode="sharing",framework="Sharing",sharing_profile="cinematic_editorial",video_cover=c)
        put(p)
        render_job(fixture.pid)
        p=get(fixture.pid);self.assertEqual(p["status"],"rendered",p.get("error"))
        o=p["outputs"][-1];self.assertEqual(o["duration"],3.5)
        streams=probe(OUTPUT/o["folder"]/o["video_filename"])["streams"]
        for stream in streams:
            self.assertAlmostEqual(float(stream["duration"]),3.5,delta=.05)
        self.assertIn("00:00:01,700",(OUTPUT/o["folder"]/"reviewed.srt").read_text())

if __name__=="__main__":unittest.main()
