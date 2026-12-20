"""Structured typography, API, render parity and legacy regression."""
import base64,copy,io,tempfile,time,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from engine import thumbnail_studio as ts, smart_thumbnail as st
from tests import test_v025
from backend.main import get,put,MODELS,OUTPUT,render_job

class ThumbnailStudioTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_v025.SmartTests("test_preview_apply_identical");self.fixture.setUp()
        self.client=self.fixture.client;self.base=self.fixture.url;self.url=self.base+"/studio";self.pid=self.fixture.pid
        self.src=dict(source="upload",time=0,upload=self.fixture.design["upload"])
        self.root=self.fixture.f/"smart_thumbnail"
    def design(self,name="Triple Impact",hook="Stop ngedit video kamu sendiri!"):
        return ts.make(name,hook,**self.src).model_dump()
    def body(self,d,revision=0):
        return {"revision":revision,"design":d,"legacy":None}
    def request(self,method,path,**kw):
        r=self.client.request(method,path,**kw)
        self.assertEqual(r.status_code,200,r.text[:600]);return r
    def save(self,d,rev=0):
        return self.request("PUT",self.url,json=self.body(d,rev)).json()
    def test_presets_word_order_and_sizes(self):
        for name in ts.NAMES:
            for hook in ["Sendiri!","Stop ngedit video kamu sendiri!","Berikut cara praktis memilih peralatan yang tepat untuk pekerjaan dari rumah tanpa menghabiskan uang untuk barang tambahan", "a"*100]:
                d=ts.make(name,hook,**self.src)
                self.assertEqual(" ".join(b.text for b in d.blocks if b.text)," ".join(hook.split()))
                self.assertEqual([b.role for b in d.blocks],ts.ROLES[name])
                im=ts.render(self.root,self.fixture.f/"prepared.mp4",d,MODELS/"missing",preview_width=270)
                self.assertEqual(im.size,(270,480))
        d=ts.make("Triple Impact","Stop ngedit video kamu sendiri!",**self.src)
        self.assertEqual([b.text for b in d.blocks],["Stop ngedit","video kamu","sendiri!"])
    def test_gallery_and_legacy(self):
        old=copy.deepcopy(self.fixture.design)
        self.request("PUT",self.base,json=old)
        before=get(self.pid)
        r=self.request("POST",self.url+"/options",json={**self.src,"hook":"Rambut masih terasa berlapis?"}).json()
        self.assertEqual([x["design"]["name"] for x in r["options"]],ts.NAMES)
        self.assertEqual(len({x["image"] for x in r["options"]}),5)
        self.assertEqual(get(self.pid),before)
        self.assertEqual(self.request("GET",self.url).json()["legacy"],old)
        self.assertEqual(self.request("GET",self.base).json()["design"],old)
    def test_save_revision_and_final_bytes(self):
        before=get(self.pid);d=self.design()
        d["blocks"][1].update(text="Video Kamu",uppercase=False,letter_spacing=3,word_spacing=7,keyword="Kamu",keyword_box=True,stroke=2,outer_stroke=1,shadow=6,background="marker")
        d.update(x=52,y=68,block_spacing=15,scale=87)
        d["blocks"][2].update(offset_x=35,offset_y=12,align="right")
        result=self.save(d)
        self.assertEqual(result["revision"],1)
        self.assertEqual(self.client.put(self.url,json=self.body(d)).status_code,409)
        p=get(self.pid);self.assertEqual(p["approved_revision"],before["approved_revision"]);self.assertEqual(p["revision"],before["revision"])
        self.assertEqual(p["settings"]["thumbnail_studio"],d)
        image=Image.open(io.BytesIO(base64.b64decode(result["image"].split(",")[1])))
        self.assertEqual(image.size,(540,960))
        out=self.request("POST",self.url+"/download",json=self.body(d,1))
        self.assertEqual(Image.open(io.BytesIO(out.content)).size,(1080,1920))
        def fake_render(prepared,out,*args):
            p=out/"final.mp4";p.write_bytes(b"test");return p
        with patch("backend.main.render",side_effect=fake_render):render_job(self.pid)
        p=get(self.pid);o=p["outputs"][-1];self.assertEqual((OUTPUT/o["folder"]/o["cover_filename"]).read_bytes(),out.content)
        self.assertEqual(self.client.post(self.url+"/download",json=self.body({**d,"scale":99},1)).status_code,409)
    def test_each_customization_changes_pixels(self):
        original=ts.make("Editorial Classic","Kalau kamu Investor Pemula",**self.src)
        def render(d):return ts.render(self.root,self.fixture.f/"prepared.mp4",d,MODELS/"missing",270).tobytes()
        base=render(original)
        for updates in [dict(uppercase=True),dict(italic=True),dict(weight="bold"),dict(font="Bodoni Moda"),dict(size=100),dict(letter_spacing=12),dict(word_spacing=40),dict(line_spacing=30),dict(color="#FF00FF"),dict(keyword="Pemula",keyword_color="#FF00FF"),dict(keyword="Pemula",keyword_box=True),dict(background="marker"),dict(background="box"),dict(background="underline"),dict(stroke=8),dict(outer_stroke=8),dict(shadow=20),dict(offset_x=100),dict(offset_y=-120),dict(align="left"),dict(visible=False)]:
            d=original.model_copy(deep=True)
            d.blocks[1]=d.blocks[1].model_copy(update=updates)
            self.assertNotEqual(render(d),base,updates)
        for updates in [dict(x=30),dict(y=35),dict(scale=70),dict(block_spacing=60)]:
            self.assertNotEqual(render(original.model_copy(update=updates)),base,updates)
    def test_asset_compositions_and_segment_cache(self):
        img=Image.new("RGBA",(400,240),(0,0,0,0));ImageDraw.Draw(img).rectangle((12,12,380,220),fill="#EF5555")
        b=io.BytesIO();img.save(b,"PNG")
        asset=self.request("POST",self.url+"/asset",files={"file":("a.png",b.getvalue(),"image/png")}).json()["asset"]
        self.assertEqual(Image.open(self.root/(asset+".asset.png")).mode,"RGBA")
        d=ts.make("Editorial Italic","Ternyata kamu bisa!",**self.src)
        def render(d,model=MODELS/"missing"):return ts.render(self.root,self.fixture.f/"prepared.mp4",d,model,270).tobytes()
        base=render(d)
        self.assertNotEqual(render(d.model_copy(update={"composition":"cards","assets":[asset]})),base)
        self.assertNotEqual(render(d.model_copy(update={"composition":"split","assets":[asset]})),base)
        self.assertNotEqual(render(d.model_copy(update={"logo":asset})),base)
        with patch.object(st,"segment",return_value=Image.new("L",(1080,1920),80)) as segment:
            ds=d.model_copy(update={"composition":"contextual","background_asset":asset})
            p=render(ds);self.assertNotEqual(p,base)
            ds.blocks[0].text="Changed";render(ds);self.assertEqual(segment.call_count,1)
        self.assertEqual(self.client.post(self.url+"/asset",files={"file":("bad.png",b"bad","image/png")}).status_code,422)
    def test_preset_source_and_invalid_structure(self):
        res=self.request("POST",self.url+"/source",json={**self.src,"hook":"Hallo"}).json()
        self.assertEqual(res["upload"],self.src["upload"])
        d=self.request("POST",self.url+"/preset",json={**self.src,"hook":"Hallo","preset":"Editorial Stack"}).json()
        d["blocks"].pop();self.assertEqual(self.client.put(self.url,json=self.body(d)).status_code,422)
        d=self.design();d["logo"]="../escape";self.assertEqual(self.client.put(self.url,json=self.body(d)).status_code,422)
        d=self.design();d["source"]="manual";d["time"]=100;self.assertEqual(self.client.put(self.url,json=self.body(d)).status_code,422)
        self.assertIsNone(get(self.pid)["settings"].get("thumbnail_studio"))
    def test_font_manifest_and_install_checksums(self):
        from engine.visual_fonts import custom_fonts,shared_font_path
        for r in ts.catalog():
            if r["optional"]:continue
            p=ts.EDITORIAL/r["file"]
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),r["sha256"])
            self.assertEqual(hashlib.sha256((ts.EDITORIAL/r["license_file"]).read_bytes()).hexdigest(),r["license_sha256"])
        self.assertTrue(any(f["family"]=="Playfair Display" for f in custom_fonts()))
        f=next(f for f in custom_fonts() if f["family"]=="Playfair Display")
        self.assertTrue(shared_font_path(f["file"]).is_file())
        self.request("GET","/api/fonts/"+f["file"])
        from engine.subtitle_studio import font_file
        self.assertEqual(font_file("Playfair Display")[1],shared_font_path(f["file"]))
        self.assertEqual(self.client.post("/api/thumbnail-studio/fonts",json={"family":"https://example.com/font.ttf"}).status_code,422)
        src=next(r for r in ts.catalog() if r["family"]=="Archivo Black")
        data=(ts.EDITORIAL/src["file"]).read_bytes();license=(ts.EDITORIAL/src["license_file"]).read_bytes()
        mock={**src,"optional":True,"file":"optional-test.ttf","license_file":"optional-test-OFL.txt"}
        with tempfile.TemporaryDirectory() as td,patch.object(ts,"catalog",return_value=[mock]),patch.object(ts,"fonts_dir",return_value=Path(td)),patch.object(ts.urllib.request,"urlopen",side_effect=[io.BytesIO(b"bad")]):
            with self.assertRaises(ValueError):ts.download_font("Archivo Black")
            self.assertFalse((Path(td)/mock["file"]).exists())
        with tempfile.TemporaryDirectory() as td,patch.object(ts,"catalog",return_value=[mock]),patch.object(ts,"fonts_dir",return_value=Path(td)),patch.object(ts.urllib.request,"urlopen",side_effect=[io.BytesIO(data),io.BytesIO(license)]) as req:
            ts.download_font("Archivo Black");ts.download_font("Archivo Black")
            self.assertEqual(req.call_count,2)
            self.assertEqual((Path(td)/mock["file"]).read_bytes(),data)
    def test_manual_and_legacy_switch(self):
        old=self.fixture.design
        self.save(self.design())
        r=self.request("PUT",self.url,json={"revision":1,"legacy":old}).json();self.assertEqual(r["revision"],2)
        self.assertIsNone(get(self.pid)["settings"].get("thumbnail_studio"))
        self.assertEqual(get(self.pid)["settings"]["smart_thumbnail"],old)
        self.request("POST",self.url+"/download",json={"revision":2,"legacy":old})
        source=self.request("POST",self.url+"/source",json={"source":"manual","time":1,"hook":"Test"}).json()
        self.assertEqual(source["time"],1)

if __name__=="__main__":unittest.main()
