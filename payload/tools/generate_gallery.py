from pathlib import Path
import sys, subprocess, tempfile, copy
from PIL import Image, ImageDraw
from engine.thumbnail import compose
from engine.creative import analyze,build_ass
from engine.visual_templates import PRESETS
dst=Path(sys.argv[1]).resolve(); dst.mkdir(parents=True,exist_ok=True)
# deliberately neutral sample artwork, no user footage or external assets
im=Image.new("RGB",(1080,1920),"#34434E")
d=ImageDraw.Draw(im)
for y in range(1920):
    d.line((0,y,1080,y),fill=(35+y//38,45+y//52,62+y//65))
d.ellipse((260,220,820,780),fill="#71878B")
d.rounded_rectangle((180,780,900,1510),radius=240,fill="#52696C")
for t in PRESETS["cover"]:
    sample,_=compose(im,"Produk simpel untuk sehari-hari",t["config"],{"top":2,"middle":3,"bottom":0})
    sample.resize((270,480)).save(dst/f"cover-{t['id']}.jpg",quality=90)
s={"style":"Cinematic Editorial","caption_mode":"word","motion":False,"auto_zoom":False}
cues=[{"start":0.0,"end":2.0,"text":"Ini produk yang praktis"}]
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp);im.save(p/"sample.png")
    for t in PRESETS["subtitle"]:
        direction=analyze(copy.deepcopy(cues),"produk","praktis","AIDA",s["style"],2)
        (p/"motion.ass").write_text(build_ass(direction,{**s,"subtitle_visual":t["config"]}),encoding="utf-8")
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-framerate","30","-i","sample.png","-vf","ass=motion.ass,scale=270:480","-ss","0.8","-frames:v","1","-threads","1",str(dst/f"subtitle-{t['id']}.jpg")],cwd=p,check=True)
