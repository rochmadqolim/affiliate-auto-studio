"""Smart publishing: contextual generation, 150 chars, persistence, render independence."""
import copy, re, unittest, uuid
from unittest.mock import patch
from fastapi.testclient import TestClient
from tests.test_visuals import SETTINGS,CUES
from backend.main import app,folder,get,put,now,render_job,OUTPUT
from engine.smart_caption import ensure,regenerate,candidates,view,MAX_CHARS,HISTORY_LIMIT

class GeneratorTests(unittest.TestCase):
    def project(self, product,problem,framework="PAS",cues=None,reference=""):
        return {"settings":{"product":product,"problem":problem,"framework":framework,"reference_script":reference},
                "outputs":[{"id":"fake"}],"cues":cues or []}
    def verify(self,p):
        items=view(p)["suggestions"]
        self.assertEqual(len(items),2)
        self.assertNotEqual(items[0]["text"],items[1]["text"])
        self.assertNotEqual(items[0]["pov"],items[1]["pov"])
        for item in items:
            text=item["text"]
            self.assertLessEqual(len(text),150,text)
            caption,hashtags=text.split("\n\n")
            self.assertTrue(caption)
            tags=hashtags.split()
            self.assertEqual(len(tags),5,text)
            self.assertEqual(len(set(t.casefold() for t in tags)),5,text)
            self.assertTrue(all(re.fullmatch(r"#[^\W_]+",t) for t in tags),tags)
            self.assertFalse({"#fyp","#viral"}.intersection(t.lower() for t in tags))
    def test_examples_and_exhaustion(self):
        samples=[
            ("DJE Shampoo","wax dan hairspray tidak terangkat"),
            ("Azarine Sunscreen","Sinar matahari"),
            ("Serum A","kulit kusam"),
            ("Sepatu X","susah memilih ukuran"),
            ("Tumbler X","butuh wadah minum"),
            ("X"*100,"Y"*500),
            ("Produk 😃","",),
            ("#@!",""),
            ("Power Bank Z","daya habis"),
        ]
        for fw in ("PAS","AIDA","BAB"):
            for product,problem in samples:
                p=self.project(product,problem,fw)
                self.assertTrue(ensure(p))
                self.assertFalse(ensure(p))
                for _ in range(30):
                    self.verify(p)
                    old=copy.deepcopy(view(p));regenerate(p,0)
                    self.assertNotEqual(old["suggestions"][0]["text"],view(p)["suggestions"][0]["text"])
                    self.assertEqual(old["suggestions"][1],view(p)["suggestions"][1])
                    regenerate(p)
                self.assertLessEqual(len(p["publishing"]["history"]),HISTORY_LIMIT)
    def test_context_and_no_claims(self):
        p=self.project("DJE Shampoo","wax dan hairspray",
                       cues=[{"text":"Residu styling"}],reference="Diskon 80 persen garansi pasti menyembuhkan dan sepatu")
        ensure(p)
        for item in candidates(p):
            self.assertIn("#ResiduStyling",item["text"])
            self.assertIn("#DJEShampoo",item["text"])
            self.assertNotRegex(item["text"].lower(),r"diskon|garansi|menyembuhkan|sepatu")
        p=self.project("Kojie Serum","kulit berminyak")
        ensure(p)
        self.assertNotIn("#RambutLepek",str(view(p)))
    def test_fresh_variants(self):
        p=self.project("Shampoo","rambut lepek")
        ensure(p);used={x["text"] for x in view(p)["suggestions"]}
        for _ in range(4):
            regenerate(p)
            fresh={x["text"] for x in view(p)["suggestions"]}
            self.assertFalse(fresh & used)
            used |= fresh
    def test_no_output(self):
        p=self.project("Shampoo","rambut lepek");p["outputs"]=[]
        self.assertFalse(ensure(p))
        self.assertNotIn("publishing",p)

