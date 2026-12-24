"""Structured, static cover typography. Does not modify the legacy renderer."""
from __future__ import annotations
import hashlib, io, json, re, os, tempfile, urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Literal, Annotated
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageColor
from pydantic import BaseModel, Field, ConfigDict, model_validator
from . import smart_thumbnail as old
from .thumbnail import faces, regions
from .visual_fonts import font as legacy_font, fonts_dir, custom_fonts, FILES

W,H=old.W,old.H
YELLOW="#F5DE59"
WHITE="#FFFFFF"
BLACK="#111111"
ROOT=Path(__file__).resolve().parent/"subtitle_fonts"
EDITORIAL=ROOT/"editorial"
Color=Annotated[str,Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Asset=Annotated[str,Field(pattern=r"^(?:[a-f0-9]{32})?$")]
Preset=Literal["Triple Impact","Editorial Classic","Editorial Stack","Editorial Highlight","Editorial Italic"]
class Block(BaseModel):
    model_config=ConfigDict(extra="forbid")
    role:str=Field(max_length=40)
    text:str=Field("",max_length=400)
    visible:bool=True
    font:str=Field("Inter",min_length=1,max_length=100)
    weight:Literal["regular","bold"]="regular"
    italic:bool=False
    uppercase:bool=False
    size:int=Field(100,ge=24,le=250)
    color:Color=WHITE
    keyword:str=Field("",max_length=100)
    keyword_color:Color=YELLOW
    keyword_box:bool=False
    keyword_box_color:Color=YELLOW
    keyword_text_color:Color=BLACK
    letter_spacing:float=Field(0,ge=-5,le=20)
    word_spacing:int=Field(0,ge=0,le=50)
    line_spacing:int=Field(0,ge=-25,le=60)
    align:Literal["left","center","right"]="center"
    offset_x:int=Field(0,ge=-200,le=200)
    offset_y:int=Field(0,ge=-200,le=200)
    stroke:int=Field(0,ge=0,le=16)
    stroke_color:Color=BLACK
    outer_stroke:int=Field(0,ge=0,le=16)
    outer_color:Color=WHITE
    shadow:int=Field(4,ge=0,le=24)
    shadow_color:Color=BLACK
    background:Literal["none","box","marker","underline"]="none"
    background_color:Color=YELLOW
    opacity:int=Field(100,ge=0,le=100)
    padding_x:int=Field(15,ge=0,le=60)
    padding_y:int=Field(5,ge=0,le=60)
    radius:int=Field(0,ge=0,le=50)
    marker_height:int=Field(30,ge=10,le=70)
class StudioDesign(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name:Preset="Triple Impact"
    hook:str=Field("",max_length=400)
    source:Literal["auto","manual","upload"]="auto"
    time:float=Field(0,ge=0,le=86400)
    upload:Asset=""
    blocks:list[Block]=Field(min_length=2,max_length=4)
    auto_fit:bool=True
    auto_position:bool=True
    x:int=Field(50,ge=5,le=95)
    y:int=Field(72,ge=5,le=95)
    scale:int=Field(100,ge=40,le=125)
    block_spacing:int=Field(8,ge=-30,le=80)
    composition:Literal["original","cards","contextual","split"]="original"
    background:Literal["original","gradient","blur","solid","custom","cutout"]="gradient"
    background_color:Color="#242424"
    intensity:int=Field(32,ge=0,le=100)
    assets:list[Asset]=Field(default_factory=list,max_length=2)
    background_asset:Asset=""
    logo:Asset=""
    logo_size:int=Field(18,ge=6,le=40)
    logo_x:int=Field(50,ge=10,le=90)
    logo_y:int=Field(14,ge=5,le=90)
    card_scale:int=Field(100,ge=60,le=125)
    card_y:int=Field(15,ge=5,le=65)
    @model_validator(mode="after")
    def check_structure(self):
        roles=ROLES[self.name]
        if [b.role for b in self.blocks]!=roles:raise ValueError("Struktur text block tidak sesuai preset")
        if self.source=="upload" and not self.upload:raise ValueError("Upload gambar terlebih dahulu")
        return self

ROLES={"Triple Impact":["Opening","Supporting","Headline"],"Editorial Classic":["Supporting","Headline"],"Editorial Stack":["Supporting","Headline","Supporting 2","Headline 2"],"Editorial Highlight":["Supporting","Headline","Highlight"],"Editorial Italic":["Supporting","Headline"]}
NAMES=list(ROLES)

def split_hook(text,n,name):
    words=text.split()
    if not words:return [""]*n
    # Retain original word order and all words. Earlier blocks are compact,
    # the final emphasized block receives the longest phrase where possible.
    if len(words)<n:
        return [""]*(n-len(words))+words
    if name=="Editorial Stack":
        weights=[1,2,1,2]
    elif n==2:weights=[1,2]
    elif name=="Triple Impact":weights=[2,2,1] if len(words)<=7 else [2,2,3]
    else:weights=[1,1,2]
    parts=[];start=0
    for i,weight in enumerate(weights):
        remaining=len(words)-start
        if i==n-1:end=len(words)
        else:end=start+max(1,min(remaining-(n-i-1),round(remaining*weight/sum(weights[i:]))))
        parts.append(" ".join(words[start:end]));start=end
    return parts

def make(name,hook,**kwargs):
    texts=split_hook(hook,len(ROLES[name]),name)
    def b(i,**kw):return Block(role=ROLES[name][i],text=texts[i],**kw)
    support=dict(size=64,font="Inter",weight="regular")
    serif=dict(font="Playfair Display",size=150,color=YELLOW,letter_spacing=-2,line_spacing=-10)
    if name=="Triple Impact":
        blocks=[b(0,font="Archivo Black",size=84,color=BLACK,uppercase=True,background="box",shadow=0,padding_x=18,padding_y=3),b(1,font="Playfair Display",italic=True,size=110,letter_spacing=-1),b(2,font="Archivo Black",size=156,color=YELLOW,uppercase=True,letter_spacing=-3)]
    elif name=="Editorial Classic":blocks=[b(0,**support),b(1,**serif)]
    elif name=="Editorial Stack":
        alt={**serif,"font":"Bodoni Moda","size":135}
        blocks=[b(0,**support),b(1,**alt),b(2,**support),b(3,**alt)]
    elif name=="Editorial Highlight":
        blocks=[b(0,**support,align="left",offset_x=-65),b(1,**{**serif,"color":WHITE,"size":126}),b(2,**{**serif,"color":WHITE,"size":112},background="marker",offset_x=50,stroke=1,marker_height=30)]
    else:blocks=[b(0,**support),b(1,**{**serif,"font":"Cormorant Garamond","size":160},italic=True)]
    # Design settings can override globals but never the preset's fixed roles.
    return StudioDesign(name=name,hook=hook,blocks=blocks,**kwargs)

@lru_cache(maxsize=1)
def catalog():return json.loads((EDITORIAL/"catalog.json").read_text(encoding="utf-8"))

def optional_path(row):return fonts_dir()/row["file"]
def is_installed(row):
    path=optional_path(row) if row["optional"] else EDITORIAL/row["file"]
    return path.is_file() and not path.is_symlink()
def font_catalog():
    families={}
    for row in catalog():
        family=row["family"]
        item=families.setdefault(family,{"family":family,"installed":False,"optional":row["optional"],"italic":False,"bold":family not in {"Archivo Black","DM Serif Display"}})
        if is_installed(row):
            item["installed"]=True;item["italic"]|=row.get("italic",False)
    for p in ROOT.glob("*.ttf"):
        family,style=ImageFont.truetype(str(p),24).getname()
        item=families.setdefault(family,{"family":family,"installed":True,"optional":False,"italic":False,"bold":False})
        item["bold"]|="Bold" in style
    for f in custom_fonts():
        families.setdefault(f["family"],{"family":f["family"],"installed":True,"optional":False,"italic":False,"bold":False})
    for name in FILES:
        families.setdefault(name,{"family":name,"installed":True,"optional":False,"italic":True,"bold":True})
    return list(families.values())

def download_font(family):
    # Only approved, checked-in URLs. No user-controlled address or path.
    row=next((r for r in catalog() if r["family"]==family and r["optional"]),None)
    if not row:raise ValueError("Font tambahan tidak terdaftar")
    if is_installed(row):return font_catalog()
    target=fonts_dir();target.mkdir(parents=True,exist_ok=True)
    def fetch(url,sha,max_bytes):
        with urllib.request.urlopen(url,timeout=25) as response:
            data=response.read(max_bytes+1)
        if len(data)>max_bytes or hashlib.sha256(data).hexdigest()!=sha:
            raise ValueError("Checksum font/lisensi tidak sesuai. Font lama tetap digunakan.")
        return data
    data=fetch(row["url"],row["sha256"],8*1024*1024)
    license_data=fetch(row["license_url"],row["license_sha256"],128*1024)
    if ImageFont.truetype(io.BytesIO(data),24).getname()[0]!=family:raise ValueError("Font tidak sesuai katalog")
    for path,raw in [(target/row["license_file"],license_data),(optional_path(row),data)]:
        with tempfile.NamedTemporaryFile(dir=target,delete=False) as f:
            f.write(raw);tmp=Path(f.name)
        try:os.replace(tmp,path)
        finally:tmp.unlink(missing_ok=True)
    from .visual_fonts import font_path
    font_path.cache_clear();legacy_font.cache_clear();get_font.cache_clear()
    return font_catalog()

@lru_cache(maxsize=192)
def get_font(family,weight,italic,size):
    rows=[r for r in catalog() if r["family"]==family and is_installed(r)]
    if rows:
        row=next((r for r in rows if r.get("italic",False)==italic),rows[0])
        path=optional_path(row) if row["optional"] else EDITORIAL/row["file"]
        f=ImageFont.truetype(str(path),size)
        try:
            axes=f.get_variation_axes()
            vals=[max(a["minimum"],min(a["maximum"],700 if weight=="bold" else 400)) if a["name"]==b"Weight" else a["default"] for a in axes]
            f.set_variation_by_axes(vals)
        except OSError:pass
        return f
    bundled=[]
    for p in ROOT.glob("*.ttf"):
        fam,style=ImageFont.truetype(str(p),24).getname()
        if fam==family:bundled.append((p,style))
    if bundled:
        p=next((p for p,s in bundled if ("Bold" in s)==(weight=="bold")),bundled[0][0])
        return ImageFont.truetype(str(p),size)
    return legacy_font(family,"bold" if weight=="bold" else "normal",italic,size)

def face_position(image):
    small=image.resize((270,480));rects,_=faces(small);scores=regions(small,rects)
    # Default lower portrait text unless it collides with visible face.
    if rects:
        zone=min(scores,key=scores.get)
        return {"top":27,"middle":50,"bottom":73}[zone]
    return 72

def source_design(d):return old.Design(source=d.source,time=d.time,upload=d.upload)
def asset(root,ident):return Image.open(old.folder_image(root,ident,".asset.png")).convert("RGBA")
def paste_fit(canvas,img,rect,contain=False):
    x,y,w,h=rect
    result=ImageOps.contain(img,(w,h)) if contain else ImageOps.fit(img,(w,h))
    canvas.alpha_composite(result.convert("RGBA"),(x+(w-result.width)//2,y+(h-result.height)//2))
def bg_key(d):
    return (d.source,d.time,d.upload,d.composition,d.background,d.background_color,d.intensity,tuple(d.assets),d.background_asset,d.logo,d.logo_size,d.logo_x,d.logo_y,d.card_scale,d.card_y)

@lru_cache(maxsize=3)
def background_cached(root,video,mtime,model,model_mtime,key):
    source,time,upload,comp,bg,color,intensity,assets,bg_asset,logo,logo_size,lx,ly,card_scale,card_y=key
    root=Path(root);model=Path(model)
    im=ImageOps.fit(old.source_image(root,Path(video),old.Design(source=source,time=time,upload=upload)),(W,H)).convert("RGBA")
    canvas=im.copy()
    if bg=="blur":canvas=im.filter(ImageFilter.GaussianBlur(max(1,intensity/2)))
    if bg in {"solid","custom","cutout","blur"} or comp=="contextual":
        if bg in {"solid","cutout"}:canvas=Image.new("RGBA",(W,H),color)
        if bg=="custom" or comp=="contextual":
            aid=bg_asset or next(iter(assets),"")
            if aid:canvas=ImageOps.fit(asset(root,aid),(W,H))
            elif comp=="contextual":raise ValueError("Upload gambar background terlebih dahulu")
            else:raise ValueError("Upload custom background terlebih dahulu")
        if bg in {"solid","custom","cutout","blur"} or comp=="contextual":
            # Reuse deterministic mask; blur only background, not subject.
            mask=old.segment(im.convert("RGB"),root,model)
            subject=im.copy();subject.putalpha(mask);canvas.alpha_composite(subject)
    if comp=="split":
        if not assets:raise ValueError("Upload gambar pendukung terlebih dahulu")
        paste_fit(canvas,asset(root,assets[0]),(0,0,W,620))
    if bg=="gradient" and intensity:
        overlay=Image.new("RGBA",(W,H),(0,0,0,0))
        alpha=Image.new("L",(1,H))
        alpha.putdata([round(255*intensity/100*max(0,(i/H-.35)/.65)) for i in range(H)])
        overlay.putalpha(alpha.resize((W,H)));canvas.alpha_composite(overlay)
    if comp=="cards":
        if not assets:raise ValueError("Upload gambar pendukung terlebih dahulu")
        for i,aid in enumerate(assets):
            aw=round((450 if len(assets)>1 else 645)*card_scale/100)
            img=ImageOps.contain(asset(root,aid),(aw,round(390*card_scale/100)))
            frame=Image.new("RGBA",(img.width+22,img.height+22),WHITE);frame.alpha_composite(img,(11,11))
            frame=frame.rotate(7 if i%2==0 else -7,Image.Resampling.BICUBIC,expand=True)
            cx=W//2 if len(assets)==1 else int(W*(.26 if i==0 else .74))
            canvas.alpha_composite(frame,(cx-frame.width//2,int(H*card_y/100)-frame.height//2))
    if logo:
        maxsize=int(W*logo_size/100)
        im_logo=ImageOps.contain(asset(root,logo),(maxsize,maxsize))
        canvas.alpha_composite(im_logo,(int(W*lx/100)-im_logo.width//2,int(H*ly/100)-im_logo.height//2))
    return canvas

def measure(text,f,letter,word):
    # Preserve font kerning where no tracking overrides are requested.
    if not letter and not word:return f.getlength(text)
    return max(1,f.getlength(text)+max(0,len(text)-1)*letter+text.count(" ")*word)

def wrap_text(text,f,width,letter,word):
    lines=[]
    for para in text.splitlines() or [""]:
        line=""
        for token in para.split():
            # Long unbroken token is split rather than lost.
            pieces=[]
            while measure(token,f,letter,word)>width and len(token)>1:
                i=1
                while i<len(token) and measure(token[:i+1],f,letter,word)<=width:i+=1
                pieces.append(token[:i]);token=token[i:]
            for token in [*pieces,token]:
                test=(line+" "+token).strip()
                if line and measure(test,f,letter,word)>width:lines.append(line);line=token
                else:line=test
        if line:lines.append(line)
    return lines

def metrics(b,factor):
    size=max(12,round(b.size*factor));f=get_font(b.font,b.weight,b.italic,size)
    text=b.text.upper() if b.uppercase else b.text
    letter=b.letter_spacing*factor;word=b.word_spacing*factor
    pad=round(b.padding_x*factor) if b.background!="none" else 0
    available=W-100-2*pad-2*(b.stroke+b.outer_stroke+b.shadow)-abs(b.offset_x)
    lines=wrap_text(text,f,max(100,available),letter,word)
    asc,desc=f.getmetrics()
    # Tight ink bounds, rather than huge ascender/descender whitespace.
    bounds=[f.getbbox(line,anchor="lt") for line in lines]
    heights=[max(1,bb[3]-bb[1]) for bb in bounds]
    py=round(b.padding_y*factor) if b.background!="none" else 0
    gap=max(-min(heights,default=1)//3,round(b.line_spacing*factor))
    height=sum(heights)+max(0,len(lines)-1)*gap+2*py
    return dict(b=b,f=f,lines=lines,letter=letter,word=word,heights=heights,height=height,gap=gap,pad=pad,py=py,factor=factor)

def layout(d):
    active=[b for b in d.blocks if b.visible and b.text.strip()]
    if not active:return [],0
    factor=d.scale/100
    while True:
        rows=[metrics(b,factor) for b in active]
        gaps=[max(-min(a["height"],b["height"])//3,round(d.block_spacing*factor)) for a,b in zip(rows,rows[1:])]
        height=sum(r["height"] for r in rows)+sum(gaps)
        if height<=H*.72 and all(max((measure(line,r["f"],r["letter"],r["word"]) for line in r["lines"]),default=0)<=W-40 for r in rows):break
        if not d.auto_fit or factor<=.19:raise ValueError("Teks terlalu besar. Kurangi ukuran atau aktifkan Auto Fit.")
        factor*=.9
    for r,g in zip(rows,gaps+[0]):r["after"]=g
    return rows,height

def draw_line(layer,text,x,y,row):
    b=row["b"];f=row["f"];letter=row["letter"];word=row["word"]
    target=b.keyword.strip().casefold()
    # Keyword ranges are matched case-insensitively, including phrases.
    hits=[]
    if target:
        hits=[(m.start(),m.end()) for m in re.finditer(re.escape(target),text.casefold())]
    def ishit(i):return any(a<=i<c for a,c in hits)
    # Track character positions from prefix advances; glyphs retain kerning.
    # Using whole lines when no special tracking keeps normal ligatures.
    if not hits and letter==0 and word==0:pieces=[(text,x,b.color,False)]
    else:
        pieces=[]
        # keep words together if possible, split only for explicit letter spacing or highlights
        start=0
        for i in range(1,len(text)+1):
            if i==len(text) or letter or (i<len(text) and ishit(i)!=ishit(i-1)) or (word and i<len(text) and (text[i]==" " or text[i-1]==" ")):
                part=text[start:i];xx=x+measure(text[:start],f,letter,word)+(letter if start else 0) if start else x
                hit=ishit(start);pieces.append((part,xx,b.keyword_text_color if hit and b.keyword_box else b.keyword_color if hit else b.color,hit))
                start=i
    draw=ImageDraw.Draw(layer)
    if b.keyword_box:
        for a,c in hits:
            left=x+(measure(text[:a],f,letter,word)+letter if a else 0)
            right=x+measure(text[:c],f,letter,word)
            draw.rounded_rectangle((round(left-5),round(y-4),round(right+5),round(y+max(1,f.getbbox(text,anchor="lt")[3])+4)),radius=min(10,b.radius),fill=b.keyword_box_color)
    # Draw with common baseline to avoid differing glyph top alignment in fragments.
    _,top,_,_=f.getbbox(text,anchor="ls");baseline=y-top
    if b.shadow:
        shade=Image.new("RGBA",layer.size);sd=ImageDraw.Draw(shade)
        for part,xx,_,_ in pieces:
            sd.text((xx+max(1,b.shadow//4),baseline+max(1,b.shadow//3)),part,font=f,anchor="ls",fill=(*ImageColor.getrgb(b.shadow_color),175),stroke_width=b.stroke+b.outer_stroke,stroke_fill=(*ImageColor.getrgb(b.shadow_color),175))
        layer.alpha_composite(shade.filter(ImageFilter.GaussianBlur(b.shadow/3)))
    draw=ImageDraw.Draw(layer)
    for part,xx,col,_ in pieces:
        if b.outer_stroke:draw.text((xx,baseline),part,font=f,anchor="ls",fill=col,stroke_width=b.stroke+b.outer_stroke,stroke_fill=b.outer_color)
        draw.text((xx,baseline),part,font=f,anchor="ls",fill=col,stroke_width=b.stroke,stroke_fill=b.stroke_color)

def render(root,video,d,model,preview_width=W,overlay_only=False):
    root.mkdir(exist_ok=True,parents=True)
    canvas=Image.new("RGBA",(W,H)) if overlay_only else background_cached(str(root),str(video),video.stat().st_mtime_ns if video.exists() else 0,str(model),model.stat().st_mtime_ns if model.exists() else 0,bg_key(d)).copy()
    if overlay_only:
        canvas=Image.new("RGBA",(W,H))
        if d.logo:
            im=ImageOps.contain(asset(root,d.logo),(int(W*d.logo_size/100),)*2)
            canvas.alpha_composite(im,(int(W*d.logo_x/100)-im.width//2,int(H*d.logo_y/100)-im.height//2))
    ratio=preview_width/W
    if preview_width!=W:canvas=canvas.resize((preview_width,round(H*ratio)),Image.Resampling.LANCZOS)
    rows,height=layout(d)
    y=max(45,min(H-45-height,round(d.y*H/100-height/2)))
    for row in rows:
        b=row["b"];f=row["f"];py=row["py"];pad=row["pad"];ty=y+b.offset_y+py
        for line,ink in zip(row["lines"],row["heights"]):
            width=measure(line,f,row["letter"],row["word"])
            center=d.x*W/100+b.offset_x
            if b.align=="left":x=center-(W-100)/2
            elif b.align=="right":x=center+(W-100)/2-width
            else:x=center-width/2
            x=max(35+pad,min(W-35-pad-width,x))
            yy=max(25,min(H-25-ink,ty))
            # Canonical 1080 layout; rasterize only the requested preview size.
            shape=Image.new("RGBA",canvas.size);dr=ImageDraw.Draw(shape)
            fill=(*ImageColor.getrgb(b.background_color),round(b.opacity*2.55))
            if b.background=="box":r=(x-pad,yy-py,x+width+pad,yy+ink+py)
            elif b.background=="marker":r=(x-pad,yy+ink*(1-b.marker_height/100),x+width+pad,yy+ink+py)
            elif b.background=="underline":r=(x-pad,yy+ink+max(2,py),x+width+pad,yy+ink+max(5,py+4))
            else:r=None
            if r:dr.rounded_rectangle(tuple(round(v*ratio) for v in r),radius=round(ratio*min(b.radius,max(0,round((r[3]-r[1])/2)))),fill=fill)
            if ratio==1:draw_line(shape,line,x,yy,row)
            else:
                scaled=b.model_copy(update={k:round(getattr(b,k)*ratio) for k in ("stroke","outer_stroke","shadow","radius")})
                small={**row,"b":scaled,"f":get_font(b.font,b.weight,b.italic,max(6,round(f.size*ratio))),"letter":row["letter"]*ratio,"word":row["word"]*ratio}
                draw_line(shape,line,x*ratio,yy*ratio,small)
            canvas.alpha_composite(shape)
            ty+=ink+row["gap"]
        y+=row["height"]+row["after"]
    return canvas if overlay_only else canvas.convert("RGB")

def preview(root,video,d,model):
    im=render(root,video,d,model,preview_width=540)
    buf=io.BytesIO();im.save(buf,"JPEG",quality=87)
    import base64
    return "data:image/jpeg;base64,"+base64.b64encode(buf.getvalue()).decode()
