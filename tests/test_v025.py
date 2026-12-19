"""Smart designer API, renderer, fonts, reference, cache and legacy guards."""
import base64,io,os,shutil,unittest,uuid
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
import numpy as np
from fastapi.testclient import TestClient
from tests.test_visuals import TEMP,CUES,SETTINGS,ff
from backend.main import app,folder,put,now,get,MODELS
from engine import smart_thumbnail as st
from engine.visual_fonts import font_path

class SmartTests(unittest.TestCase):
    def setUp(self):
        self.pid="smart-"+uuid.uuid4().hex;self.f=folder(self.pid);self.f.mkdir()
        self.client=TestClient(app,base_url="http://localhost:8765");self.url="/api/projects/"+self.pid+"/smart"
        put({"id":self.pid,"created_at":now(),"settings":SETTINGS.copy(),"original_name":"sample.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved","error":None,"progress":100,"duration":4.0,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
        ff("-f","lavfi","-i","color=c=0x324455:s=360x640:r=10:d=4","-c:v","libx264","-threads","2",self.f/"prepared.mp4")
        img=Image.new("RGB",(400,700),"#475360");ImageDraw.Draw(img).ellipse((100,100,340,550),fill="#b67f55")
        b=io.BytesIO();img.save(b,"PNG");self.raw=b.getvalue()
        r=self.client.post(self.url+"/upload",files={"file":("image.png",self.raw,"image/png")});self.assertEqual(r.status_code,200,r.text)
        self.design=st.presets("Rambut masih berat?")[0];self.design.update(source="upload",upload=r.json()["upload"])
    def test_preview_apply_identical(self):
        a=self.client.post(self.url+"/preview",json=self.design);self.assertEqual(a.status_code,200,a.text)
        b=self.client.put(self.url,json=self.design);self.assertEqual(b.status_code,200,b.text)
        self.assertEqual(a.json(),b.json());p=get(self.pid);self.assertEqual(p["approved_revision"],3)
        img=st.render_project(self.f/"smart_thumbnail",self.f/"prepared.mp4",st.Design.model_validate(p["settings"]["smart_thumbnail"]),MODELS/"smart-thumbnail/u2net.onnx")
        self.assertEqual(base64.b64decode(b.json()["image"].split(",")[1]),st.jpeg(img))
        self.assertEqual(self.client.get(self.url).json()["design"],self.design)
    def test_final_job_uses_same_bytes(self):
        from backend.main import render_job,OUTPUT
        r=self.client.put(self.url,json=self.design);self.assertEqual(r.status_code,200,r.text)
        expected=base64.b64decode(r.json()["image"].split(",")[1])
        def fake_render(prepared,out,*args):
            target=out/"final.mp4";target.write_bytes(b"test-final");return target
        with patch("backend.main.render",side_effect=fake_render):
            render_job(self.pid)
        p=get(self.pid);self.assertEqual(p["status"],"rendered",p.get("error"))
        self.assertEqual((OUTPUT/p["outputs"][-1]["folder"]/p["outputs"][-1]["cover_filename"]).read_bytes(),expected)
    def test_gallery_recommend_and_templates(self):
        r=self.client.post(self.url+"/gallery",json=self.design);self.assertEqual(r.status_code,200,r.text)
        rows=r.json();self.assertEqual(len(rows),5);self.assertEqual(len(set(x["image"] for x in rows if x["image"])),5)
        r=self.client.post(self.url+"/recommend",json=self.design);self.assertEqual(r.status_code,200,r.text);self.assertEqual(len(r.json()),3)
        r=self.client.post("/api/smart/templates",json=self.design);self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()[-1]["upload"],"")
    def test_manual_frame_and_mask(self):
        d={**self.design,"source":"manual","time":1.0};self.assertEqual(self.client.post(self.url+"/preview",json=d).status_code,200)
        mask=Image.new("L",(1080,1920),0);ImageDraw.Draw(mask).rectangle((200,400,800,1800),fill=255);buf=io.BytesIO();mask.save(buf,"PNG")
        m=self.client.post(self.url+"/mask",files={"file":("mask.png",buf.getvalue(),"image/png")}).json()["mask"]
        d={**self.design,"name":"Behind Subject (legacy)","mask":m,"layers":[*self.design["layers"],st.Layer(kind="subject",x=0,y=0,w=1080,h=1920).model_dump()]}
        r=self.client.post(self.url+"/preview",json=d);self.assertEqual(r.status_code,200,r.text)
    def test_invalid_and_busy(self):
        self.assertEqual(self.client.post(self.url+"/preview",json={**self.design,"upload":"../bad"}).status_code,422)
        p=get(self.pid);p["status"]="rendering";put(p)
        self.assertEqual(self.client.put(self.url,json=self.design).status_code,409)
    def test_segmentation_cache_mock(self):
        fake=self.f/"model.onnx";fake.write_bytes(b"mock")
        class Session:
            def get_inputs(self):return [type("Input",(),{"name":"input"})()]
            def run(self,*args):return [np.linspace(0,1,320*320,dtype=np.float32).reshape(1,1,320,320)]
        with patch.object(st,"session",return_value=Session()) as mocked:
            im=Image.new("RGB",(1080,1920),"red")
            a=st.segment(im,self.f,fake);b=st.segment(im,self.f,fake)
            self.assertEqual(a.tobytes(),b.tobytes());self.assertEqual(mocked.call_count,1)
    def test_font_upload_subtitle(self):
        candidate=Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if not candidate.exists():self.skipTest("Linux test font unavailable")
        r=self.client.post("/api/fonts",files={"file":("font.ttf",candidate.read_bytes(),"font/ttf")});self.assertEqual(r.status_code,200,r.text)
        item=r.json()[-1];self.assertEqual(self.client.get("/api/fonts/"+item["file"]).status_code,200)
        from engine.visual_templates import SubtitleStyle
        config=SubtitleStyle(font=item["family"]).model_dump()
        r=self.client.put("/api/projects/"+self.pid+"/visuals/subtitle",json={"config":config});self.assertEqual(r.status_code,200,r.text);self.assertIn(item["family"],r.json()["subtitle_overlay"]["ass"])
    def test_reference_ocr(self):
        data=Path("/usr/share/tesseract-ocr/5/tessdata")
        if not shutil.which("tesseract") or not (data/"eng.traineddata").is_file():self.skipTest("OCR unavailable")
        from engine.visual_fonts import font
        im=Image.new("RGB",(1080,1920),"#333333");ImageDraw.Draw(im).text((120,200),"CLARITY",font=font("Arial","bold",False,120),fill="white")
        result=st.reference(im,data);self.assertTrue(any("CLARITY" in l.text for l in result.layers))

if __name__=="__main__":unittest.main()
