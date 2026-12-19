"""Extractive hook, deterministic frame ranking, and adaptive local cover compositor."""
import re, subprocess, io
from difflib import SequenceMatcher
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter,ImageOps,ImageEnhance
import numpy as np
from .video import binary, duration
from .visual_templates import CoverStyle
from .visual_fonts import font

LABEL=r"attention|interest|desire|action|cta|problem|agitate|solution|before|after|bridge|aida|pas|bab"
def extract_hook(script):
    lines=script.replace("**","").replace("__","").splitlines()
    found=[]
    for line in lines:
        line=re.sub(r"^\s*[-#>*]+\s*","",line).strip()
        m=re.match(r"^hook\s*:\s*(.*)",line,re.I)
        if m:
            found=[m[1]]; break
    else: return ""
    start=next(i for i,l in enumerate(lines) if re.match(r"^\s*[-#>*]*\s*hook\s*:",l,re.I))
    for line in lines[start+1:]:
        line=re.sub(r"^\s*[-#>*]+\s*","",line).strip()
        if not line or re.match(r"^(?:"+LABEL+r")\s*(?::|$)",line,re.I): break
        found.append(line)
    return " ".join(found).strip()[:400]

def hook_for(p):
    s=p["settings"]
    return (s.get("hook_text","").strip() or extract_hook(s.get("reference_script",""))
            or next((c["text"] for c in p.get("cues",[]) if c["text"].strip()),""))[:400]

def extract_frame(video,t,width=270,height=480):
    raw=subprocess.check_output([binary("ffmpeg"),"-hide_banner","-loglevel","error","-ss",f"{t:.4f}","-i",str(video.resolve()),
        "-frames:v","1","-vf",f"scale={width}:{height}:flags=lanczos","-threads","1","-f","image2pipe","-vcodec","png","pipe:1"],timeout=60)
    return Image.open(io.BytesIO(raw)).convert("RGB")

def faces(image):
    try:
        import cv2
        cascade=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
        if cascade.empty(): return [],False
        rect=cascade.detectMultiScale(np.asarray(image.convert("L")),scaleFactor=1.1,minNeighbors=5,minSize=(24,24))
        return [tuple(map(int,r)) for r in rect],True
    except Exception: return [],False

def regions(image,rects):
    g=np.asarray(image.convert("L"),dtype=np.float32)
    h,w=g.shape
    scores={}
    for name,lo,hi in (("top",.06,.36),("middle",.35,.65),("bottom",.64,.94)):
        a,b=int(h*lo),int(h*hi); crop=g[a:b,int(w*.07):int(w*.93)]
        detail=float(np.abs(np.diff(crop,axis=0)).mean()+np.abs(np.diff(crop,axis=1)).mean())
        overlap=sum(max(0,min(b,y+rh)-max(a,y))*rw for x,y,rw,rh in rects)/(w*(b-a))
        scores[name]=detail+300*overlap+(4 if name=="middle" else 0)
    return scores

