"""Reference OCR upgrade: reproducible synthetic cases and optional user fixture."""
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw
from tests import test_v025
from backend.main import get, MODELS
from engine import smart_thumbnail as st
from engine.reference_ocr import analyze_reference
from engine.visual_fonts import font

TESS = Path(os.environ.get("AAS_TEST_TESSDATA", "/usr/share/tesseract-ocr/5/tessdata"))
HAS_OCR = bool(shutil.which(os.environ.get("AAS_TESSERACT", "tesseract"))) and any((TESS / (lang+".traineddata")).is_file() for lang in ("eng","ind"))

class ReferenceTests(unittest.TestCase):
    def test_manual_fallback(self):
        with patch("engine.reference_ocr.analyze_reference",return_value=[]):
            result=st.reference(Image.new("RGB",(360,640)),TESS)
        self.assertIn("edit manual",result.name)
        self.assertEqual(result.layers[0].text,"Teks baru")
        self.assertEqual(result.upload,"")
        self.assertEqual(result.mask,"")

    def test_missing_engine_is_not_no_text(self):
        with patch.dict(os.environ,{"AAS_TESSERACT":"__missing_aas_tesseract__"}):
            with self.assertRaisesRegex(ValueError,"Tesseract tidak ditemukan"):
                st.reference(Image.new("RGB",(200,320)),TESS)

    @unittest.skipUnless(HAS_OCR,"Test OCR executable or language data not available")
    def test_empty_image(self):
        result=st.reference(Image.new("RGB",(360,640),"#696969"),TESS)
        self.assertIn("edit manual",result.name)

    @unittest.skipUnless(HAS_OCR,"OCR not available")
    def test_traineddata_only_no_tsv_config(self):
        im=Image.new("RGB",(360,640),"#282828")
        ImageDraw.Draw(im).text((35,80),"CLARITY",font=font("Arial","bold",False,58),fill="white")
        with tempfile.TemporaryDirectory() as td:
            data=Path(td)
            for lang in ("eng","ind"):
                f=TESS/(lang+".traineddata")
                if f.is_file():shutil.copy2(f,data/f.name)
            self.assertFalse((data/"configs").exists())
            d=st.reference(im,data)
            self.assertTrue(any("CLARITY" in l.text for l in d.layers),d)

    @unittest.skipUnless(HAS_OCR,"OCR not available")
    def test_wide_reference_preserves_edges_and_render(self):
        im=Image.new("RGB",(720,400),"#252525")
        draw=ImageDraw.Draw(im)
        draw.text((16,30),"LEFT",font=font("Arial","bold",False,62),fill="white")
        draw.text((495,290),"RIGHT",font=font("Arial","bold",False,62),fill="#FFBD75")
        d=st.reference(im,TESS)
        self.assertTrue(any("LEFT" in l.text for l in d.layers),d)
        self.assertTrue(any("RIGHT" in l.text for l in d.layers),d)
        self.assertTrue(all(l.x+l.w<=st.W and l.y+l.h<=st.H for l in d.layers),d)
        self.assertEqual(d.upload,"")
        with tempfile.TemporaryDirectory() as td:
            out=st.render(Image.new("RGB",(1080,1920),"#353535"),d,Path(td),Path(td)/"absent.onnx")
        self.assertEqual(out.size,(1080,1920))

    @unittest.skipUnless(HAS_OCR,"OCR not available")
    def test_lowres_mixed_style(self):
        im=Image.new("RGB",(383,441),"#806f56")
        draw=ImageDraw.Draw(im)
        draw.text((40,3),"7",font=font("Arial","bold",False,76),fill="white")
        draw.text((100,26),"Lessons",font=font("Georgia","bold",True,47),fill="white")
        draw.text((98,88),"learned today",font=font("Arial","bold",False,26),fill="#EDB075")
        layers=analyze_reference(im,TESS)
        text=" ".join(l["text"] for l in layers).casefold()
        self.assertIn("lessons",text)
        self.assertIn("learned",text)
        self.assertTrue(any(l["color"].lower()!="#ffffff" for l in layers))
        self.assertTrue(len(layers)>=2)

    @unittest.skipUnless(HAS_OCR and os.environ.get("AAS_TEST_REFERENCE"),"Optional user reference not set")
    def test_actual_reference_api(self):
        path=Path(os.environ["AAS_TEST_REFERENCE"])
        fixture=test_v025.SmartTests("test_preview_apply_identical")
        fixture.setUp()
        before=get(fixture.pid)
        tess=MODELS/"smart-thumbnail"/"tessdata"
        tess.mkdir(parents=True,exist_ok=True)
        for lang in ("eng","ind"):
            source=TESS/(lang+".traineddata")
            if source.is_file() and source.resolve()!=(tess/source.name).resolve():
                shutil.copy2(source,tess/source.name)
        response=fixture.client.post(fixture.url+"/reference",files={"file":(path.name,path.read_bytes(),"image/webp")})
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()
        self.assertEqual([l["text"] for l in result["layers"]],["3","Mistakes","i made during"])
        self.assertTrue(result["layers"][1]["italic"])
        self.assertNotEqual(result["layers"][0]["color"],result["layers"][2]["color"])
        draft={**result,"source":"upload","upload":fixture.design["upload"]}
        preview=fixture.client.post(fixture.url+"/preview",json=draft)
        self.assertEqual(preview.status_code,200,preview.text[:500])
        download=fixture.client.post(fixture.url+"/download",json=draft)
        self.assertEqual(download.status_code,200,download.text[:500])
        import base64
        self.assertEqual(download.content,base64.b64decode(preview.json()["image"].split(",")[1]))
        saved=get(fixture.pid)
        self.assertEqual(saved["settings"],before["settings"])
        self.assertEqual(saved["approved_revision"],before["approved_revision"])


if __name__=="__main__":
    unittest.main()
