"""Local deterministic cover renderer; one composition for preview and export."""
import base64, hashlib, io, json, os, re, shutil, subprocess, uuid
from functools import lru_cache
from pathlib import Path
from typing import Literal
import numpy as np
from PIL import Image, ImageDraw, ImageOps, ImageFilter
from pydantic import BaseModel, Field
from .thumbnail import extract_frame, auto_keywords, wrap
from .visual_fonts import font

W,H=1080,1920
class Layer(BaseModel):
    kind:Literal["text","rect","subject","gradient","photo"]="text"
    text:str=Field("",max_length=400)
    x:int=Field(70,ge=0,le=W-1)
    y:int=Field(100,ge=0,le=H-1)
    w:int=Field(940,ge=20,le=W)
    h:int=Field(360,ge=20,le=H)
    font:str=Field("Arial",max_length=100,pattern=r"^[^,{}\\\x00-\x1f]+$")
    size:int=Field(95,ge=12,le=250)
    color:str=Field("#FFFFFF",pattern=r"^#[0-9a-fA-F]{6}$")
    background:str=Field("#181818",pattern=r"^#[0-9a-fA-F]{6}$")
    box:bool=False
    bold:bool=True
    italic:bool=False
    align:Literal["left","center","right"]="center"
    stroke:int=Field(3,ge=0,le=12)
    opacity:int=Field(100,ge=0,le=100)
    visible:bool=True
    spacing:int=Field(10,ge=0,le=50)
class Design(BaseModel):
    source:Literal["auto","manual","upload"]="auto"
    time:float=Field(0,ge=0,le=86400)
    upload:str=Field("",pattern=r"^(?:[a-f0-9]{32})?$")
    layers:list[Layer]=Field(default_factory=list,max_length=32)
    mask:str=Field("",pattern=r"^(?:[a-f0-9]{32})?$")
    name:str=Field("Custom",max_length=80)

def hook_options(hook):
    original=" ".join(hook.split())[:400]
    if not original:return []
    short=re.sub(r"\b(?:banget|sih|nih|dong|sebenarnya|jadi|nah)\b","",original,flags=re.I)
    short=" ".join(short.split())
    words=short.split()
    if len(words)>12:
        clauses=re.split(r"[,;.!?]\s*",short)
        best=next((c for c in reversed(clauses) if 3<=len(c.split())<=12 and re.search(r"\b(kok|kenapa|mengapa|masih|apa|bagaimana)\b",c,re.I)),None)
        # Prefer a complete question or clause, not a fabricated claim.
        complete=[c.strip() for c in clauses if 4<=len(c.split())<=12]
        short=best or (max(complete,key=lambda c:len(auto_keywords(c))) if complete else short)
        if len(short.split())>16:
            # Remove introductory discourse only; leave statements intact.
            short=re.sub(r"^(?:jadi|nah|oke|teman-teman|guys)[, ]+","",short,flags=re.I)
    if original.endswith("?") and not short.endswith("?"):short+="?"
    return list(dict.fromkeys([short,original]))

def presets(hook):
    # Independent layers: text can be split into separately styled words/lines.
    words=hook.split(); a=" ".join(words[:-1]) or hook; b=words[-1] if len(words)>1 else ""
    def t(text=hook,**kw):return Layer(text=text,**kw)
    def r(x,y,w,h,color):return Layer(kind="rect",x=x,y=y,w=w,h=h,color=color)
    def g(y,h):return Layer(kind="gradient",x=0,y=y,w=W,h=h,opacity=85)
    def photo(x,y,w,h):return Layer(kind="photo",x=x,y=y,w=w,h=h)
    def subject():return Layer(kind="subject",x=0,y=0,w=W,h=H)
    arr=[
      ("Editorial Serif Left",[g(0,800),t(font="Georgia",italic=True,align="left",y=100,h=620,color="#FFF0DC")]),
      ("Editorial Serif Center",[g(0,900),t(a,font="Georgia",italic=True,y=110,h=420),t(b,font="Georgia",italic=True,y=530,h=200,color="#FAD65A",size=145)]),
      ("Bold Impact",[g(1110,810),t(a,font="Impact",y=1250,h=220,size=92),t(b,font="Impact",y=1480,h=290,color="#FF3030",size=190)]),
      ("UGC Red Stack",[t(a,y=70,h=270,box=True,background="#9C191D",font="Impact"),t(b,y=350,h=260,box=True,background="#9C191D",font="Impact",size=155)]),
      ("Behind Subject",[g(0,750),t(a,y=90,h=270,font="Impact",size=130,box=True,background="#A02327"),t(b,y=370,h=260,font="Impact",size=165),subject()]),
      ("Clean Magazine",[r(0,0,W,H,"#E8DFD3"),photo(85,90,910,1160),t(y=1310,h=480,font="Georgia",color="#272321",stroke=0,align="left")]),
      ("Brutalist",[r(0,0,W,610,"#C4F86A"),t(y=75,h=460,font="Impact",color="#171717",stroke=0,align="left")]),
      ("Cinematic Gold",[g(1200,720),r(90,1340,900,20,"#E6BD79"),t(y=1390,h=395,font="Georgia",color="#E6BD79",italic=True)]),
      ("Split Panel",[r(0,0,480,H,"#231F37"),photo(480,0,600,H),t(x=35,y=440,w=410,h=900,size=88,align="left",color="#FBC8DC")]),
      ("Social Card",[t(y=100,h=460,box=True,background="#25232A",stroke=0,font="Segoe UI",size=82)]),
      ("Retro Frame",[r(0,0,W,H,"#A05235"),photo(48,48,984,1350),t(y=1430,h=390,font="Times New Roman",italic=True,color="#FFE2AF",stroke=0)]),
      ("Keyword Banner",[g(1050,870),t(a,y=1190,h=300,align="left"),t(b,y=1510,h=270,box=True,background="#FDE047",color="#171717",font="Impact",size=155,stroke=0)]),
    ]
    return [Design(name=n,layers=[l for l in ls if l.kind!="text" or l.text]).model_dump() for n,ls in arr]