def rank_frames(video,cues,hook=""):
    total=duration(video); first=cues[0] if cues else {}
    # A matching spoken hook may begin after an introduction. Search short
    # adjacent cue sequences; only use a confident match, otherwise first cue.
    if hook and cues:
        norm=lambda t:" ".join(re.findall(r"\w+",t.casefold()))
        best=(0,None)
        for i in range(min(30,len(cues))):
            for n in range(1,min(4,len(cues)-i)+1):
                seq=cues[i:i+n]
                score=SequenceMatcher(None,norm(hook),norm(" ".join(c["text"] for c in seq))).ratio()
                if score>best[0]:best=(score,{"start":seq[0]["start"],"end":seq[-1]["end"]})
        if best[0]>=.62:first=best[1]
    start=max(0,min(total-.05,float(first.get("start",0))))
    end=min(total-.04,max(start+.15,float(first.get("end",min(total,3)))))
    end=max(start,end)
    times=sorted(set(round(float(t),3) for t in [*np.linspace(start,end,6), *np.linspace(0,max(0,total-.08),4)]))
    result=[]
    for t in times:
        try:
            image=extract_frame(video,t); gray=np.asarray(image.convert("L"),dtype=np.float32)
            sharp=float(np.var(gray[2:,1:-1]+gray[:-2,1:-1]+gray[1:-1,2:]+gray[1:-1,:-2]-4*gray[1:-1,1:-1]))
            other=np.asarray(extract_frame(video,min(max(0,total-.04),t+.08)).convert("L"),dtype=np.float32)
            motion=float(np.mean(np.abs(other-gray)))
            rect,available=faces(image); zone=regions(image,rect)
            light=1-abs(float(gray.mean())-128)/128
            face_score=max((1-abs((x+w/2)/270-.5) for x,y,w,h in rect),default=0)
            score=np.log1p(sharp)*6+light*12-motion*.20-min(zone.values())*.15+face_score*7+(10 if start<=t<=end else 0)
            result.append({"time":t,"score":float(score),"zones":zone,"face_detection_available":available,"faces":len(rect)})
        except (OSError,ValueError,subprocess.SubprocessError): continue
    if not result: raise RuntimeError("Tidak dapat mengambil frame dari video.")
    return sorted(result,key=lambda x:x["score"],reverse=True)

def auto_keywords(hook):
    stop=set("udah sudah tiap hari kok masih berasa yang dan di ke dari ini itu kamu aku kita banget karena apa bagaimana bisa nggak dengan".split())
    words=re.findall(r"\w+",hook.lower())
    quoted=re.findall(r'["“]([^"”]+)["”]',hook)
    if quoted: return set(re.findall(r"\w+",quoted[0].lower()))
    return set(sorted(set(w for w in words if len(w)>2 and w not in stop),key=lambda w:(-len(w),words.index(w)))[:2])

def wrap(text,f,maxw,manual):
    lines=[]
    for paragraph in (text.splitlines() if manual else [" ".join(text.split())]):
        line=""
        for token in paragraph.split():
            while f.getlength(token)>maxw and len(token)>1:
                n=1
                while n<len(token) and f.getlength(token[:n+1])<=maxw:n+=1
                if line: lines.append(line); line=""
                lines.append(token[:n]); token=token[n:]
            candidate=(line+" "+token).strip()
            if line and f.getlength(candidate)>maxw:lines.append(line);line=token
            else:line=candidate
        if line:lines.append(line)
    return lines

