"""Sharing-only, offline editorial direction for a single chronological take.

All timestamps refer to prepared video. No generated lines, reordered shots,
sales prompts, or changes to audio timing. Face analysis is optional.
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Literal

SharingProfile = Literal["natural_dynamic", "cinematic_editorial", "dynamic_pop"]
PROFILES = {
    "natural_dynamic": {"zoom": .12, "fallback": .035, "cooldown": 5., "grade": "natural", "font": "Arial", "size": 54},
    "cinematic_editorial": {"zoom": .18, "fallback": .05, "cooldown": 4.5, "grade": "warm_cinematic", "font": "Georgia", "size": 58},
    "dynamic_pop": {"zoom": .22, "fallback": .06, "cooldown": 3.5, "grade": "vibrant_pop", "font": "Arial", "size": 62},
}
MAX_EVENTS = 24
TOPIC = re.compile(r"\b(pertama|kedua|ketiga|berikutnya|selanjutnya|terakhir|intinya|kesimpulannya|first|next|finally)\b", re.I)
EMPHASIS = re.compile(r"\b(penting|ingat|ternyata|jujur|percaya|jangan|bukan|tidak|belajar|kenapa|karena|important|never|remember|why)\b", re.I)
NUMBER = re.compile(r"\b(?:\d+|satu|dua|tiga|empat|lima)\b", re.I)

def is_sharing(settings):
    return settings.get("content_mode") == "sharing"

def profile(settings):
    return PROFILES.get(settings.get("sharing_profile"), PROFILES["cinematic_editorial"])

def analyze(cues, settings, total):
    """Classify literal reviewed phrases, never infer or add spoken claims."""
    p = profile(settings)
    captions = copy.deepcopy(cues)
    beats = []
    last = -100.
    for i, cue in enumerate(captions):
        a, b = float(cue["start"]), min(total, float(cue["end"]))
        words = cue["text"].split()
        if not words or not all(map(math.isfinite, (a,b))) or b <= a:
            continue
        role = "normal"
        if i == 0:
            role = "opening"
        elif TOPIC.search(cue["text"]):
            role = "chapter"
        elif NUMBER.search(cue["text"]):
            role = "number"
        elif EMPHASIS.search(cue["text"]) or "?" in cue["text"]:
            role = "emphasis"
        # Accent styles replace, not duplicate, the ordinary caption.
        # Keep long phrases and densely packed consecutive cues readable.
        if role != "normal" and (len(words)>9 or len(cue["text"])>68 or b-a<.72 or a-last<2.2):
            role = "normal"
        if role != "normal":
            last=a
        cue["sharing_role"] = role
        if b-a >= .75 and role != "normal":
            beats.append({"start":a,"end":min(b,a+3.2),"role":role,"score":4 if role=="opening" else 3 if role=="chapter" else 2})
    # If ordinary narration has no keywords, gently vary framing on spaced
    # sentence boundaries, not on a blind timer.
    for cue in captions[1:]:
        a,b=cue["start"],cue["end"]
        if cue.get("sharing_role")=="normal" and b-a>=1.5 and len(cue["text"].split())>=4:
            beats.append({"start":a,"end":min(b,a+2.7),"role":"rhythm","score":1})
    chosen=[]
    for e in sorted(beats,key=lambda e:(-e["score"],e["start"])):
        if len(chosen)>=MAX_EVENTS: break
        if any(e["start"]<v["end"]+p["cooldown"] and v["start"]<e["end"]+p["cooldown"] for v in chosen):
            continue
        chosen.append(e)
    return {"engine":"sharing-director-v1","content_mode":"sharing","profile":settings.get("sharing_profile","cinematic_editorial"),
            "captions":captions,"events":sorted(chosen,key=lambda e:e["start"]),"duration":total,
            "opening_hook":{"action":"none","added_seconds":0},"timeline_policy":"chronological_prepared"}

def cut_times(prepared, total):
    try:
        data=json.loads((prepared.parent/"cut_map.json").read_text(encoding="utf-8"))
        if data.get("outcome")!="applied": return []
        intervals=data["kept_intervals"]
        result=[]; elapsed=0.
        for a,b in intervals[:-1]:
            if not math.isfinite(a+b) or not 0<=a<b: return []
            elapsed+=b-a
            if .3<elapsed<total-.3:result.append(elapsed)
        return result
    except (OSError,ValueError,TypeError,KeyError):
        return []

def transitions(direction, cuts, settings):
    """Decorate selected existing cuts or chapter starts, never alter timeline."""
    result=[]
    name=direction["profile"]
    # Prefer simple cuts. Extra effects are restricted to isolated changes.
    last=-100.
    for t in cuts:
        if t-last<3: continue
        result.append({"time":round(t,4),"kind":"jump_cut","duration":0.})
        last=t
    if name=="natural_dynamic":
        return result
    last=-100.
    for e in direction["events"]:
        if e["role"]!="chapter": continue
        t=e["start"]
        if t<1 or t>direction["duration"]-.25 or t-last<9: continue
        # Effects last just a few frames, use only modest brightness change.
        kind="warm_flash" if name=="cinematic_editorial" or len([r for r in result if r["kind"]!="jump_cut"])%2==0 else "soft_motion_blur"
        result.append({"time":round(t,4),"kind":kind,"duration":.16})
        last=t
        if sum(r["kind"]!="jump_cut" for r in result)>=4: break
    return sorted(result,key=lambda e:e["time"])

def _detect(prepared, times, model_dir=None):
    """Local OpenCV: optional YuNet model, otherwise bundled Haar cascade.
    Seek sparse samples only, reuse detector. Missing/ambiguous samples fail safe.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return {}, "unavailable"
    detector=None
    if model_dir:
        model=Path(model_dir)/"sharing"/"face_detection_yunet.onnx"
        if model.is_file():
            try: detector=cv2.FaceDetectorYN.create(str(model),"",(270,480),.85,.3,20)
            except Exception: detector=None
    cascade=None
    if detector is None:
        try:
            cascade=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
            if cascade.empty(): return {}, "unavailable"
        except Exception: return {}, "unavailable"
    cap=cv2.VideoCapture(str(prepared))
    if not cap.isOpened(): return {}, "unavailable"
    result={}
    try:
        for t in times:
            cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
            ok,frame=cap.read()
            if not ok:
                result[t]=[]; continue
            frame=cv2.resize(frame,(270,480),interpolation=cv2.INTER_AREA)
            if detector:
                _, rects=detector.detect(frame)
                rects=[] if rects is None else rects[:,:4]
            else:
                rects=cascade.detectMultiScale(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY),scaleFactor=1.1,minNeighbors=5,minSize=(24,24))
            result[t]=[(float(x)/270,float(y)/480,float(w)/270,float(h)/480) for x,y,w,h in rects]
    except Exception:
        return {}, "unavailable"
    finally: cap.release()
    return result, "yunet" if detector is not None else "haar"

