"""Rule-based narrative cues. No generated product claims or external AI."""
from __future__ import annotations
import math
import re
from pathlib import Path
from .video import run_ffmpeg, encode_video
from .subtitles import srt_text, write_json

STYLE = {
    "Cinematic Editorial": {"accent":"&H00D9D2FF","font":"Georgia","size":61,"zoom":.055,"motion":"fade"},
    "Dynamic UGC": {"accent":"&H0063E3FF","font":"Arial","size":72,"zoom":.10,"motion":"pop"},
    "Minimalist": {"accent":"&H00E2EEDE","font":"Arial","size":55,"zoom":.025,"motion":"fade"},
}
PATTERNS = {
    "cta": r"\b(cek|klik|keranjang|checkout|beli|pesan|link|order|dapatkan)\b",
    "problem": r"\b(masalah|susah|ribet|bau|kering|rusak|boros|capek|kesal|bingung|sulit|kusam|takut|cepat hilang|mudah luntur|tidak awet|tidak tahan lama)\b",
    "agitate": r"\b(makin|terus|banget|parah|padahal|malah|setiap|berulang)\b",
    "solution": r"\b(solusi|pakai|gunakan|coba|produk|ini dia|caranya)\b",
    "benefit": r"\b(mudah|praktis|hemat|awet|ringan|lembut|wangi|wanginya|nyaman|cepat|bersih|bantu|manfaat|tahan lama|terjangkau)\b",
    "before": r"\b(dulu|sebelum|awalnya|tadinya)\b",
    "after": r"\b(sekarang|setelah|hasilnya|akhirnya|jadi lebih)\b",
}
LABELS = {"hook":"Attention","problem":"Problem","agitate":"Agitate","benefit":"Benefit",
          "solution":"Solution","before":"Before","after":"After","cta":"Action","interest":"Interest",
          "desire":"Desire","bridge":"Bridge","transformation":"Transformation"}
RANKS = {"AIDA":["benefit","solution","problem","after","agitate","before"],
         "PAS":["problem","agitate","solution","benefit","before","after"],
         "BAB":["before","after","solution","benefit","problem","agitate"]}
STOP = set("yang dan untuk dengan dari ini itu pada saja kamu anda ada tidak bisa sudah akan juga lebih kalau aku kita jadi ya di ke nya punya produk".split())

# Accent is reserved for contextual phrase captions; the currently spoken word
# always uses a separate, high-contrast yellow regardless of editing style.
ACTIVE_COLOR = "&H0047E0FD&"  # ASS BBGGRR = RGB #FDE047
WHITE_COLOR = "&H00FFFFFF&"
# Extractive only: every matched phrase is copied from reviewed narration.
_NEGATION = r"(?:(?:tidak|tak|nggak|enggak|gak|ga|belum|kurang|bukan|jangan)\s+)?"
_CONTEXT_PHRASES = (
    r"(?:aroma|wangi|wanginya)\s+(?:cepat hilang|tahan lama|lebih awet|lebih lembut)",
    r"(?:tahan lama|cepat hilang|mudah luntur|mudah rusak|lebih awet|lebih nyaman|lebih praktis|lebih hemat|lebih ringan|lebih bersih)",
    r"(?:mudah dipakai|mudah digunakan|gampang dipakai|praktis digunakan|harga terjangkau|hemat biaya|tidak ribet|tanpa ribet)",
    r"(?:hasilnya terlihat|bikin nyaman|bikin wangi|kulit kering|kulit kusam|bau badan)",
    r"(?:cek|klik|lihat)\s+(?:detail produk|keranjang kuning|keranjang|link produk|link)",
    r"(?:checkout sekarang|beli sekarang|pesan sekarang)",
)
_NEGATION_RE = re.compile(r"\b(?:tidak|tak|nggak|enggak|gak|ga|belum|kurang|bukan|jangan)\b", re.I)
_GENERIC = {"produk","pakai","gunakan","coba","solusi","caranya","dulu","sebelum",
            "awalnya","tadinya","sekarang","setelah","hasilnya","akhirnya","jadi",
            "makin","terus","banget","padahal","malah","setiap","cek","klik","link",
            "beli","pesan","order","checkout","keranjang","dapatkan"}