class CaptionApiTests(unittest.TestCase):
    def setUp(self):
        self.pid="caption-"+uuid.uuid4().hex
        f=folder(self.pid);f.mkdir();(f/"prepared.mp4").write_bytes(b"prepared")
        put({"id":self.pid,"created_at":now(),"settings":{**SETTINGS,"product":"DJE Shampoo","problem":"wax dan hairspray",
            "cut_mode":"natural","color_treatment":"natural","warm_grade":False},
            "original_name":"example.mp4","original_file":"original.mp4","status":"approved","stage":"review","message":"approved",
            "error":None,"progress":100,"duration":4.,"cues":CUES,"revision":3,"approved_revision":3,"subtitle_source":"whisper","outputs":[]})
        self.c=TestClient(app,base_url="http://localhost:8765")
        self.url="/api/projects/"+self.pid+"/publishing"
    def legacy(self):
        p=get(self.pid);p["outputs"]=[{"id":"legacy","folder":"old","revision":3}];put(p)
    def ensure(self):
        r=self.c.post(self.url+"/ensure");self.assertEqual(r.status_code,200,r.text);return r.json()
    def test_before_render_and_legacy(self):
        self.assertEqual(self.c.post(self.url+"/ensure").status_code,409)
        self.assertEqual(self.c.put(self.url+"/0",json={"revision":1,"text":"test"}).status_code,409)
        self.legacy();before=get(self.pid)
        self.assertNotIn("publishing",before)
        first=self.ensure();self.assertEqual(first,self.ensure())
        after=get(self.pid)
        for key in before:
            if key!="updated_at":self.assertEqual(before[key],after[key],key)
        self.assertNotIn("publishing",self.c.get("/api/projects/"+self.pid).json())
    def test_save_limit_conflict_independent_slots(self):
        self.legacy();initial=self.ensure()
        original=initial["suggestions"]
        text="😃"*140+"\n\n#Test123"
        self.assertEqual(len(text),150)
        def edit(i,rev,text):return self.c.put(self.url+"/"+str(i),json={"revision":rev,"text":text})
        self.assertEqual(edit(0,1,text+"x").status_code,422)
        r=edit(0,1,text);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["suggestions"][0]["text"],text)
        self.assertEqual(edit(0,1,"stale").status_code,409)
        self.assertEqual(edit(1,1,"Manual kedua").status_code,200)
        s=self.ensure()
        self.assertEqual(s["suggestions"][0]["text"],text);self.assertEqual(s["suggestions"][1]["text"],"Manual kedua")
        self.assertEqual(self.c.post(self.url+"/regenerate",json={"slot":0,"revisions":[1,2]}).status_code,409)
        r=self.c.post(self.url+"/regenerate",json={"slot":0,"revisions":[2,1]})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["suggestions"][1],s["suggestions"][1])
        self.assertLessEqual(len(r.json()["suggestions"][0]["text"]),150)
        self.assertEqual(self.c.put(self.url+"/2",json={"revision":1,"text":"bad"}).status_code,422)
    def test_render_initializes_and_rerender_preserves_caption(self):
        def fake_render(prepared,out,*args):
            path=out/"final.mp4";path.write_bytes(b"video");return path
        def fake_cover(*args):
            args[4].write_bytes(b"cover");return {}
        with patch("backend.main.render",side_effect=fake_render),patch("backend.main.generate",side_effect=fake_cover),patch("backend.main.ranked_for",return_value=[]):
            render_job(self.pid)
            p=get(self.pid);self.assertEqual(p["status"],"rendered",p.get("error"))
            self.assertIn("publishing",p)
            self.assertEqual(len(p["outputs"]),1)
            self.assertEqual(self.c.put(self.url+"/0",json={"revision":1,"text":"Caption diedit #Shampoo"}).status_code,200)
            saved=copy.deepcopy(get(self.pid)["publishing"])
            render_job(self.pid)
            self.assertEqual(get(self.pid)["publishing"],saved)
            self.assertEqual(len(get(self.pid)["outputs"]),2)
    def test_caption_failure_does_not_fail_render(self):
        def fake_render(prepared,out,*args):
            path=out/"final.mp4";path.write_bytes(b"video");return path
        with patch("backend.main.render",side_effect=fake_render),patch("backend.main.generate",return_value={}),patch("backend.main.ranked_for",return_value=[]),patch("backend.main.ensure_caption",side_effect=RuntimeError("caption failed")):
            render_job(self.pid)
        p=get(self.pid);self.assertEqual(p["status"],"rendered",p.get("error"))
        self.assertEqual(len(p["outputs"]),1);self.assertNotIn("publishing",p)
        self.assertEqual(self.ensure()["max_chars"],150)

if __name__=="__main__":unittest.main()
