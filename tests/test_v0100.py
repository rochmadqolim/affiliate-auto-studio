"""Manual framing contract, persistence, pixel geometry and actual FFmpeg final render."""
import tempfile, subprocess, unittest, uuid
from pathlib import Path
from PIL import Image, ImageDraw
from pydantic import ValidationError
from fastapi import HTTPException
from engine import framing
from engine.creative import analyze,render,video_filters
from engine.video import probe

class GeometryTests(unittest.TestCase):
    def test_geometry_all_scales_and_extremes(self):
        for s in range(100,151):
            for x in (-25,0,25):
                for y in (-25,0,25):
                    f=framing.normalize(dict(scale=s,x=x,y=y))
                    w,h,l,t=framing.geometry(f)
                    self.assertEqual(w*16,h*9)
                    self.assertTrue(1080<=w<=1620 and 1920<=h<=2880)
                    self.assertTrue(0<=l<=w-1080 and 0<=t<=h-1920)
                    self.assertEqual((w%2,h%2,l%2,t%2),(0,0,0,0))
    def test_identity_and_sharing(self):
        self.assertEqual(framing.filters({}),[])
        self.assertEqual(framing.filters(dict(content_mode="sharing",framing=dict(scale=150,x=25,y=25))),[])
    def test_invalid(self):
        for v in (dict(scale=151),dict(x=26),dict(y=float("nan")),dict(x=float("inf"))):
            with self.assertRaises(ValidationError):framing.normalize(v)
    def test_zoom_cap_and_subtitle_order(self):
        s=dict(style="Dynamic UGC",motion=True,auto_zoom=True,framing=dict(scale=140,x=20,y=0))
        d={"captions":[],"zoom_events":[dict(start=0,end=2,zoom=.12,anchor_x=.5,anchor_y=.5)]}
        z=framing.limit_zoom(d["zoom_events"],s)[0]["zoom"]
        self.assertLessEqual(framing.geometry(framing.config(s))[0]/1080*(1+z),1.5+1e-9)
        vf=video_filters(d,s)
        self.assertTrue(vf[0].startswith("scale="));self.assertTrue(vf[1].startswith("crop="))
        self.assertIn("zoompan=",",".join(vf));self.assertEqual(vf[-1],"ass=motion.ass")
        self.assertEqual(framing.limit_zoom(d["zoom_events"],{**s,"framing":{"scale":150}})[0]["zoom"],0)
    def test_actual_render_overlay_and_crop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/"source.mp4"
            # Four quadrants of non-black synthetic source; an overlay at the edge.
            pic=Image.new("RGB",(1080,1920),"#008000");draw=ImageDraw.Draw(pic)
            draw.rectangle((540,0,1080,960),fill="#0000ff")
            draw.rectangle((0,960,540,1920),fill="#ff0000")
            draw.rectangle((540,960,1080,1920),fill="#ffff00");pic.save(root/"source.png")
            subprocess.run(["ffmpeg","-v","error","-y","-loop","1","-framerate","30","-i",str(root/"source.png"),"-f","lavfi","-i","sine=frequency=220:sample_rate=48000","-t","1","-c:v","libx264","-threads","2","-pix_fmt","yuv420p","-c:a","aac",str(src)],check=True)
            overlay=Image.new("RGBA",(1080,1920));ImageDraw.Draw(overlay).rectangle((0,0,100,100),fill="#ffffff");overlay.save(root/"overlay.png")
            s=dict(product="Demo",problem="Demo",framework="PAS",style="Minimalist",caption_mode="phrase",motion=False,auto_zoom=False,music=None,music_volume=10,framing=dict(scale=150,x=25,y=-25),video_cover=dict(enabled=True,type="overlay",duration=.5,transition="cut"))
            d=analyze([dict(start=.6,end=.95,text="Demo",words=[])],"Demo","Demo","PAS","Minimalist",1.)
            out=render(src,root/"out",d,s,1.,None,None,root/"overlay.png")
            streams={v["codec_type"]:v for v in probe(out)["streams"]}
            self.assertEqual((streams["video"]["width"],streams["video"]["height"],streams["video"]["r_frame_rate"]),(1080,1920,"30/1"))
            self.assertAlmostEqual(float(streams["video"]["duration"]),1.,delta=.04)
            self.assertAlmostEqual(float(streams["audio"]["duration"]),1.,delta=.05)
            def frame(at):
                raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(at),"-i",str(out),"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"])
                return Image.frombytes("RGB",(1080,1920),raw)
            a=frame(.1);b=frame(.55)
            self.assertTrue(min(a.getpixel((40,40)))>220) # overlay not transformed
            self.assertLess(b.getpixel((40,40))[0],50) # overlay absent, green source
            # At x=700 rather than x=540 the vertical quadrant boundary moved right.
            self.assertGreater(b.getpixel((700,100))[1],90)
            self.assertGreater(b.getpixel((950,100))[2],180)
            for x in (2,1077):
                for y in (2,1917):self.assertGreater(max(b.getpixel((x,y))),80)

