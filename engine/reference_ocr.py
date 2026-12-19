"""Bounded local reference OCR. No network, no new dependencies, no image retention."""
from __future__ import annotations

import csv
import io
import logging
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from .visual_fonts import font

LOG = logging.getLogger("aas")
W, H = 1080, 1920
RESAMPLE = Image.Resampling.LANCZOS


@dataclass
class Word:
    text: str
    conf: float
    box: tuple[int, int, int, int]


@dataclass
class Line:
    words: list[Word]
    variant: str

    @property
    def box(self):
        return union([w.box for w in self.words])

    @property
    def text(self):
        return " ".join(w.text for w in self.words)

    @property
    def conf(self):
        return sum(w.conf * len(w.text) for w in self.words) / sum(len(w.text) for w in self.words)

    @property
    def norm(self):
        return "".join(c for c in self.text.casefold() if c.isalnum())


def union(boxes):
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def overlap(a, b):
    """Intersection / smaller area, and IoU; reject unrelated touching lines."""
    inter = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    aa = (a[2] - a[0]) * (a[3] - a[1])
    ab = (b[2] - b[0]) * (b[3] - b[1])
    return inter / max(1, min(aa, ab)), inter / max(1, aa + ab - inter)


def variants(im):
    rgb = np.asarray(im).astype(np.float32)
    gray = ImageOps.grayscale(im)
    g = np.asarray(gray).astype(np.float32)
    local = np.asarray(gray.filter(ImageFilter.GaussianBlur(max(3, min(im.size) / 64)))).astype(np.float32)
    def binary(mask):
        return Image.fromarray(np.uint8(~mask) * 255)
    # Absolute, local and chromatic contrast complement the unmodified photo.
    # Threshold on original pixels before upscale to avoid interpolated noise.
    chroma = rgb.max(axis=2) - rgb.min(axis=2)
    return [
        ("original", im, 11),
        ("local-light", binary(g-local > 17), 11),
        ("light", binary(g > 170), 11),
        ("color", binary((chroma > 45) & (rgb.max(axis=2) > 160) & (g > 105)), 11),
        ("contrast", ImageOps.autocontrast(gray, cutoff=1).filter(ImageFilter.SHARPEN), 6),
        ("local-dark", binary(local-g > 17), 11),
        ("high-light", binary(g > 190), 6),
        ("auto-layout", ImageOps.autocontrast(gray, cutoff=1), 3),
    ]


class Runner:
    def __init__(self, tessdata, folder, logger):
        self.logger=logger
        exe = os.environ.get("AAS_TESSERACT", "tesseract")
        self.exe = shutil.which(exe)
        if not self.exe:
            raise ValueError("Tesseract tidak ditemukan. Periksa AAS_TESSERACT lalu restart server.")
        self.tessdata = Path(tessdata)
        langs = [lang for lang in ("eng", "ind") if (self.tessdata / (lang + ".traineddata")).is_file()]
        if not langs:
            raise ValueError("Data OCR eng/ind tidak ditemukan. Periksa folder models/smart-thumbnail/tessdata.")
        self.lang = "+".join(langs)
        self.folder = Path(folder)
        self.deadline = time.monotonic() + 45
        self.attempts = 0
        self.success = 0
        self.errors = []

    def call(self, image, name, psm, original_box, scale):
        left, top, right, bottom = original_box
        remaining = self.deadline-time.monotonic()
        if remaining < 0.5 or self.attempts >= 24:
            return []
        self.attempts += 1
        width, height = max(1, round(image.width*scale)), max(1, round(image.height*scale))
        # White padding for binary images; photo padding uses edge median.
        fill = 255 if image.mode == "L" else tuple(int(v) for v in np.median(np.asarray(image)[0], axis=0))
        pad = 16
        prepared = ImageOps.expand(image.resize((width,height), RESAMPLE), border=pad, fill=fill)
        path = self.folder / "ocr.png"
        prepared.save(path)
        start = time.monotonic()
        try:
            run = subprocess.run([self.exe, str(path), "stdout", "--tessdata-dir", str(self.tessdata),
                                  "-l", self.lang, "--psm", str(psm), "-c", "tessedit_create_tsv=1"],
                                 capture_output=True, encoding="utf-8", errors="replace",
                                 timeout=min(8,remaining), check=True,
                                 env={**os.environ, "OMP_THREAD_LIMIT":"1"})
        except (OSError, subprocess.SubprocessError) as exc:
            self.errors.append(type(exc).__name__)
            self.logger.warning("reference_ocr pass=%s psm=%s failed=%s",name,psm,type(exc).__name__)
            return []
        reader=csv.DictReader(io.StringIO(run.stdout),delimiter="\t")
        required={"text","conf","left","top","width","height","block_num","par_num","line_num"}
        if not required.issubset(reader.fieldnames or []):
            self.errors.append("InvalidTSV")
            self.logger.warning("reference_ocr pass=%s psm=%s failed=invalid_tsv",name,psm)
            return []
        self.success += 1
        groups = {}
        sx,sy = width/image.width,height/image.height
        for row in reader:
            try:
                text=row["text"].strip()
                conf=float(row["conf"])
                if not re.search(r"[^\W_]", text, re.UNICODE) or not math.isfinite(conf) or conf<15:
                    continue
                x,y,w,h=(int(row[k]) for k in ("left","top","width","height"))
                box=(max(left,round(left+(x-pad)/sx)),max(top,round(top+(y-pad)/sy)),
                     min(right,round(left+(x+w-pad)/sx)),min(bottom,round(top+(y+h-pad)/sy)))
                if box[2]-box[0]<2 or box[3]-box[1]<3:
                    continue
                key=tuple(row[k] for k in ("block_num","par_num","line_num"))
                groups.setdefault(key,[]).append(Word(text[:150],conf,box))
            except (TypeError,KeyError,ValueError):
                continue
        lines=[Line(sorted(words,key=lambda w:w.box[0]),name) for words in groups.values()]
        self.logger.info("reference_ocr pass=%s psm=%s lines=%s words=%s confidence=%.1f elapsed_ms=%d",
                 name,psm,len(lines),sum(len(l.words) for l in lines),
                 max((l.conf for l in lines),default=0),1000*(time.monotonic()-start))
        return lines