def grade_correction(prepared, total):
    """Conservative exposure adjustment, measured offline. Never force a
    neutral white balance from a colored background or face alone."""
    try:
        import numpy as np
        from .thumbnail import extract_frame
        samples=[]
        for f in (.15,.5,.85):
            img=extract_frame(prepared,max(0.,min(total-.04,total*f)),135,240)
            samples.append(np.asarray(img.convert("L"),dtype=float).ravel()/255.)
        pixels=np.concatenate(samples)
        median=float(np.median(pixels)); hi=float(np.quantile(pixels,.95))
        lo=float(np.quantile(pixels,.05))
        # Intentionally dark/bright scenes should stay recognizable.
        brightness=max(-.025,min(.025,(.46-median)*.13))
        if hi>.95: brightness=min(brightness,0.)
        if lo<.03: brightness=max(brightness,0.)
        return {"method":"sampled_luma","median":round(median,4),"brightness":round(brightness,4)}
    except Exception:
        return {"method":"neutral_fallback","brightness":0.}

def plan(prepared, direction, settings, model_dir=None):
    from .visual_direction import safe_crop
    p=profile(settings)
    events=direction["events"]
    samples=[[round(e["start"]+(e["end"]-e["start"])*f,3) for f in (.08,.29,.50,.71,.92)] for e in events]
    times=sorted({t for row in samples for t in row})
    # Cache only within one immutable prepared clip, times, detector/model.
    # Model/detector changes trigger fresh analysis; never cache failure.
    boxes={}; detector="unavailable"
    try:
        import cv2
        st=prepared.stat()
        model=Path(model_dir)/"sharing"/"face_detection_yunet.onnx" if model_dir else None
        signature=[st.st_size,st.st_mtime_ns,cv2.__version__, times, model.stat().st_mtime_ns if model and model.is_file() else None]
        key=hashlib.sha256(json.dumps(signature).encode()).hexdigest()
        cache=prepared.parent/"sharing_faces.json"
        try:
            saved=json.loads(cache.read_text(encoding="utf-8"))
            if saved["key"]==key:
                boxes={float(t):v for t,v in saved["boxes"].items()}
                detector=saved["detector"]
        except (OSError,ValueError,KeyError,TypeError): pass
        if detector=="unavailable":
            boxes,detector=_detect(prepared,times,model_dir)
            if detector!="unavailable":
                try:
                    tmp=cache.with_suffix(".tmp")
                    tmp.write_text(json.dumps({"key":key,"boxes":boxes,"detector":detector}),encoding="utf-8")
                    tmp.replace(cache)
                except OSError: pass
    except Exception: pass
    planned=[]
    for event,row in zip(events,samples):
        rects=[boxes.get(t,[]) for t in row]
        fallback={"zoom":p["fallback"],"anchor_x":.5,"anchor_y":.5,"framing":"center_fallback"}
        if detector=="unavailable":
            crop=fallback
        elif any(len(r)>1 for r in rects):
            crop={**fallback,"zoom":0.,"framing":"multiple_faces"}
        elif not all(len(r)==1 for r in rects):
            crop={**fallback,"zoom":0.,"framing":"uncertain_face"}
        else:
            # Face-safe crop across the whole beat, including margins. Avoid
            # jitter, abrupt tracking or cropping off a rapidly moving subject.
            crop=safe_crop([r[0] for r in rects],p["zoom"],p["fallback"])
        motion="punch" if event["role"]=="opening" or direction["profile"]=="dynamic_pop" and event["role"] in {"emphasis","number","chapter"} else "smooth"
        planned.append({**event,**crop,"motion":motion})
    return {**direction,"zoom_events":planned,"face_detector":detector,
            "transitions":transitions(direction,cut_times(prepared,direction["duration"]),settings),
            "grade":p["grade"],"grade_correction":grade_correction(prepared,direction["duration"])}