def compose(image,hook,config,zone,keywords=""):
    c=CoverStyle.model_validate(config)
    image=image.resize((1080,1920)).convert("RGBA")
    # New compositions use different image framing and text panels. Old saved
    # styles without layout keep the original full-frame composition.
    layout=c.layout
    pos=c.position if c.position!="auto" else min(zone,key=zone.get)
    if layout!="legacy" and c.position=="auto":
        pos={"editorial":"bottom","dynamic":"top","minimal":"bottom","retro":"bottom",
             "premium":"bottom","brutalist":"top","collage":"bottom"}[layout]
    if layout in {"editorial","minimal","retro","brutalist","collage"}:
        bg={"editorial":"#21201F","minimal":"#202B2D","retro":"#743A2C","brutalist":"#BFFF65","collage":"#26203B"}[layout]
        canvas=Image.new("RGBA",image.size,bg); d=ImageDraw.Draw(canvas)
        # Position the footage away from the headline; preserve full frame when resizing.
        box=(75,70,1005,1280) if pos=="bottom" else (75,640,1005,1850) if pos=="top" else (75,70,1005,790)
        if layout=="minimal": box=(125,90,955,1280) if pos=="bottom" else box
        if layout=="brutalist": box=(25,650,1055,1895) if pos=="top" else box
        if layout=="retro": image=ImageEnhance.Color(image).enhance(.65)
        if layout=="collage": image=ImageEnhance.Contrast(image).enhance(1.12)
        fitted=ImageOps.fit(image,(box[2]-box[0],box[3]-box[1]),centering=(.5,.35))
        if layout=="collage":
            d.rounded_rectangle((box[0]-16,box[1]-16,box[2]+16,box[3]+16),radius=24,fill=c.accent)
            d.polygon([(0,1500),(1080,1150),(1080,1920),(0,1920)],fill="#46345E")
        canvas.paste(fitted,box[:2])
        if layout=="editorial": d.line((75,1320,1005,1320),fill=c.accent,width=4)
        elif layout=="retro":
            d.rectangle((36,36,1044,1884),outline=c.accent,width=12)
            for xx in range(55,1030,40): d.ellipse((xx,1300,xx+8,1308),fill=c.accent)
        elif layout=="minimal": d.rectangle((125,1320,955,1325),fill=c.accent)
        elif layout=="brutalist": d.rectangle((30,30,1050,1890),outline="#161616",width=10)
        image=canvas
    elif layout=="premium":
        image=ImageEnhance.Color(image).enhance(.5)
        d=ImageDraw.Draw(image);d.rectangle((48,48,1032,1872),outline=c.accent,width=4)
    elif layout=="dynamic":
        d=ImageDraw.Draw(image); d.polygon([(0,0),(1080,0),(1080,600),(0,780)],fill="#171A23")
        d.polygon([(0,780),(1080,600),(1080,625),(0,805)],fill=c.accent)

    ycenter={"top":370,"middle":960,"bottom":1540}[pos]
    maxw=900-2*(c.stroke+c.shadow)
    maxh=570
    size=c.size
    while True:
        f=font(c.font,c.weight,c.italic,size)
        lines=wrap(hook,f,maxw,c.line_break=="manual")
        asc,desc=f.getmetrics(); step=asc+desc+8
        if len(lines)*step<=maxh and all(f.getlength(l)<=maxw for l in lines):break
        size-=2
        if size<12:raise ValueError("Hook terlalu panjang untuk cover. Pendekkan teks.")
        if not c.adaptive:raise ValueError("Teks melebihi batas. Kurangi font size atau aktifkan adaptive sizing.")
    top=max(56,min(1920-56-len(lines)*step,ycenter-len(lines)*step//2))
    if c.gradient and layout not in {"editorial","minimal","retro","brutalist","collage"}:
        mask=Image.new("L",(1,1920))
        mask.putdata([int(185*max(0,1-abs(y-(top+len(lines)*step/2))/(len(lines)*step/2+300))) for y in range(1920)])
        layer=Image.new("RGBA",image.size,(0,0,0,0)); layer.putalpha(mask.resize(image.size)); image=Image.alpha_composite(image,layer)
    d=ImageDraw.Draw(image)
    keys=auto_keywords(hook) if c.highlight=="auto" else set(re.findall(r"\w+",keywords.lower())) if c.highlight=="manual" else set()
    for i,line in enumerate(lines):
        length=f.getlength(line)
        x=90 if c.align=="left" else 990-length if c.align=="right" else (1080-length)/2
        y=top+i*step
        for token in re.findall(r"\S+\s*",line):
            color=("#263B04" if layout=="brutalist" else c.accent) if set(re.findall(r"\w+",token.lower())) & keys else c.primary
            if c.shadow:d.text((x+c.shadow,y+c.shadow),token,font=f,fill="#000000",stroke_width=c.stroke,stroke_fill="#000000")
            d.text((x,y),token,font=f,fill=color,stroke_width=c.stroke,stroke_fill="#121218")
            x+=f.getlength(token)
    return image.convert("RGB"),{"position":pos,"font_size":size,"keywords":sorted(keys),"layout":layout}

def generate(video,cues,hook,config,target,index=0,keywords="",ranked=None):
    ranked=ranked or rank_frames(video,cues,hook)
    picked=ranked[index%len(ranked)]
    image=extract_frame(video,picked["time"],1080,1920)
    image,layout=compose(image,hook,config,picked["zones"],keywords)
    tmp=target.with_suffix(".tmp.jpg")
    image.save(tmp,"JPEG",quality=94,subsampling=0); tmp.replace(target)
    return {**picked,**layout,"index":index%len(ranked),"count":len(ranked),"ranked":ranked}
