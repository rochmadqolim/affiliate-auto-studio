"""Refinement: actual font glyphs, persistent compatible config, box pixels, shadow and untouched Glow ASS."""
import copy,json,subprocess,sys,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image,ImageFont
from engine import subtitle_studio as s
from tests.test_visuals import ff

CUE=[{"start":0,"end":1.5,"text":"lorem lorem lorem","words":[{"start":i*.5,"end":(i+1)*.5} for i in range(3)]}]
class RefinementTests(unittest.TestCase):
 def test_case_sensitive_fonts(self):
  for preset,family in [(s.PRESETS[0],"Oswald"),(s.PRESETS[3],"Chakra Petch")]:
   cfg=copy.deepcopy(preset["config"]);original=cfg["font"]
   cfg["uppercase"]=False
   c=s.StudioStyle.model_validate(cfg)
   self.assertEqual(s.effective_font(c),(family,"bold"))
   _,p=s.font_file(*s.effective_font(c));f=ImageFont.truetype(str(p),64)
   self.assertNotEqual(bytes(f.getmask("lorem")),bytes(f.getmask("LOREM")))
   ass=s.build(CUE,cfg);self.assertIn("Style: Studio,"+family+",",ass);self.assertIn("}lorem",ass)
   self.assertEqual(cfg["font"],original)
   with tempfile.TemporaryDirectory() as t:
    s.stage_font({"subtitle_studio":cfg},Path(t));self.assertTrue((Path(t)/"fonts"/p.name).is_file())
   cfg["uppercase"]=True;ass=s.build(CUE,cfg)
   self.assertIn("Style: Studio,"+original+",",ass);self.assertIn("}LOREM",ass)
  self.assertEqual(CUE[0]["text"],"lorem lorem lorem")
 def test_storage_separate_from_051_strict_schema(self):
  cfg={**s.default_style(True),"box_text":"#123456","box_color":"#abcdef","shadow":4,"box_radius":9}
  settings={"music":None};s.save_config(settings,cfg)
  self.assertTrue(s.REFINEMENT_FIELDS.isdisjoint(settings["subtitle_studio"]))
  self.assertEqual(s.config_for_settings(settings),cfg)
  self.assertEqual(settings["music"],None)
  self.assertEqual(s.config_for_settings({"subtitle_studio":settings["subtitle_studio"]})["shadow"],3)
  self.assertIsNone(s.config_for_settings({"subtitle_studio_refinement":settings["subtitle_studio_refinement"]}))
 def test_minimal_dark_render_pixels(self):
  cfg=s.default_style(True);self.assertEqual(cfg["box_color"],"#ffffff");self.assertEqual(cfg["box_text"],"#000000");self.assertEqual(cfg["shadow"],3)
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);c={**cfg,"chunk":3,"size":40}
   s.stage_font({"subtitle_studio":c},root)
   a=s.build(CUE,c);self.assertIn("StudioShadow",a);self.assertIn(r"\1a&H85&",a)
   def render(config,name):
    (root/"m.ass").write_text(s.build(CUE,config))
    out=root/(name+".png")
    ff("-f","lavfi","-i","color=c=0x888888:s=1080x1920:r=30:d=1","-vf",f"ass={root/'m.ass'}:fontsdir={root/'fonts'}","-ss","0.7","-frames:v","1","-threads","1",out)
    return np.array(Image.open(out).convert("RGB"))
   im=render(c,"default");white=np.all(im>245,axis=2);ys,xs=np.where(white)
   self.assertGreater(len(xs),1000);self.assertGreater(xs.min(),250);self.assertLess(xs.max(),830)
   crop=im[ys.min():ys.max()+1,xs.min():xs.max()+1];self.assertGreater(np.all(crop<35,axis=2).sum(),100)
   no_shadow=render({**c,"shadow":0},"no-shadow")
   self.assertGreater(np.abs(im.astype(int)-no_shadow.astype(int)).sum(),1000)
   custom=render({**c,"box_color":"#ff2244","box_text":"#0000ff","shadow":0},"custom")
   self.assertGreater(((custom[:,:,0]>180)&(custom[:,:,1]<90)&(custom[:,:,2]<120)).sum(),1000)
   self.assertGreater(((custom[:,:,0]<60)&(custom[:,:,1]<60)&(custom[:,:,2]>180)).sum(),100)
if __name__=="__main__":unittest.main()