def contextual_overlay(text: str, keywords: list[str], role: str, product: str) -> str:
    """Return a short exact speech excerpt, never an internal framework label.

    If negation is outside a proposed excerpt, preserve the short entire cue
    or skip it rather than accidentally reversing a product claim.
    """
    clean = " ".join(text.split()).strip()
    if not clean:
        return ""
    for phrase in _CONTEXT_PHRASES:
        match = re.search(r"\b"+_NEGATION+phrase+r"\b", clean, re.I)
        if match:
            outside = clean[:match.start()]+" "+clean[match.end():]
            if _NEGATION_RE.search(outside):
                return clean if len(clean.split())<=7 and len(clean)<=58 else ""
            return match.group(0)
    useful = set(keywords)-_GENERIC-STOP
    if useful and 2<=len(clean.split())<=5 and len(clean)<=48:
        return clean
    # Product name is provided by the user, not a fabricated claim.
    if role=="hook":
        return product.strip()[:45]
    return ""

def analyze(cues: list[dict], product: str, problem: str, framework: str, style: str, total: float) -> dict:
    terms={w for w in re.findall(r"\w+",(product+" "+problem).lower()) if len(w)>2 and w not in STOP}
    events=[]
    used=set()
    for i,c in enumerate(cues):
        low=c["text"].lower()
        roles=[key for key in ["cta",*RANKS[framework]] if re.search(PATTERNS[key],low)]
        role="hook" if i==0 else (roles[0] if roles else None)
        if role=="solution" and framework=="BAB":
            role="bridge"
        if role=="benefit" and framework=="AIDA":
            role="desire" if "interest" in used else "interest"
        if role=="problem" and framework=="BAB" and "before" not in used:
            role="before"
        tokens=re.findall(r"\w+",low)
        keywords=list(dict.fromkeys(w for w in tokens if w in terms or any(re.fullmatch(pattern,w) for pattern in PATTERNS.values())))[:4]
        if role and (role not in used or role=="cta"):
            used.add(role)
            end=min(total,max(c["end"],c["start"]+1.2),c["start"]+2.5,
                    cues[i+1]["start"] if i+1<len(cues) else total)
            if end-c["start"]>=.4:
                events.append({"role":role,"label":LABELS[role],"start":c["start"],"end":end,
                               "text":c["text"],"keywords":keywords,
                               "overlay_text":contextual_overlay(c["text"],keywords,role,product),
                               "zoom":STYLE[style]["zoom"] if role in {"hook","problem","before","after","desire","cta","benefit"} else 0,
                               "source":"narrative"})
        c["keywords"]=keywords
    if "cta" not in used and total>=1.2:
        # Neutral overlay: clearly editorial, not a fabricated spoken claim.
        start=max(0,total-2.3)
        events=[e for e in events if e["end"]<=start]
        events.append({"role":"cta","label":"Cek detail produk","start":start,"end":total,
                       "text":"Cek detail produk","overlay_text":"Cek detail produk","keywords":[],"zoom":0,"source":"editorial"})
    return {"engine":"rule-based-v1.1","framework":framework,"style":style,"product":product,
            "problem":problem,"events":events,"captions":cues}