class SaveTests(unittest.TestCase):
    def test_save_isolated_and_conflicts(self):
        from backend import main as m
        pid=uuid.uuid4().hex;f=m.folder(pid);f.mkdir()
        try:
            settings=m.Settings(product="Fixture",problem="Test").model_dump()
            p=dict(id=pid,created_at=m.now(),settings=settings,original_name="demo.mp4",original_file="demo.mp4",status="approved",stage="review",progress=100,message="OK",error=None,duration=1.,cues=[dict(start=0,end=.9,text="Demo")],revision=2,approved_revision=2,outputs=[],visual_revision=3)
            (f/"prepared.mp4").write_bytes(b"fixture")
            m.put(p)
            self.assertEqual(m.get_framing(pid)["framing"],{"scale":100,"x":0,"y":0})
            def req(version=0,revision=2):return m.FramingRequest(revision=revision,framing_revision=version,framing={"scale":120,"x":25,"y":-25})
            # Exercise actual authenticated HTTP path as well as direct guards.
            from backend import secure_auth as sa,secure_network as net
            from fastapi.testclient import TestClient
            with tempfile.TemporaryDirectory() as authdir:
                auth=sa.AuthStore(Path(authdir)/"auth.sqlite3");auth.set_pin("591472")
                previous=(sa.AUTH,net.ACCESS)
                sa.configure_store(auth);net.configure(net.Access(8765))
                try:
                    async def local(scope,receive,send):
                        if scope["type"]=="http":scope={**scope,"client":("127.0.0.1",54321),"server":("127.0.0.1",8765)}
                        await m.app(scope,receive,send)
                    client=TestClient(local,base_url="http://127.0.0.1:8765")
                    url=f"/api/projects/{pid}/framing";headers={"origin":"http://127.0.0.1:8765"}
                    self.assertEqual(client.get(url).status_code,401)
                    self.assertEqual(client.post("/auth/login",data={"pin":"591472"},headers=headers,follow_redirects=False).status_code,303)
                    self.assertEqual(client.put(url,json={"revision":2,"framing_revision":0,"framing":{"scale":151}},headers=headers).status_code,422)
                    response=client.put(url,json=req().model_dump(),headers=headers)
                    self.assertEqual(response.status_code,200,response.text)
                    saved=response.json()
                    self.assertEqual(client.get(url).json(),saved)
                    self.assertEqual(client.put(url,json=req().model_dump(),headers=headers).status_code,409)
                finally:sa.configure_store(previous[0]);net.configure(previous[1])
            self.assertEqual(saved,dict(framing=dict(scale=120,x=10.,y=-10.),framing_revision=1))
            after=m.get(pid)
            self.assertEqual(after["approved_revision"],2);self.assertEqual(after["visual_revision"],3);self.assertEqual(after["cues"],p["cues"])
            self.assertEqual((f/"prepared.mp4").read_bytes(),b"fixture")
            for request in (req(),req(1,1)):
                with self.assertRaises(HTTPException):m.save_framing(pid,request)
            with self.assertRaises(HTTPException):m.start_render(pid,m.Approval(revision=2,visual_revision=3,framing_revision=0))
            after["settings"]["content_mode"]="sharing";m.put(after)
            with self.assertRaises(HTTPException):m.save_framing(pid,req(1))
            after["settings"]["content_mode"]="affiliate";after["status"]="rendering";m.put(after)
            with self.assertRaises(HTTPException):m.save_framing(pid,req(1))
        finally:
            import shutil
            with m.LOCK,m.connect() as con:con.execute("DELETE FROM projects WHERE id=?",(pid,))
            shutil.rmtree(f,ignore_errors=True)
if __name__=="__main__":unittest.main()
