"""Versioned visual settings, independent of project content."""
from pathlib import Path
from threading import RLock
from typing import Literal
import json, os, uuid
from pydantic import BaseModel, Field, ConfigDict, field_validator
from .visual_fonts import custom_fonts

Color = str
FONTS = ("Arial", "Georgia", "Times New Roman", "Segoe UI", "Verdana", "Impact", "Trebuchet MS")
Font = str
class Visual(BaseModel):
    model_config = ConfigDict(extra="forbid")
    font: Font = "Arial"
    @field_validator("font")
    @classmethod
    def registered_font(cls,v):
        if v not in FONTS and v not in {x["family"] for x in custom_fonts()}:raise ValueError("Font tidak terdaftar")
        return v
    size: int = Field(72, ge=22, le=150)
    weight: Literal["normal","bold"] = "bold"
    italic: bool = False
    primary: Color = Field("#FFFFFF", pattern=r"^#[0-9a-fA-F]{6}$")
    align: Literal["left","center","right"] = "center"
    stroke: int = Field(4, ge=0, le=12)
    shadow: int = Field(3, ge=0, le=12)

class CoverStyle(Visual):
    size: int = Field(98, ge=28, le=160)
    accent: Color = Field("#FDE047", pattern=r"^#[0-9a-fA-F]{6}$")
    highlight: Literal["auto","manual","off"] = "auto"
    position: Literal["auto","top","middle","bottom"] = "auto"
    gradient: bool = True
    line_break: Literal["auto","manual"] = "auto"
    adaptive: bool = True
    layout: Literal["legacy","editorial","dynamic","minimal","retro","premium","brutalist","collage"] = "legacy"

class SubtitleStyle(Visual):
    secondary: Color = Field("#E4D7C3", pattern=r"^#[0-9a-fA-F]{6}$")
    active: Color = Field("#FDE047", pattern=r"^#[0-9a-fA-F]{6}$")
    x: int = Field(50, ge=5, le=95)
    y: int = Field(80, ge=5, le=95)
    width: int = Field(84, ge=30, le=90)
    max_words: int = Field(6, ge=1, le=16)
    max_lines: int = Field(2, ge=1, le=4)
    spacing: int = Field(6, ge=0, le=30)
    background: Color = Field("#101018", pattern=r"^#[0-9a-fA-F]{6}$")
    opacity: int = Field(0, ge=0, le=100)
    animation: Literal["none","pop","bounce","fade","slide","scale"] = "none"
    mode: Literal["word","phrase"] = "word"
    effect: Literal["highlight","box","editorial","plain","single","impact","split","banner"] = "highlight"

MODELS = {"cover": CoverStyle, "subtitle": SubtitleStyle}
def preset(kind, name, **settings):
    return {"id":name.lower().replace(" ","-"),"name":name,"builtin":True,
            "config":MODELS[kind](**settings).model_dump()}
PRESETS = {
    "cover":[preset("cover","Cinematic Editorial",font="Georgia",italic=True,layout="editorial"),
             preset("cover","Dynamic Bold",font="Impact",size=115,accent="#FFDD49",align="left",layout="dynamic"),
             preset("cover","Clean Minimalist",font="Segoe UI",weight="normal",size=82,accent="#D8F4E5",stroke=1,shadow=2,layout="minimal"),
             preset("cover","Retro Editorial",font="Times New Roman",italic=True,accent="#F4B183",primary="#FFF1D6",align="left",layout="retro"),
             preset("cover","Premium Cinematic",font="Georgia",size=110,accent="#E7C990",layout="premium"),
             preset("cover","Brutalist",font="Impact",size=122,primary="#161616",accent="#BFFF65",layout="brutalist",align="left",stroke=0,shadow=0),
             preset("cover","Creative Collage",font="Arial",size=98,primary="#FFFFFF",accent="#FFAEBA",layout="collage")],
    "subtitle":[preset("subtitle","Karaoke Highlight",size=65),
                preset("subtitle","Active Word Box",effect="box",size=68,active="#161616",background="#FDE047",opacity=100),
                preset("subtitle","Editorial Typography",font="Georgia",italic=True,effect="editorial",mode="phrase",animation="fade",size=65),
                preset("subtitle","Minimalist Caption",weight="normal",effect="plain",mode="phrase",size=53,stroke=2,shadow=1,animation="fade"),
                preset("subtitle","Single Word Pop",effect="single",max_words=1,size=98,animation="pop"),
                preset("subtitle","Cinematic Phrase",font="Georgia",mode="phrase",effect="editorial",animation="scale",size=68),
                preset("subtitle","Bold Impact",font="Impact",effect="impact",mode="phrase",size=94,animation="pop",max_words=5,max_lines=2),
                preset("subtitle","Split Typography",font="Arial",effect="split",mode="phrase",size=84,animation="slide",max_words=6,max_lines=2),
                preset("subtitle","Solid Banner",effect="banner",mode="phrase",size=62,background="#222233",opacity=92,animation="fade",max_words=7)]
}