def similar(a,b):
    from difflib import SequenceMatcher
    return SequenceMatcher(None,a,b,autojunk=False).ratio()


def choose_lines(lines, im):
    # Rank complete line hypotheses, not individual OCR words: mixing competing
    # overlapping passes can duplicate words or corrupt reading order.
    ranked=[]
    for line in lines:
        if not line.norm:
            continue
        w,h=line.box[2]-line.box[0],line.box[3]-line.box[1]
        if h<max(4,im.height*.012) or w<max(4,im.width*.012):
            continue
        support=len({other.variant for other in lines if other.variant!=line.variant
                     and overlap(other.box,line.box)[1]>.35 and similar(other.norm,line.norm)>.70})
        exact=len({other.variant for other in lines if other.variant!=line.variant and overlap(other.box,line.box)[1]>.35 and other.norm==line.norm})
        score=line.conf+min(support,4)*5+min(exact,4)*12+min(len(line.norm),30)*.4
        if len(line.norm)<3:score-=15
        # A short/high-confidence item is allowed if repeated (e.g. CTA, number).
        accepted=(line.conf>=50 and support>=1 and len(line.norm)>=2) or (line.conf>=88 and len(line.norm)>=4)
        if len(line.norm)==1:
            accepted=line.conf>=75 and support>=1 and (line.norm.isdigit() or line.norm in ("a","i"))
        ranked.append((score,accepted,line))
    ranked.sort(key=lambda x:x[0],reverse=True)
    selected=[]
    for score,accepted,line in ranked:
        if not accepted:
            continue
        if any(overlap(line.box,l.box)[0]>.42 and overlap(line.box,l.box)[1]>.18 for l in selected):
            continue
        selected.append(line)
        if len(selected)>=16:break
    if not selected and ranked:
        # Low-confidence fallback only if there is plausible text to review.
        _,_,best=ranked[0]
        if best.conf>=30 and len(best.norm)>=3:selected=[best]
    return sorted(selected,key=lambda l:(l.box[1],l.box[0]))


def refine_line(runner,im,line):
    x,y,r,b=line.box;h=b-y
    # Small padding prevents clipping ascenders; OCR on original crop can recover
    # spacing that is lost on binary threshold or a full busy frame.
    pad_x=max(4,round(h*.55));pad_y=max(2,round(h*.09))
    box=(max(0,x-pad_x),max(0,y-pad_y),min(im.width,r+pad_x),min(im.height,b+pad_y))
    crop=im.crop(box)
    scale=min(3.,1800/max(crop.size))
    options=[line]+runner.call(crop,"region-original",7,box,scale)
    gray=ImageOps.grayscale(crop);g=np.asarray(gray).astype(float)
    bg=np.asarray(gray.filter(ImageFilter.GaussianBlur(max(3,h/4)))).astype(float)
    local=Image.fromarray(np.uint8(~(g-bg>13))*255)
    options+=runner.call(local,"region-local",7,box,scale)
    eligible=[]
    for candidate in options:
        if not candidate.norm:continue
        same=similar(line.norm,candidate.norm)
        if same<.72 or overlap(candidate.box,line.box)[1]<.42:continue
        if re.findall(r"\d+",candidate.text)!=re.findall(r"\d+",line.text):continue
        # Preserve well-recognized strings. Prefer explicit spaces on equivalent
        # strings when confidence is close and OCR actually observed the split.
        score=candidate.conf+ (8 if candidate.norm==line.norm else 0) + min(4,len(candidate.words))*2
        eligible.append((score,candidate))
    return max(eligible,key=lambda x:x[0])[1] if eligible else line