def ass_stamp(t:float)->str:
    cs=round(max(0,t)*100)
    h,cs=divmod(cs,360000); m,cs=divmod(cs,6000); s,cs=divmod(cs,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"

def safe_text(text:str)->str:
    return text.replace("\\","＼").replace("{","｛").replace("}","｝").replace("\n"," ")

def wrap_tags(tokens:list[str], decorated:list[str], width:int=26)->str:
    out=[]; count=0
    for token, styled in zip(tokens,decorated):
        if count and count+1+len(token)>width:
            out.append(r"\N"); count=0
        elif count:
            out.append(" "); count+=1
        out.append(styled); count+=len(token)
    return "".join(out)

def word_intervals(cue: dict) -> list[tuple[float,float,int]]:
    """Disjoint timeline; -1 is a pause (phrase remains visible, no word active).

    Use Whisper boundaries without extending a spoken word into a pause.
    Revised/imported text without verified word timestamps gets an explicit
    evenly spaced estimate, not a claimed forced alignment.
    """
    tokens=cue["text"].split()
    if not tokens:
        return []
    start,end=float(cue["start"]),float(cue["end"])
    if end<=start:
        return []
    words=cue.get("words") or []
    try:
        aligned=len(words)==len(tokens) and all(
            math.isfinite(float(w["start"])) and math.isfinite(float(w["end"])) and
            float(w["end"])>float(w["start"]) for w in words
        )
    except (KeyError,TypeError,ValueError):
        aligned=False
    if not aligned:
        seconds=(end-start)/len(tokens)
        return [(start+i*seconds,end if i==len(tokens)-1 else start+(i+1)*seconds,i)
                for i in range(len(tokens))]
    intervals=[]
    cursor=start
    for i,word in enumerate(words):
        a=max(cursor,start,min(end,float(word["start"])))
        if a>cursor:
            intervals.append((cursor,a,-1))
        b=max(a,min(end,float(word["end"])))
        if i+1<len(words):
            b=min(b,max(a,float(words[i+1]["start"])))
        if b>a:
            intervals.append((a,b,i))
        cursor=b
    if cursor<end:
        intervals.append((cursor,end,-1))
    return intervals

def build_ass(direction:dict, settings:dict)->str:
    style=STYLE[direction["style"]]
    color=style["accent"]
    mode=settings["caption_mode"]
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,{style["size"]},&H00FFFFFF,{color},&H00120F16,&H50120F16,-1,0,0,0,100,100,0,0,1,4,2,2,90,90,330,1
Style: Accent,{style["font"]},55,{color},{color},&H00120F16,&H50120F16,-1,-1,0,0,100,100,0,0,1,3,2,8,100,100,210,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    studio=settings.get("subtitle_studio")
    visual=settings.get("subtitle_visual")
    if studio:
        from .subtitle_studio import rows, StudioStyle, emit, config_for_settings
        studio=StudioStyle.model_validate(config_for_settings(settings))
        header=header.replace("\n[Events]",rows(studio)+"\n[Events]")
    elif visual:
        from .subtitle_visual import style_rows, emit_visual
        header=header.replace("\n[Events]",style_rows(visual)+"\n[Events]")
    lines=[]
    def event(start,end,sty,text,layer=0):
        if round(end*100)>round(start*100):
            lines.append(f"Dialogue: {layer},{ass_stamp(start)},{ass_stamp(end)},{sty},,0,0,0,,{text}\n")
    for c in direction["captions"]:
        if studio:
            emit(c,studio,event)
            continue
        if visual:
            emit_visual(c,visual,event)
            continue
        tokens=c["text"].split()
        keywords=set(c.get("keywords",[]))
        if not tokens:
            continue
        def decorated(active=-1):
            parts=[]
            for i,t in enumerate(tokens):
                keyword=re.sub(r"[^\w]","",t.lower()) in keywords
                x=safe_text(t)
                if i==active:
                    # Active word must be visually different even when it is
                    # itself a contextual keyword; all neighboring words stay white.
                    x=r"{\1c"+ACTIVE_COLOR+r"\bord6}"+x+r"{\1c"+WHITE_COLOR+r"\bord4}"
                elif mode=="phrase" and keyword:
                    x=r"{\1c"+color+r"&}"+x+r"{\1c"+WHITE_COLOR+"}"
                parts.append(x)
            return wrap_tags(tokens,parts)
        pop=r"{\fscx86\fscy86\t(0,120,\fscx105\fscy105)\t(120,220,\fscx100\fscy100)\fad(30,60)}"
        fade=r"{\fad(70,90)}"
        anim=pop if style["motion"]=="pop" else fade
        if mode=="word":
            for start,end,active in word_intervals(c):
                event(start,end,"Caption",decorated(active))
        else:
            event(c["start"],c["end"],"Caption",anim+decorated())
    if settings["motion"]:
        for e in direction["events"]:
            # Framework stage is metadata only. Never display e["label"].
            # Clean opening: keep narrative events for zoom, not automatic titles.
            if e.get("role")=="hook" or (e["start"] < 3+direction.get("opening_hook",{}).get("added_seconds",0) and e.get("role")!="cta"):
                continue
            from .video_cover import config as cover_config
            cover=cover_config(settings)
            if cover.enabled and cover.type=="overlay" and e["start"] < cover.duration:
                continue
            text=e.get("overlay_text","")
            if not text:
                continue
            if style["motion"]=="pop":
                animation=r"{\an8\move(540,145,540,220,0,200)\fad(120,160)}"
            else:
                animation=r"{\an8\pos(540,220)\fad(170,180)\fscx94\fscy94\t(0,260,\fscx100\fscy100)}"
            event(e["start"],e["end"],"Accent",animation+wrap_tags(text.split(),[safe_text(t) for t in text.split()],width=24),1)
    return header+"".join(lines)

def render(prepared:Path, out:Path, direction:dict, settings:dict, total:float,
           music:Path|None, progress, cover_image=None) -> Path:
    from .visual_direction import plan
    from .smart_audio import filter_graph, state as audio_state
    from .smart_color import state as color_state
    if progress and settings.get("motion") and settings.get("auto_zoom"):
        progress(0.,"Menganalisis Contextual Zoom 2.0")
    direction = {**direction, "zoom_engine":"contextual-v2", "zoom_events":plan(prepared,direction,total,settings)}
    direction["smart_color"]=color_state(settings)
    direction["smart_audio"]=audio_state(settings,total,music is not None)
    out.mkdir(parents=True,exist_ok=True)
    write_json(out/"creative_direction.json",direction)
    from .video_cover import append_graph, output_captions
    (out/"reviewed.srt").write_text(srt_text(output_captions(direction["captions"],settings)),encoding="utf-8")
    (out/"motion.ass").write_text(build_ass(direction,settings),encoding="utf-8")
    vf=video_filters(direction,settings)
    from .visual_fonts import custom_fonts, fonts_dir, shared_font_path
    import shutil
    custom=next((item for item in custom_fonts() if item["family"]==(settings.get("subtitle_visual") or {}).get("font")),None)
    from .subtitle_studio import stage_font
    if stage_font(settings,out):
        vf[-1]+=":fontsdir=fonts"
    elif custom:
        (out/"fonts").mkdir(exist_ok=True)
        shutil.copy2(shared_font_path(custom["file"]),out/"fonts"/custom["file"])
        vf[-1]+=":fontsdir=fonts"
    args=["-i",str(prepared.resolve())]
    hook=direction.get("opening_hook",{})
    graph=[]
    audio="[0:a:0]"
    video="[0:v:0]"
    inputs=1
    if hook.get("action")=="cold_copy":
        # Independent inputs avoid buffering an entire earlier sequence in
        # split/asplit when the selected hook is far into the source.
        args+=["-i",str(prepared.resolve())]
        inputs+=1
        a,b=hook["start_frame"],hook["end_frame"]
        samples=(b-a)*1600  # exactly 48000/30 samples per video frame
        graph += [
            f"[0:v:0]fps=30:start_time=0,trim=start_frame={a}:end_frame={b},setpts=N/(30*TB)[hv]",
            f"[0:a:0]aresample=48000:async=1:first_pts=0,atrim=start_sample={a*1600}:end_sample={b*1600},asetpts=N/SR/TB,apad=whole_len={samples},atrim=end_sample={samples}[ha]",
            "[1:v:0]fps=30:start_time=0,setpts=N/(30*TB)[ov]",
            "[1:a:0]aresample=48000:async=1:first_pts=0,asetpts=N/SR/TB[oa]",
            "[hv][ha][ov][oa]concat=n=2:v=1:a=1[tv][ta]",
        ]
        video="[tv]"; audio="[ta]"
    music_index=None
    if music and direction["smart_audio"]["music_active"]:
        args += ["-stream_loop","-1","-i",str(music.resolve())]
        music_index=inputs
    audio_filters,audio,_=filter_graph(audio,music_index,settings,total)
    graph.extend(audio_filters)
    from .video_cover import config as cover_config
    cover=cover_config(settings)
    if cover.enabled and cover.type=="overlay":
        base_filters=vf[:-1] or ["null"]
        graph += [video+",".join(base_filters)+"[cover_base]"]
        video,audio,total=append_graph(args,graph,"[cover_base]",audio,settings,total,cover_image,inputs+(music_index is not None))
        graph += [video+vf[-1]+"[v]"]
        video="[v]"
    else:
        fade_source=None
        if cover.enabled and cover.transition=="fade":
            graph += [video+",".join(vf[:-1] or ["null"])+"[precover]","[precover]split=2[main_base][freeze_base]","[main_base]"+vf[-1]+"[v]"]
            fade_source="[freeze_base]"
        else:
            graph += [video+",".join(vf)+"[v]"]
        video,audio,total=append_graph(args,graph,"[v]",audio,settings,total,cover_image,inputs+(music_index is not None),fade_source=fade_source)
    # Filter complex uses the actual composed time axis. Subtitle and zoom
    # run after concat, and background music is continuous across the join.
    args += ["-filter_complex",";".join(graph),"-map",video,"-map",audio,
             "-t",f"{total:.6f}",*encode_video(),"final.tmp.mp4"]
    run_ffmpeg(args,out,total,progress,"Rendering final")
    (out/"final.tmp.mp4").replace(out/"final.mp4")
    return out/"final.mp4"


def video_filters(direction,settings):
    from .visual_direction import zoom_filter
    from .framing import filters as framing_filters, limit_zoom
    vf=framing_filters(settings)
    if settings["motion"] and settings["auto_zoom"]:
        # Legacy preview callers don't run face analysis; fallback to the
        # same sparse schedule and restrained center framing.
        events=direction.get("zoom_events")
        if events is None:
            from .visual_direction import schedule
            total=max((c["end"] for c in direction["captions"]),default=0.)
            events=[{**e,"zoom":e["fallback_zoom"],"anchor_x":.5,"anchor_y":.5}
                    for e in schedule(direction,total)]
        vf.extend(zoom_filter(limit_zoom(events,settings)))
    from .smart_color import video_filters as color_filters
    vf.extend(color_filters(settings))
    vf.append("ass=motion.ass")
    return vf
