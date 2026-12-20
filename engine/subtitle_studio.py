"""Offline global subtitle style. Separate storage keeps 0.5.0 rollback readable."""
from pathlib import Path
from functools import lru_cache
from typing import Literal
import shutil, math
from PIL import ImageFont
from pydantic import BaseModel, ConfigDict, Field, field_validator
from .visual_fonts import custom_fonts, fonts_dir, shared_font_path
from .subtitle_visual import color

ROOT=Path(__file__).resolve().parent/"subtitle_fonts"
BUNDLED={(name, "bold" if "Bold" in style else "regular"):p
         for p in ROOT.glob("*.ttf") for name,style in [ImageFont.truetype(str(p),24).getname()]}
BASE_FONTS=("Bebas Neue","Montserrat","Poppins","Bungee","Inter")
CASE_FONTS={"Bebas Neue":"Oswald","Bungee":"Chakra Petch"}
REFINEMENT_FIELDS={"box_text","box_color","box_radius","shadow"}
class StudioStyle(BaseModel):
    model_config=ConfigDict(extra="forbid")
    font:str="Bebas Neue"
    size:int=Field(42,ge=18,le=75)
    primary:str=Field("#ffffff",pattern=r"^#[0-9a-fA-F]{6}$")
    active:str=Field("#ffe600",pattern=r"^#[0-9a-fA-F]{6}$")
    uppercase:bool=True
    box_text:str=Field("#000000",pattern=r"^#[0-9a-fA-F]{6}$")
    box_color:str=Field("#ffffff",pattern=r"^#[0-9a-fA-F]{6}$")
    box_radius:int=Field(7,ge=0,le=40)
    shadow:float=Field(0,ge=0,le=6)
    animation:Literal["pop","bounce","glow","box","underline","color"]="pop"
    stroke:float=Field(2.5,ge=0,le=12)
    stroke_color:str=Field("#000000",pattern=r"^#[0-9a-fA-F]{6}$")
    background:str=Field("#000000",pattern=r"^#[0-9a-fA-F]{6}$")
    opacity:int=Field(0,ge=0,le=100)
    preset_id:Literal["tiktok-viral","reels-karaoke","youtube-shorts","neon-cyber","minimal-dark"]="tiktok-viral"
    padding_x:int=Field(8,ge=0,le=40)
    padding_y:int=Field(4,ge=0,le=30)
    radius:int=Field(6,ge=0,le=40)
    letter_spacing:float=Field(3,ge=-3,le=12)
    word_spacing:int=Field(12,ge=0,le=40)
    weight:Literal["regular","bold"]="regular"
    chunk:int=Field(3,ge=0,le=5) # 0 = full cue
    long_lines:Literal["auto","single","wrap"]="auto"
    x:int=Field(50,ge=5,le=95)
    y:int=Field(78,ge=5,le=95)
    @field_validator("font")
    @classmethod
    def valid_font(cls,v):
        if v not in BASE_FONTS and v not in {f["family"] for f in custom_fonts()}:raise ValueError("Font tidak tersedia")
        return v

def font_file(family,weight="regular"):
    if family in BASE_FONTS or family in CASE_FONTS.values():
        path=BUNDLED.get((family,weight)) or BUNDLED.get((family,"regular"))
        if not path:raise ValueError("Font lokal tidak tersedia: "+family)
        return family,path
    custom=next((x for x in custom_fonts() if x["family"]==family),None)
    if custom:return family,shared_font_path(custom["file"])
    raise ValueError("Font tidak tersedia: "+family)

def font_info(family,weight="regular"):
    effective,path=font_file(family,weight)
    return {"requested":family,"effective":effective,"file":path.name,"weight":weight,"bundled":path.parent==ROOT}

def effective_font(c):
    # Keep the requested family and weight unchanged so toggling ON restores it.
    if not c.uppercase and c.font in CASE_FONTS:
        return CASE_FONTS[c.font], "bold"
    return c.font,c.weight

def config_for_settings(settings):
    base=settings.get("subtitle_studio")
    if not base:return None
    # Store extensions outside the v0.5.1 strict model; source-only rollback
    # can still read all projects, including those edited after update.
    defaults={"shadow":3 if base.get("preset_id")=="minimal-dark" else 0}
    extra=settings.get("subtitle_studio_refinement",{})
    return StudioStyle.model_validate({**defaults,**base,**{k:v for k,v in extra.items() if k in REFINEMENT_FIELDS}}).model_dump()

def save_config(settings,c):
    cfg=StudioStyle.model_validate(c).model_dump()
    settings["subtitle_studio"]={k:v for k,v in cfg.items() if k not in REFINEMENT_FIELDS}
    settings["subtitle_studio_refinement"]={k:v for k,v in cfg.items() if k in REFINEMENT_FIELDS}

