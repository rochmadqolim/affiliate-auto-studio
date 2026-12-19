"""Five-template thumbnail flow and preservation of stored legacy designs."""
import base64
import copy
import io
import unittest
from unittest.mock import patch
from PIL import Image
from tests import test_v025
from backend.main import get, put
from engine import smart_thumbnail as st

NAMES=["Editorial Serif Left","Editorial Serif Center","Bold Impact","Keyword Banner","Social Card"]

class SimplifiedTests(unittest.TestCase):
    def setUp(self):
        f=test_v025.SmartTests("test_preview_apply_identical")
        f.setUp()
        self.f=f
        self.client=f.client
        self.url=f.url

    def opts(self,**kw):
        return self.client.post(self.url+"/options",json={"hook":"Rambut masih berat?",**kw})

    def test_exact_catalog_and_single_word(self):
        self.assertEqual([d["name"] for d in self.client.get(self.url).json()["presets"]],NAMES)
        self.assertEqual([d["name"] for d in st.presets("Hello")],NAMES)
        for d in st.presets("Hello"):
            self.assertEqual(" ".join(l["text"] for l in d["layers"] if l["kind"]=="text"),"Hello")

    def test_options_auto_best_frame_and_review(self):
        before=copy.deepcopy(get(self.f.pid))
        rank=[{"time":1.0},{"time":2.0}]
        with patch("backend.main.rank_frames",return_value=rank) as mocked:
            r=self.opts()
            self.assertEqual(r.status_code,200,r.text[:400])
            out=r.json()
            self.assertEqual(out["time"],1)
            self.assertEqual([o["design"]["name"] for o in out["options"]],NAMES)
            self.assertEqual(len({o["image"] for o in out["options"] if o["image"]}),5)
            self.assertIn(out["recommended"],NAMES)
            self.assertEqual(mocked.call_count,1)
            r2=self.opts(time=out["time"],next_frame=True)
            self.assertEqual(r2.status_code,200,r2.text[:400])
            self.assertEqual(r2.json()["time"],2)
            self.assertEqual(mocked.call_count,1)
        self.assertEqual(get(self.f.pid)["settings"],before["settings"])
        d=out["options"][3]["design"]
        a=self.client.post(self.url+"/preview",json=d)
        b=self.client.post(self.url+"/download",json=d)
        self.assertEqual(a.status_code,200)
        self.assertEqual(b.status_code,200)
        self.assertEqual(base64.b64decode(a.json()["image"].split(",")[1]),b.content)
        self.assertEqual(Image.open(io.BytesIO(b.content)).size,(1080,1920))
        c=self.client.put(self.url,json=d)
        self.assertEqual(c.status_code,200)
        self.assertEqual(c.json(),a.json())
        self.assertEqual(get(self.f.pid)["settings"]["smart_thumbnail"],d)
        self.assertEqual(get(self.f.pid)["approved_revision"],before["approved_revision"])

    def test_preserve_old_saved_design_and_custom_template(self):
        old={**copy.deepcopy(self.f.design),"name":"Retro Frame"}
        old["layers"].append(st.Layer(kind="rect",x=20,y=20,w=120,h=120,color="#ABCDEF").model_dump())
        self.assertEqual(self.client.put(self.url,json=old).status_code,200)
        self.assertEqual(self.client.post("/api/smart/templates",json=old).status_code,200)
        snapshot=self.client.get(self.url).json()
        self.assertEqual(snapshot["design"],old)
        self.assertNotIn("Retro Frame",[d["name"] for d in snapshot["presets"]])
        self.assertIn("Retro Frame",[d["name"] for d in snapshot["templates"]])
        r=self.opts(source="upload",upload=old["upload"])
        self.assertEqual(r.status_code,200)
        self.assertEqual(get(self.f.pid)["settings"]["smart_thumbnail"],old)
        self.assertEqual(self.client.post(self.url+"/download",json=old).status_code,200)

    def test_invalid_font_empty_hook_and_busy(self):
        self.assertEqual(self.opts(hook=" ").status_code,422)
        self.assertEqual(self.opts(font="not registered").status_code,422)
        p=get(self.f.pid);p["status"]="rendering";put(p)
        self.assertEqual(self.opts().status_code,409)

if __name__=="__main__":unittest.main()