# Old presets and custom records remain available to legacy documents and
# internal compatibility tests. Only these three are offered to current users.
ACTIVE_SUBTITLE_IDS=("karaoke-highlight","active-word-box","solid-banner")
ACTIVE_SUBTITLE_PRESETS=[next(p for p in PRESETS["subtitle"] if p["id"]==ident) for ident in ACTIVE_SUBTITLE_IDS]


class TemplateStore:
    def __init__(self,path:Path):
        self.path=path
        self.lock=RLock()
    def load(self):
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {"cover":{"custom":[],"default":PRESETS["cover"][0]["id"]},
                "subtitle":{"custom":[],"default":None}}
    def save(self,data):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
        os.replace(tmp,self.path)
    def list(self,kind):
        with self.lock:
            d=self.load()[kind]
            return {"templates":PRESETS[kind]+[{**t,"config":MODELS[kind].model_validate(t["config"]).model_dump()} for t in d["custom"]],"default":d["default"]}
    def default(self,kind):
        d=self.list(kind)
        return next((t["config"] for t in d["templates"] if t["id"]==d["default"]),None)
    def active_subtitles(self):
        """Fixed catalog; do not mutate the stored legacy/custom template file."""
        with self.lock:
            default=self.load()["subtitle"]["default"]
            if default not in ACTIVE_SUBTITLE_IDS:
                default=ACTIVE_SUBTITLE_IDS[0]
            return {"templates":ACTIVE_SUBTITLE_PRESETS,"default":default}
    def active_subtitle_default(self):
        catalog=self.active_subtitles()
        return next(t["config"].copy() for t in catalog["templates"] if t["id"]==catalog["default"])
    def change(self,kind,action,tid=None,name=None,config=None):
        with self.lock:
            data=self.load(); d=data[kind]; items=PRESETS[kind]+d["custom"]
            found=next((x for x in items if x["id"]==tid),None)
            if action in ("duplicate","delete","default") and not found:
                raise ValueError("Template tidak ditemukan")
            if action in ("save","duplicate"):
                name=(name or "").strip()
                if not name or len(name)>80:
                    raise ValueError("Nama template wajib (maksimal 80 karakter)")
                if any(x["name"].casefold()==name.casefold() for x in items):
                    raise ValueError("Nama template sudah digunakan")
                visual=MODELS[kind].model_validate(found["config"] if action=="duplicate" else config).model_dump()
                d["custom"].append({"id":uuid.uuid4().hex,"name":name,"builtin":False,"config":visual})
            elif action=="delete":
                if found["builtin"]: raise ValueError("Preset bawaan tidak dapat dihapus")
                d["custom"]=[x for x in d["custom"] if x["id"]!=tid]
                if d["default"]==tid: d["default"]=PRESETS[kind][0]["id"] if kind=="cover" else None
            elif action=="default": d["default"]=tid
            else: raise ValueError("Operasi tidak valid")
            self.save(data)
            return self.list(kind)