def stage_font(settings,out):
    c=config_for_settings(settings)
    if not c:return False
    cfg=StudioStyle.model_validate(c)
    _,path=font_file(*effective_font(cfg))
    dest=out/"fonts";dest.mkdir(exist_ok=True)
    shutil.copy2(path,dest/path.name)
    return True

def preset(id,name,**kwargs):
    return {"id":id,"name":name,"builtin":True,"config":StudioStyle(preset_id=id,**kwargs).model_dump()}
PRESETS=[
 preset("tiktok-viral","TikTok Viral"),
 preset("reels-karaoke","Reels Karaoke",font="Montserrat",size=34,uppercase=False,animation="glow",primary="#e2e8f0",active="#22c55e",stroke=0,opacity=85,chunk=4,y=82,padding_x=14,padding_y=7,radius=12,letter_spacing=.5,word_spacing=6,weight="bold"),
 preset("youtube-shorts","YouTube Shorts",font="Poppins",size=36,animation="bounce",active="#ff2d55",stroke=3,opacity=60,y=75,padding_x=12,padding_y=6,radius=8,letter_spacing=1.5,word_spacing=8,weight="bold"),
 preset("neon-cyber","Neon Cyber",font="Bungee",size=30,animation="glow",primary="#00f0ff",active="#ff007a",stroke=2,opacity=90,chunk=2,y=70,padding_x=12,padding_y=6,radius=4,letter_spacing=2,word_spacing=10),
 preset("minimal-dark","Minimal Dark",font="Inter",size=30,uppercase=False,animation="box",primary="#cbd5e1",active="#ffffff",stroke=0,background="#0a0e1a",shadow=3,opacity=80,chunk=5,y=85,padding_x=16,padding_y=8,radius=10,letter_spacing=0,word_spacing=5,weight="bold"),
]
def default_style(sharing=False):
    return PRESETS[-1 if sharing else 0]["config"].copy()

HEADER="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""
EVENTS="\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
@lru_cache(maxsize=64)
def font_scale(file):
    # libass maps ASS font size to line metric height, canvas/Pillow use EM.
    # Derive a scale from the local font, not from a global magic constant.
    ft=ImageFont.truetype(str(file),1000)
    return sum(ft.getmetrics())/1000

def rows(c):
    family,weight=effective_font(c)
    family,file=font_file(family,weight)
    factor=font_scale(file)
    bold=-1 if weight=="bold" and (family,"bold") in BUNDLED else 0
    def row(name,outline,stroke):
        return f"Style: {name},{family},{c.size*2*factor:.3f},{color(c.primary)},{color(c.active)},{color(outline)},&HFF000000,{bold},0,0,0,100,100,{c.letter_spacing*2},0,1,{stroke},0,5,0,0,0,1\n"
    return f"; AAS-StudioScale: {factor:.3f}\n"+row("Studio",c.stroke_color,0)+row("StudioStroke",c.stroke_color,c.stroke)+row("StudioGlow",c.active,0)+row("StudioShape",c.stroke_color,0)+(row("StudioShadow","#000000",0) if c.shadow else "")

def shape(x,y,w,h,fill,r=0):
    r=max(0,min(r,w/2,h/2))
    pts=[]
    for cx,cy,start in [(w-r,r,-90),(w-r,h-r,0),(r,h-r,90),(r,r,180)]:
        pts.extend((cx+r*math.cos(math.radians(start+i*15)),cy+r*math.sin(math.radians(start+i*15))) for i in range(7))
    path="m "+" ".join(str(round(v)) for v in pts[0])+" l "+" ".join(str(round(v)) for p in pts[1:] for v in p)
    return r"{\an7\pos("+f"{round(x)},{round(y)}"+r")\p1\bord0\shad0\1c"+fill[:2]+fill[4:]+r"\1a&H"+fill[2:4]+r"&}"+path+r"{\p0}"