def build_ass(direction, settings):
    if settings.get("subtitle_studio"):
        from .subtitle_studio import build, config_for_settings
        return build(direction["captions"],config_for_settings(settings))
    from .creative import ass_stamp, safe_text, wrap_tags, word_intervals
    p=profile(settings)
    # Single caption lane; editorial cards use their own type hierarchy.
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""
    for name,font,size,col in (
        ("SharingNormal","Arial",p["size"],"&H00FFFFFF"),
        ("SharingHeadline",p["font"],p["size"]+11,"&H00FFFFFF"),
        ("SharingEmphasis","Arial",p["size"]+7,"&H00FFFFFF"),
        ("SharingSupport","Arial",p["size"]-10,"&H00FFFFFF"),
        ("SharingNumber",p["font"],p["size"]+9,"&H0047E0FD"),
    ):
        header+=f"Style: {name},{font},{size},{col},&H0047E0FD,&H00171113,&H70171113,-1,0,0,0,100,100,0,0,1,4,2,2,100,100,385,1\n"
    header+="\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    rows=[]
    def emit(a,b,sty,text):
        if round(b*100)>round(a*100):
            rows.append(f"Dialogue: 0,{ass_stamp(a)},{ass_stamp(b)},{sty},,0,0,0,,{text}\n")
    for cue in direction["captions"]:
        words=cue["text"].split()
        if not words: continue
        role=cue.get("sharing_role","normal")
        # Keep text and words exactly as reviewed; no invented headlines.
        if role in ("opening","chapter","number","emphasis"):
            sty="SharingHeadline" if role in ("opening","chapter") else "SharingNumber" if role=="number" else "SharingEmphasis"
            parts=[]
            for w in words:
                selected=(role=="number" and NUMBER.search(w)) or (role=="emphasis" and EMPHASIS.search(w))
                parts.append((r"{\1c&H0047E0FD&}"+safe_text(w)+r"{\1c&H00FFFFFF&}") if selected else safe_text(w))
            txt=wrap_tags(words,parts,width=24)
            animation=r"{\an2\pos(540,1535)\fad(80,100)}"
            if direction["profile"]=="dynamic_pop":
                animation=r"{\an2\pos(540,1535)\fscx92\fscy92\t(0,160,\fscx100\fscy100)\fad(45,75)}"
            if role in ("opening","chapter") and 5<=len(words)<=9 and len(" ".join(words[:3]))<=28:
                # Editorial typography: a short heading plus a smaller
                # continuation. Every word is present once, in original order.
                split=3
                lead=wrap_tags(words[:split],[safe_text(w) for w in words[:split]],width=24)
                support=wrap_tags(words[split:],[safe_text(w) for w in words[split:]],width=30)
                emit(cue["start"],cue["end"],sty,r"{\an2\pos(540,1370)\fad(80,100)}"+lead)
                emit(cue["start"],cue["end"],"SharingSupport",r"{\an2\pos(540,1535)\fad(80,100)}"+support)
            else:
                emit(cue["start"],cue["end"],sty,animation+txt)
        else:
            # Keep subtitle windows short (max ~2 rows), including imported
            # long cues. Use the same word intervals as affiliate timing.
            chunks=[]; start=0; chars=0
            for j,w in enumerate(words):
                if j>start and (chars+len(w)+1>48 or j-start>=8):
                    chunks.append((start,j)); start=j; chars=0
                chars+=len(w)+1
            chunks.append((start,len(words)))
            active_chunk=chunks[0]
            for a,b,i in word_intervals(cue):
                if i>=0:
                    active_chunk=next((row for row in chunks if row[0]<=i<row[1]),active_chunk)
                lo,hi=active_chunk
                segment=words[lo:hi]
                parts=[(r"{\1c&H0047E0FD&\bord5}"+safe_text(w)+r"{\1c&H00FFFFFF&\bord4}") if j+lo==i else safe_text(w) for j,w in enumerate(segment)]
                emit(a,b,"SharingNormal",r"{\an2\pos(540,1535)}"+wrap_tags(segment,parts,width=28))
    return header+"".join(rows)

