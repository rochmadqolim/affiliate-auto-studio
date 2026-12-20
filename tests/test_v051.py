"""Unified subtitle studio: actual libass renders and persisted style invariants."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from tests.test_visuals import ff
from backend.main import app,get,put,folder,subtitle_overlay_data
from engine import subtitle_studio as studio

CUES=[{"start":0.0,"end":1.8,"text":"Jangan takut untuk mulai sekarang","words":[{"start":i*.36,"end":(i+1)*.36} for i in range(5)]}]
class UnifiedTests(unittest.TestCase):
 def test_catalog_and_defaults(self):
  self.assertEqual(len(studio.PRESETS),5)
  for p,values in zip(studio.PRESETS,[(2.5,3,12,8,4,6),(0,.5,6,14,7,12),(3,1.5,8,12,6,8),(2,2,10,12,6,4),(0,0,5,16,8,10)]):
   c=p["config"]
   self.assertEqual(tuple(c[k] for k in ("stroke","letter_spacing","word_spacing","padding_x","padding_y","radius")),values)
   self.assertEqual(studio.font_info(c["font"],c["weight"])["effective"],c["font"])
  self.assertEqual(studio.default_style(True)["preset_id"],"minimal-dark")
  self.assertEqual(studio.default_style(False)["preset_id"],"tiktok-viral")
 def test_styles_do_not_mutate_timing_and_pulse(self):
  original=copy.deepcopy(CUES)
  for p in studio.PRESETS:
   ass=studio.build(CUES,p["config"])
   self.assertIn("Style: Studio,",ass)
   self.assertEqual(CUES,original)
   if p["config"]["animation"]=="glow":self.assertIn(r"\blur",ass)
   if p["config"]["animation"]=="bounce":self.assertIn(r"\t(150,300,\fscx100\fscy100)",ass)
  a=studio.build([{"start":0,"end":1.2,"text":"Bicara"}],{**studio.default_style(),"animation":"bounce"})
  self.assertIn(r"\t(900,1050,\fscx120\fscy120)",a)
  self.assertNotIn(r"\move",a)
 def test_autosave_api_legacy_and_revisions(self):
  with TestClient(app,base_url="http://localhost:8765") as c:
   for mode in ("affiliate","sharing"):
    conf={"content_mode":mode,"product":"Produk","problem":"Masalah","framework":"PAS"} if mode=="affiliate" else {"content_mode":"sharing","sharing_title":"Sharing test"}
    with patch("backend.main.EXEC.submit"):
     r=c.post("/api/projects",data={"config":json.dumps(conf)},files={"video":("sample.mp4",b"video","video/mp4")})
    self.assertEqual(r.status_code,201,r.text)
    p=get(r.json()["id"]);pid=p["id"];p.update(status="approved",stage="review",duration=1.8,cues=copy.deepcopy(CUES),revision=2,approved_revision=2)
    (folder(pid)/"prepared.mp4").write_bytes(b"preserve");put(p)
    base=f"/api/projects/{pid}/subtitle-studio"
    state=c.get(base).json();cfg={**state["config"],"uppercase":False,"stroke":12,"opacity":60}
    draft=c.post(base+"/overlay",json={"config":cfg});self.assertEqual(draft.status_code,200,draft.text)
    self.assertEqual(studio.config_for_settings(get(pid)["settings"]),state["config"])
    with patch("backend.main.EXEC.submit") as submit:
     saved=c.put(base,json={"config":cfg,"visual_revision":state["visual_revision"]})
     self.assertEqual(saved.status_code,200,saved.text);submit.assert_not_called()
    after=get(pid);self.assertEqual(after["cues"],CUES);self.assertEqual(after["approved_revision"],2)
    self.assertEqual(studio.config_for_settings(after["settings"]),cfg)
    self.assertEqual(saved.json()["subtitle_overlay"],subtitle_overlay_data(after))
    self.assertEqual((folder(pid)/"prepared.mp4").read_bytes(),b"preserve")
    self.assertEqual(c.put(base,json={"config":cfg,"visual_revision":state["visual_revision"]}).status_code,409)
    self.assertEqual(c.post(f"/api/projects/{pid}/render",json={"revision":2,"visual_revision":state["visual_revision"]}).status_code,409)
    p=get(pid);p["settings"].pop("subtitle_studio");put(p)
    self.assertTrue(c.get(base).json()["legacy"])
    self.assertNotIn("Style: Studio,",subtitle_overlay_data(p)["ass"])
 def test_real_libass_fonts_stroke_fill_and_pill(self):
  with tempfile.TemporaryDirectory() as root:
   root=Path(root)
   for p in studio.PRESETS:
    cfg=p["config"];ass=studio.build(CUES,cfg);(root/"test.ass").write_text(ass)
    studio.stage_font({"subtitle_studio":cfg},root)
    out=root/(p["id"]+".png")
    ff("-f","lavfi","-i","color=c=0x888888:s=1080x1920:r=30:d=0.5","-vf",f"ass={root/'test.ass'}:fontsdir={root/'fonts'}","-ss","0.2","-frames:v","1","-threads","1",out)
    im=np.array(Image.open(out).convert("RGB"));mask=np.max(np.abs(im.astype(int)-136),axis=2)>35
    ys,xs=np.where(mask);self.assertGreater(len(xs),500);self.assertGreater(xs.min(),10);self.assertLess(xs.max(),1070);self.assertGreater(ys.min(),10);self.assertLess(ys.max(),1910)
   counts=[]
   for stroke in (0,12):
    cfg={**studio.default_style(),"animation":"color","stroke":stroke,"chunk":1}
    (root/"test.ass").write_text(studio.build([{"start":0,"end":.5,"text":"TEXT"}],cfg))
    out=root/f"stroke{stroke}.png";ff("-f","lavfi","-i","color=c=0x888888:s=1080x1920:r=30:d=0.5","-vf",f"ass={root/'test.ass'}:fontsdir={root/'fonts'}","-ss","0.2","-frames:v","1","-threads","1",out)
    im=np.array(Image.open(out).convert("RGB"));counts.append(int(((im[:,:,0]>190)&(im[:,:,1]>160)&(im[:,:,2]<90)).sum()))
   self.assertGreater(counts[0],200)
   self.assertGreaterEqual(counts[1],counts[0]*.95,"Max stroke must not obscure yellow fill")

 def test_pulse_render_and_underline(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)
   cue=[{"start":0,"end":1.2,"text":"TEXT"}]
   for effect in ("bounce","glow","underline"):
    cfg={**studio.default_style(),"animation":effect,"stroke":0,"chunk":1}
    studio.stage_font({"subtitle_studio":cfg},root)
    (root/"fx.ass").write_text(studio.build(cue,cfg))
    frames=[]
    for i,at in enumerate((.033,.15,.3,.6)):
     out=root/f"{effect}-{i}.png"
     ff("-f","lavfi","-i","color=c=0x888888:s=1080x1920:r=30:d=1","-vf",f"ass={root/'fx.ass'}:fontsdir={root/'fonts'}","-ss",str(at),"-frames:v","1","-threads","1",out)
     im=np.array(Image.open(out).convert("RGB"));frames.append(im)
    if effect=="bounce":
     widths=[]
     for im in frames:
      ys,xs=np.where((im[:,:,0]>190)&(im[:,:,1]>160)&(im[:,:,2]<90));widths.append(xs.max()-xs.min())
     self.assertGreater(widths[1],widths[2]*1.08)
    elif effect=="glow":
     # Pulse must change actual pixels across one complete cycle.
     self.assertGreater(np.abs(frames[0].astype(int)-frames[2].astype(int)).sum(),10000)
    else:
     ys,xs=np.where((frames[0][:,:,0]>190)&(frames[0][:,:,1]>160)&(frames[0][:,:,2]<90))
     self.assertGreater(np.bincount(ys).max(),100)