def emit(cue,c,event):
    from .creative import word_intervals,safe_text
    tokens=cue["text"].split()
    if not tokens:return
    displayed=[t.upper() if c.uppercase else t for t in tokens]
    _,file=font_file(*effective_font(c))
    size=c.size*2
    factor=font_scale(file)
    f=ImageFont.truetype(str(file),size)
    px,py,radius=c.padding_x*2,c.padding_y*2,c.radius*2
    spacing=c.letter_spacing*2
    margin=40+px+math.ceil(c.stroke+ (24 if c.animation=="glow" else size*.14 if c.animation in ("pop","bounce") else 0))
    width_limit=max(120,1080-2*margin)
    def tw(i,ft):
        token=displayed[i]
        return max(1,ft.getlength(token)+spacing*max(0,len(token)-1))
    def gap(ft):return max(26 if c.animation=="box" else 0,ft.getlength(" ")+c.word_spacing*2)
    def measure(ids,ft):return sum(tw(i,ft) for i in ids)+gap(ft)*max(0,len(ids)-1)
    groups=[];group=[]
    maxwords=c.chunk or len(tokens)
    for i in range(len(tokens)):
        if group and (len(group)>=maxwords or (c.long_lines=="single" and measure(group+[i],f)>width_limit)):
            groups.append(group);group=[]
        group.append(i)
    if group:groups.append(group)
    layouts=[]
    for ids in groups:
        lines=[];line=[]
        for i in ids:
            if line and measure(line+[i],f)>width_limit:
                lines.append(line);line=[]
            line.append(i)
        if line:lines.append(line)
        page_rows=4 if c.long_lines=="wrap" else 2 if c.long_lines=="auto" else 1
        for j in range(0,len(lines),page_rows):
            layouts.append(lines[j:j+page_rows])
    lookup={i:g for g,lines in enumerate(layouts) for line in lines for i in line}
    active_group=0
    for a,b,active in word_intervals(cue):
        if active>=0:active_group=lookup[active]
        lines=layouts[active_group]
        fs=size;ft=f
        while fs>8 and max(measure(line,ft) for line in lines)>width_limit:
            fs-=2;ft=ImageFont.truetype(str(file),fs)
        step=round(fs*1.22);height=step*len(lines)
        y=max(40+py,min(1920-40-py-height,1920*c.y/100-height/2))
        total=max(measure(line,ft) for line in lines)
        cx=max(margin+total/2,min(1080-margin-total/2,1080*c.x/100))
        if c.opacity:
            event(a,b,"StudioShape",shape(cx-total/2-px,y-py,total+2*px,height+2*py,color(c.background,c.opacity),radius),0)
        for line in lines:
            w=measure(line,ft);x=cx-w/2
            for i in line:
                token=displayed[i];width=tw(i,ft);tx=x
                active_now=i==active
                pos=rf"\an5\pos({round(tx+width/2)},{round(y+step/2)})\fs{fs*factor:.3f}"
                tag=pos
                ms=max(1,round((b-a)*1000))
                if active_now and c.animation=="pop":
                    duration=min(ms,240);half=max(1,round(duration*.45))
                    tag+=rf"\fscx85\fscy85\t(0,{half},\fscx120\fscy120)\t({half},{duration},\fscx100\fscy100)"
                elif active_now and c.animation=="bounce":
                    tag+=r"\fscx100\fscy100"
                    for start in range(0,ms,300):
                        mid=start+150;end=start+300
                        tag+=rf"\t({start},{mid},\fscx120\fscy120)\t({mid},{end},\fscx100\fscy100)"
                if active_now and c.animation=="box":
                    event(a,b,"StudioShape",shape(tx-12,y+3,width+24,step-6,color(c.box_color),c.box_radius*2),1)
                if active_now and c.animation=="underline":
                    event(a,b,"StudioShape",shape(tx,y+step-4,width,5,color(c.active)),1)
                txt=safe_text(token);col=color(c.box_text if active_now and c.animation=="box" else c.active if active_now else c.primary)
                if active_now and c.animation=="glow":
                    for offset in range(0,ms,33):
                        pulse=(1-math.cos(2*math.pi*offset/600))/2
                        blur=2+10*pulse
                        alpha=round(180-100*pulse)
                        event(a+offset/1000,min(b,a+(offset+33)/1000),"StudioGlow","{"+pos+rf"\bord{2+4*pulse:.2f}\blur{blur:.2f}\1c"+col+rf"\1a&H{alpha:02X}&\3a&H{alpha:02X}&"+"}"+txt,2)
                if c.shadow:
                    # Independent soft, offset text shadow, behind the sharp stroke/fill.
                    # Preserve pop/bounce scale transforms on the shadow layer.
                    shadow_tag=tag.replace(r"\pos("+f"{round(tx+width/2)},{round(y+step/2)}"+")",r"\pos("+f"{round(tx+width/2)},{round(y+step/2+c.shadow*1.4)}"+")",1)
                    event(a,b,"StudioShadow","{"+shadow_tag+rf"\blur{c.shadow*1.6:.2f}\1c"+color("#000000")+r"\1a&H85&"+"}"+txt,2)
                if c.stroke:
                    event(a,b,"StudioStroke","{"+tag+r"\1c"+color(c.stroke_color)+"}"+txt,3)
                event(a,b,"Studio","{"+tag+r"\1c"+col+"}"+txt,4)
                x+=width+gap(ft)
            y+=step

def build(cues,config):
    from .creative import ass_stamp
    c=StudioStyle.model_validate(config)
    events=[]
    def event(a,b,sty,txt,layer):
        if round(b*100)>round(a*100):events.append(f"Dialogue: {layer},{ass_stamp(a)},{ass_stamp(b)},{sty},,0,0,0,,{txt}\n")
    for cue in cues:emit(cue,c,event)
    return HEADER+rows(c)+EVENTS+"".join(events)
SAMPLE=[{"start":0.0,"end":3.6,"text":"Jangan takut untuk mulai sekarang","words":[]}]