def camera_filters(events):
    active=[e for e in events if e["zoom"]>0 and e["end"]-e["start"]>=.65]
    if not active: return []
    z=[];xs=[];ys=[]
    for e in active:
        a,b=e["start"],e["end"];d=b-a;condition=f"between(on/30,{a:.6f},{b:.6f})"
        phase=f"(on/30-{a:.6f})/{d:.6f}"
        if e.get("motion")=="punch":
            # An immediate framing cut, brief hold, then eased return.
            envelope=f"if(lt({phase},0.35),1,pow(cos(PI/2*({phase}-0.35)/0.65),2))"
        else:
            envelope=f"pow(sin(PI*{phase}),2)"
        z.append(f"if({condition},{e['zoom']:.5f}*{envelope},0)")
        xs.append(f"if({condition},{e['anchor_x']:.5f}-.5,0)")
        ys.append(f"if({condition},{e['anchor_y']:.5f}-.5,0)")
    zoom="1+"+"+".join(z)
    x="(iw-iw/zoom)*(.5+"+"+".join(xs)+")"
    y="(ih-ih/zoom)*(.5+"+"+".join(ys)+")"
    return ["scale=1440:2560:flags=bilinear",f"zoompan=z='{zoom}':x='{x}':y='{y}':d=1:s=1080x1920:fps=30"]