def glyph_info(im,word):
    x,y,r,b=word.box
    pad=max(2,round((b-y)*.07))
    region=im.crop((max(0,x-pad),max(0,y-pad),min(im.width,r+pad),min(im.height,b+pad)))
    a=np.asarray(region).astype(float)
    border=np.concatenate((a[0],a[-1],a[:,0],a[:,-1]))
    bg=np.median(border,axis=0)
    crop=np.asarray(im.crop(word.box)).astype(float)
    delta=np.linalg.norm(crop-bg,axis=2)
    strong=crop[delta>=max(15,np.percentile(delta,75))]
    if not len(strong):strong=crop.reshape(-1,3)
    # Most frequent quantized color among strong-contrast pixels; refine within
    # that bin. This is more stable than averaging mixed foreground/background.
    bins=(strong//32).astype(int)
    _,ids,counts=np.unique(bins,axis=0,return_inverse=True,return_counts=True)
    fg=np.median(strong[ids==counts.argmax()],axis=0)
    dist=np.linalg.norm(crop-fg,axis=2)
    mask=(dist<max(24,np.linalg.norm(fg-bg)*.48)) & (delta>max(10,np.linalg.norm(fg-bg)*.30))
    yy,xx=np.nonzero(mask)
    if len(xx)>=max(4,mask.size*.035):
        l,t,rr,bb=xx.min(),yy.min(),xx.max()+1,yy.max()+1
        if (rr-l)>=2 and (bb-t)>=3:
            word=Word(word.text,word.conf,(x+int(l),y+int(t),x+int(rr),y+int(bb)))
            mask=mask[t:bb,l:rr]
    return word,fg,bg,mask


def estimate_style(text,mask):
    # Compare shape of recognized glyphs against available system faces.
    # This estimates broad style, not exact font identity.
    if not mask.any() or not text.strip():
        return "Arial",True,False
    target=np.asarray(Image.fromarray(np.uint8(mask)*255).resize((128,48),RESAMPLE),dtype=float)/255
    ratio=mask.shape[1]/max(1,mask.shape[0])
    results=[]
    for family in ("Arial","Georgia","Times New Roman","Impact"):
        for bold,italic in ((False,False),(True,False),(False,True),(True,True)):
            if family=="Impact" and (not bold or italic):continue
            try:
                f=font(family,"bold" if bold else "normal",italic,80)
                if family=="Impact" and "impact" not in f.getname()[0].casefold():continue
                x,y,r,b=f.getbbox(text)
                if r<=x or b<=y:continue
                shape=Image.new("L",(r-x+4,b-y+4));ImageDraw.Draw(shape).text((2-x,2-y),text,font=f,fill=255)
                box=shape.getbbox()
                if not box:continue
                shape=shape.crop(box)
                trial=np.asarray(shape.resize((128,48),RESAMPLE),dtype=float)/255
                dice=2*np.sum(np.minimum(target,trial))/max(1,np.sum(target)+np.sum(trial))
                score=dice-.11*abs(math.log(max(.03,ratio/(shape.width/shape.height))))
                results.append((score,family,bold,italic))
            except (OSError,RuntimeError,ValueError):continue
    if not results:return "Arial",True,False
    _,family,bold,italic=max(results,key=lambda x:x[0])
    return family,bold,italic


def hexcolor(x):
    return "#"+"".join(f"{int(round(v)):02x}" for v in np.clip(x,0,255))


def infer_box(im,box,fg,bg):
    """Detect a contrasting flat surround, not an exact original box shape."""
    x,y,r,b=box;h=b-y
    d=max(2,round(h*.13));far=max(d+1,round(h*.65))
    def border(pad):
        a=np.asarray(im.crop((max(0,x-pad),max(0,y-pad),min(im.width,r+pad),min(im.height,b+pad))),dtype=float)
        return np.concatenate((a[0],a[-1],a[:,0],a[:,-1]))
    near=border(d);outer=border(far)
    inner_bg=np.median(near,axis=0)
    return (np.mean(np.std(near,axis=0))<20 and
            np.linalg.norm(inner_bg-fg)>80 and
            np.linalg.norm(inner_bg-np.median(outer,axis=0))>48 and
            np.linalg.norm(inner_bg-bg)<45)


def make_layers(im,lines):
    scale=min(W/im.width,H/im.height)
    ox=(W-im.width*scale)/2;oy=(H-im.height*scale)/2
    layers=[]
    for line in lines:
        items=[]
        for word in line.words:
            word,fg,bg,mask=glyph_info(im,word)
            style=estimate_style(word.text,mask)
            items.append((word,fg,bg,style))
        groups=[]
        for item in items:
            if groups:
                prev=groups[-1][-1]
                a,b=prev[0].box,item[0].box
                h1,h2=a[3]-a[1],b[3]-b[1]
                gap=b[0]-a[2]
                similar_color=np.linalg.norm(prev[1]-item[1])<48
                # Small letters (i/a) should not split a phrase; strongly
                # distinct size or color should produce independent text layers.
                size_close=min(h1,h2)/max(h1,h2)>=.70 or (min(len(prev[0].text),len(item[0].text))==1 and not (prev[0].text.isdigit() or item[0].text.isdigit()))
                styles_close=prev[3]==item[3] or (prev[3][0]==item[3][0] and prev[3][2]==item[3][2]) or min(len(prev[0].text),len(item[0].text))<=1
                numeric_split=(prev[0].text.isdigit() != item[0].text.isdigit()) and (min(h1,h2)/max(h1,h2)<.85 or prev[3]!=item[3])
                if similar_color and size_close and styles_close and not numeric_split and gap<max(h1,h2)*1.1 and sum(len(v[0].text)+1 for v in groups[-1])+len(item[0].text)<=100:
                    groups[-1].append(item);continue
            groups.append([item])
        for group in groups:
            text=" ".join(item[0].text for item in group)[:400]
            box=union([item[0].box for item in group])
            representative=max(group,key=lambda item:len(item[0].text))
            family,bold,italic=representative[3]
            fg=np.median([item[1] for item in group],axis=0)
            bg=np.median([item[2] for item in group],axis=0)
            gx,gy,gr,gb=(ox+box[0]*scale,oy+box[1]*scale,ox+box[2]*scale,oy+box[3]*scale)
            f=font(family,"bold" if bold else "normal",italic,100)
            fbox=f.getbbox(text)
            size=max(12,min(250,round(min((gb-gy)*100/max(1,fbox[3]-fbox[1]),min(W-48,gr-gx)*100/max(1,f.getlength(text))))))
            f=font(family,"bold" if bold else "normal",italic,size)
            asc,desc=f.getmetrics();fb=f.getbbox(text)
            length=math.ceil(f.getlength(text))
            width=min(W,max(30,math.ceil(gr-gx)+48,length+48))
            padding=min(22,max(2,width//20))
            line_count=1 if length<=width-2*padding else math.ceil(length/max(1,width-2*padding))+1
            height=min(H,max(30,line_count*(asc+desc)+2*padding+4))
            x=max(0,min(W-width,round(gx-padding)))
            y=max(0,min(H-height,round(gy-(height-asc-desc)//2-fb[1])))
            layers.append(dict(text=text,x=x,y=y,w=width,h=height,font=family,size=size,
                               color=hexcolor(fg),background=hexcolor(bg),box=infer_box(im,box,fg,bg),bold=bold,
                               italic=italic,align="left",stroke=0,spacing=0))
            if len(layers)>=20:return layers
    return layers


def analyze_reference(image,tessdata,logger=None):
    logger=logger or LOG
    start=time.monotonic()
    # Working size cap keeps numpy memory bounded. Do not crop reference; OCR
    # coordinates stay on a single proportional image coordinate system.
    im=ImageOps.exif_transpose(image).convert("RGB")
    im.thumbnail((1500,1500),RESAMPLE)
    with tempfile.TemporaryDirectory(prefix="aas-reference-") as temp:
        runner=Runner(tessdata,temp,logger)
        scale=min(4.,1800/max(im.size))
        all_lines=[]
        for name,pic,psm in variants(im):
            all_lines+=runner.call(pic,name,psm,(0,0,*im.size),scale)
        if not runner.success:
            raise ValueError("OCR tidak dapat dijalankan. Periksa Tesseract dan data bahasa; lihat daily log.")
        chosen=choose_lines(all_lines,im)
        if not chosen or max(l.conf for l in chosen)<60:
            # Overlapping tiles add a second opportunity for text on a busy
            # reference with no credible full-image read, at any vertical position.
            for i,(top,bottom) in enumerate(((0,.45),(.28,.73),(.56,1.))):
                box=(0,round(top*im.height),im.width,round(bottom*im.height))
                crop=im.crop(box)
                if crop.height<8:continue
                tile_scale=min(4.,1800/max(crop.size))
                all_lines+=runner.call(crop,f"tile-{i}",11,box,tile_scale)
            chosen=choose_lines(all_lines,im)
        refined=[refine_line(runner,im,l) if i<6 else l for i,l in enumerate(chosen)]
        layers=make_layers(im,refined)
        logger.info("reference_ocr result attempts=%s successful=%s lines=%s layers=%s elapsed_ms=%d",
                 runner.attempts,runner.success,len(refined),len(layers),1000*(time.monotonic()-start))
        return layers