def folder_image(root,ident,suffix):
    if not re.fullmatch(r"[a-f0-9]{32}",ident):raise ValueError("ID file tidak valid")
    path=root/(ident+suffix)
    if not path.is_file() or path.is_symlink():raise ValueError("File thumbnail tidak tersedia")
    return path

def source_image(root,video,design):
    if design.source=="upload":return Image.open(folder_image(root,design.upload,".png")).convert("RGB")
    key=hashlib.sha256(f"{video.stat().st_mtime_ns}:{design.time:.4f}".encode()).hexdigest()[:32]
    path=root/(key+".frame.png")
    if not path.exists():extract_frame(video,design.time,W,H).save(path)
    return Image.open(path).convert("RGB")

@lru_cache(maxsize=1)
def session(path):
    import onnxruntime as ort
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    return ort.InferenceSession(str(path),sess_options=opts,providers=["CPUExecutionProvider"])

def segment(image,root,model):
    if not model.is_file():raise ValueError("Model U2-Net belum tersedia. Jalankan setup-smart-thumbnail.bat.")
    key=hashlib.sha256(image.tobytes()+str(model.stat().st_mtime_ns).encode()).hexdigest()[:32]
    path=root/(key+".mask.png")
    if path.exists():return Image.open(path).convert("L")
    arr=np.asarray(image.resize((320,320)),dtype=np.float32)/255
    arr=(arr-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
    sess=session(str(model));pred=np.squeeze(sess.run(None,{sess.get_inputs()[0].name:arr.transpose(2,0,1)[None]})[0])
    lo,hi=float(pred.min()),float(pred.max())
    mask=Image.fromarray(np.uint8(255*(pred-lo)/max(hi-lo,1e-8))).resize((W,H),Image.Resampling.LANCZOS)
    mask.save(path);return mask

def render(image,design,root,model):
    source=ImageOps.fit(image,(W,H));canvas=source.convert("RGBA")
    for l in design.layers:
        if not l.visible:continue
        x,y,w,h=l.x,l.y,min(l.w,W-l.x),min(l.h,H-l.y)
        part=Image.new("RGBA",(w,h));d=ImageDraw.Draw(part)
        if l.kind=="rect":d.rectangle((0,0,w,h),fill=l.color)
        elif l.kind=="gradient":
            part=Image.new("RGBA",(w,h),(0,0,0,0)); m=Image.new("L",(1,h));m.putdata([int(235*(1-i/max(1,h-1))) if y<H/2 else int(235*i/max(1,h-1)) for i in range(h)]);part.putalpha(m.resize((w,h)))
        elif l.kind=="photo":part=ImageOps.fit(source,(w,h)).convert("RGBA")
        elif l.kind=="subject":
            m=Image.open(folder_image(root,design.mask,".manual.png")).convert("L") if design.mask else segment(source,root,model)
            part=source.resize((w,h)).convert("RGBA");part.putalpha(m.resize((w,h)))
        elif l.kind=="text":
            pad=min(22,max(2,w//20));size=l.size
            while size>=12:
                f=font(l.font,"bold" if l.bold else "normal",l.italic,size)
                lines=wrap(l.text,f,max(1,w-2*pad-2*l.stroke),True)
                asc,desc=f.getmetrics();step=asc+desc+l.spacing
                if len(lines)*step<=h-2*pad and all(f.getlength(line)<=w-2*pad for line in lines):break
                size-=2
            if size<12:raise ValueError("Teks terlalu panjang untuk layer; perbesar layer atau pendekkan hook.")
            ty=max(pad,(h-len(lines)*step)//2)
            for line in lines:
                length=f.getlength(line)
                tx=pad if l.align=="left" else w-pad-length if l.align=="right" else (w-length)/2
                if l.box:d.rectangle((max(0,tx-pad),ty,min(w,tx+length+pad),min(h,ty+step)),fill=l.background)
                d.text((tx,ty),line,font=f,fill=l.color,stroke_width=l.stroke,stroke_fill="#111111")
                ty+=step
        if l.opacity<100:part.putalpha(part.getchannel("A").point(lambda a:a*l.opacity//100))
        canvas.alpha_composite(part,(x,y))
    return canvas.convert("RGB")

def render_project(root,video,design,model):
    root.mkdir(exist_ok=True,parents=True)
    return render(source_image(root,video,design),design,root,model)

def jpeg(image,small=False):
    buf=io.BytesIO()
    if small:image=image.resize((270,480))
    image.save(buf,"JPEG",quality=92,subsampling=0);return buf.getvalue()

def data_uri(image,small=False):return "data:image/jpeg;base64,"+base64.b64encode(jpeg(image,small)).decode()

def reference(image,tessdata,model=None):
    """OCR boxes and sampled colors; inferred, editable layers, never reference photo."""
    img=ImageOps.fit(image,(W,H))
    import tempfile,csv
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"reference.png";img.save(p)
        exe=os.environ.get("AAS_TESSERACT","tesseract")
        raw=subprocess.check_output([exe,str(p),"stdout","--tessdata-dir",str(tessdata),"-l","eng+ind","--psm","11","tsv"],text=True,encoding="utf-8",timeout=60)
    rows=list(csv.DictReader(io.StringIO(raw),delimiter="\t"));layers=[]
    groups={}
    for r in rows:
        if r.get("text","").strip() and float(r.get("conf",-1))>=35:
            groups.setdefault(tuple(r[k] for k in ["block_num","par_num","line_num"]),[]).append(r)
    for items in list(groups.values())[:20]:
        x=min(int(r["left"]) for r in items);y=min(int(r["top"]) for r in items)
        right=max(int(r["left"])+int(r["width"]) for r in items);bottom=max(int(r["top"])+int(r["height"]) for r in items)
        crop=np.asarray(img.crop((x,y,right,bottom))); flat=crop.reshape(-1,3); lum=flat.mean(axis=1)
        # Compare central glyph pixels to perimeter color; approximate foreground.
        border=np.concatenate([crop[0],crop[-1],crop[:,0],crop[:,-1]])
        bg=np.median(border,axis=0).astype(int)
        delta=np.linalg.norm(flat.astype(float)-bg,axis=1)
        fg=np.median(flat[delta>=np.percentile(delta,80)],axis=0).astype(int)
        hexcolor=lambda v:"#%02x%02x%02x"%tuple(v)
        text=" ".join(r["text"] for r in items)
        condensed=text.isupper() and (right-x)/max(1,len(text)*(bottom-y))<.75
        uniform=float(np.mean(np.std(border.astype(float),axis=0)))<22
        layers.append(Layer(text=text,font="Impact" if condensed else "Arial",x=max(0,x-18),y=max(0,y-35),w=min(W-x+18,max(80,right-x+36)),h=min(H-y+35,max(90,bottom-y+85)),size=min(200,max(22,bottom-y)),color=hexcolor(fg),background=hexcolor(bg),box=uniform and np.linalg.norm(bg-fg)>80,align="left",stroke=1))
    if not layers:raise ValueError("OCR tidak menemukan teks. Gunakan editor manual.")
    if model and model.is_file():
        # Heuristic only: subject overlap in OCR text areas suggests depth layering.
        try:
            with tempfile.TemporaryDirectory() as d:
                mask=np.asarray(segment(img,Path(d),model))
                if any(float((mask[l.y:min(H,l.y+l.h),l.x:min(W,l.x+l.w)]>160).mean())>.13 for l in layers):
                    layers.append(Layer(kind="subject",x=0,y=0,w=W,h=H))
        except (RuntimeError,ValueError,ImportError):pass
    return Design(name="Imported reference",layers=layers)