def video_filters(direction, settings):
    filters=camera_filters(direction.get("zoom_events",[]))
    grade=profile(settings)["grade"]
    b=max(-.025,min(.025,float(direction.get("grade_correction",{}).get("brightness",0.))))
    if grade=="natural":
        filters += [f"eq=contrast=1.025:saturation=1.025:brightness={b+.003:.5f}"]
    elif grade=="warm_cinematic":
        filters += [f"eq=contrast=1.045:saturation=1.04:brightness={b+.004:.5f}","colorbalance=rm=0.025:gm=0.006:bm=-0.018"]
    else:
        filters += [f"eq=contrast=1.065:saturation=1.12:brightness={b+.004:.5f}","colorbalance=rm=0.014:bm=-0.008"]
    for e in direction.get("transitions",[]):
        if e["kind"]=="warm_flash":
            a,b=e["time"],e["time"]+e["duration"]
            filters += [f"eq=brightness=0.075:contrast=1.015:enable='between(t,{a:.4f},{b:.4f})'",
                        f"colorbalance=rm=0.035:bm=-0.035:enable='between(t,{a:.4f},{b:.4f})'"]
        elif e["kind"]=="soft_motion_blur":
            a,b=e["time"],e["time"]+e["duration"]
            filters += [f"gblur=sigma=2.2:enable='between(t,{a:.4f},{b:.4f})'"]
    return filters+["ass=motion.ass"]

def render(prepared, out, direction, settings, total, music, progress, model_dir=None, cover_image=None):
    from .video import run_ffmpeg, encode_video
    from .smart_audio import filter_graph, state
    from .subtitles import write_json, srt_text
    if progress: progress(0.,"Smart Creator Director: analisis framing")
    direction=plan(prepared,direction,settings,model_dir)
    direction["smart_audio"]=state(settings,total,music is not None)
    out.mkdir(parents=True,exist_ok=True)
    write_json(out/"creative_direction.json",direction)
    from .video_cover import append_graph, output_captions
    (out/"reviewed.srt").write_text(srt_text(output_captions(direction["captions"],settings)),encoding="utf-8")
    (out/"motion.ass").write_text(build_ass(direction,settings),encoding="utf-8")
    args=["-i",str(prepared.resolve())]
    music_index=None
    if music and direction["smart_audio"]["music_active"]:
        args += ["-stream_loop","-1","-i",str(music.resolve())]; music_index=1
    graph,audio,_=filter_graph("[0:a:0]",music_index,settings,total)
    filters=video_filters(direction,settings)
    from .subtitle_studio import stage_font
    if stage_font(settings,out):filters[-1]+=":fontsdir=fonts"
    from .video_cover import config as cover_config
    cover=cover_config(settings)
    if cover.enabled and cover.type=="overlay":
        base_filters=filters[:-1] or ["null"]
        graph += ["[0:v:0]"+",".join(base_filters)+"[cover_base]"]
        video,audio,total=append_graph(args,graph,"[cover_base]",audio,settings,total,cover_image,1+(music_index is not None))
        graph += [video+filters[-1]+"[v]"]
        video="[v]"
    else:
        fade_source=None
        if cover.enabled and cover.transition=="fade":
            graph += ["[0:v:0]"+",".join(filters[:-1] or ["null"])+"[precover]","[precover]split=2[main_base][freeze_base]","[main_base]"+filters[-1]+"[v]"]
            fade_source="[freeze_base]"
        else:
            graph += ["[0:v:0]"+",".join(filters)+"[v]"]
        video,audio,total=append_graph(args,graph,"[v]",audio,settings,total,cover_image,1+(music_index is not None),fade_source=fade_source)
    run_ffmpeg(args+["-filter_complex",";".join(graph),"-map",video,"-map",audio,"-t",f"{total:.6f}",*encode_video(),"final.tmp.mp4"],
        out,total,progress,"Rendering Sharing")
    final=out/"final.mp4"
    (out/"final.tmp.mp4").replace(final)
    return final
