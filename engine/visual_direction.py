"""Contextual Zoom 2.0: sparse narrative emphasis with a conservative face-safe crop."""
from __future__ import annotations
import math
import re
from pathlib import Path

PROFILES = {
    "Minimalist": (.06,6.,.025),
    "Dynamic UGC": (.12,3.,.045),
    "Cinematic Editorial": (.09,5.,.035),
}
MAX_EVENTS=18

def narrative_candidates(direction: dict, total: float) -> list[dict]:
    from .creative import PATTERNS
    opening=direction.get("opening_hook",{})
    candidates=[]
    for i,c in enumerate(direction["captions"]):
        a,b=float(c["start"]),min(total,float(c["end"]))
        if not all(map(math.isfinite,(a,b))) or b-a<.65:
            continue
        text=c["text"]
        matches=[r for r in ("problem","benefit","after","solution","cta","before") if re.search(PATTERNS[r],text,re.I)]
        hook=i==0 and opening.get("action") in {"cold_copy","already_opening"}
        if not matches and not hook and "?" not in text:
            continue
        if len(text.split())<3 and not hook:
            continue
        role="hook" if hook or "?" in text else matches[0]
        rank={"hook":6,"problem":4,"benefit":5,"after":5,"solution":3,"cta":3,"before":3}[role]
        # Keep zoom within a real cue, with enough time for ease-in and ease-out.
        end=min(b,a+2.8)
        candidates.append({"start":a,"end":end,"role":role,"score":rank,"text":text})
    return candidates

def schedule(direction: dict,total: float) -> list[dict]:
    maximum,cooldown,fallback=PROFILES[direction["style"]]
    chosen=[]
    for event in sorted(narrative_candidates(direction,total),key=lambda e:(-e["score"],e["start"])):
        if len(chosen)>=MAX_EVENTS: break
        if any(event["start"]<e["end"]+cooldown and e["start"]<event["end"]+cooldown for e in chosen):
            continue
        chosen.append({**event,"zoom":maximum,"fallback_zoom":fallback})
    return sorted(chosen,key=lambda e:e["start"])

def safe_crop(boxes: list[tuple[float,float,float,float]], maximum: float, fallback: float) -> dict:
    """Crop bounds at peak zoom contain detected faces plus a small safety margin.
    Boxes are normalized x,y,w,h, sampled across the event. No live tracking."""
    center={"zoom":fallback,"anchor_x":.5,"anchor_y":.5,"framing":"conservative_center"}
    if not boxes: return center
    margin=.025
    x0=min(x for x,y,w,h in boxes)-margin; x1=max(x+w for x,y,w,h in boxes)+margin
    y0=min(y for x,y,w,h in boxes)-margin; y1=max(y+h for x,y,w,h in boxes)+margin
    # If subject already touches a frame edge, don't make it worse.
    if min(x0,y0)<0 or max(x1,y1)>1:
        return {**center,"zoom":0.,"framing":"face_near_edge"}
    for amount in (maximum,maximum*.65,fallback):
        crop=1/(1+amount); travel=1-crop
        if x1-x0>crop or y1-y0>crop: continue
        def anchor(lo,hi):
            left=max(0.,hi-crop)
            right=min(travel,lo)
            if left>right+1e-9: return None
            desired=((lo+hi)/2)-crop/2
            return max(left,min(right,desired))/travel
        ax,ay=anchor(x0,x1),anchor(y0,y1)
        if ax is not None and ay is not None:
            return {"zoom":amount,"anchor_x":ax,"anchor_y":ay,"framing":"face_aware"}
    return {**center,"zoom":0.,"framing":"face_crop_unsafe"}

def detect_box_samples(prepared: Path, times: list[float]) -> tuple[list[tuple[float,float,float,float]],str]:
    # Use the existing optional OpenCV Haar detector. No downloaded model.
    try:
        from .thumbnail import extract_frame,faces
        boxes=[]
        missed=0
        for t in times:
            image=extract_frame(prepared,t,270,480)
            rects,available=faces(image)
            if not available: return [],"unavailable"
            if len(rects)>1: return [],"multiple_faces"
            if not rects:
                missed+=1
                continue
            x,y,w,h=rects[0]
            boxes.append((x/270,y/480,w/270,h/480))
        if not boxes: return [],"uncertain"
        if missed: return [],"partial_face"
        # A large change of detector position is treated as unreliable motion.
        cx=[x+w/2 for x,y,w,h in boxes]; cy=[y+h/2 for x,y,w,h in boxes]
        if max(cx)-min(cx)>.18 or max(cy)-min(cy)>.18:
            return [],"unstable"
        return boxes,"detected"
    except Exception:
        return [],"unavailable"

def plan(prepared: Path,direction: dict,total: float,settings: dict) -> list[dict]:
    if not settings.get("motion") or not settings.get("auto_zoom"): return []
    events=schedule(direction,total)
    try:
        import cv2  # noqa: F401
        detector=True
    except Exception:
        detector=False
    hook=direction.get("opening_hook",{})
    prefix=hook.get("added_seconds",0.)
    def source_time(t):
        return hook["start"]+t if prefix and t<prefix else t-prefix
    from .framing import relative_boxes, limit_zoom
    planned=[]
    for e in events:
        a,b=e["start"],e["end"]
        times=[source_time(a+(b-a)*f) for f in (.12,.5,.88)]
        boxes,status=detect_box_samples(prepared,times) if detector else ([],"unavailable")
        boxes=relative_boxes(boxes,settings)
        crop=safe_crop(boxes,e["zoom"],e["fallback_zoom"])
        if status in {"multiple_faces","unstable","partial_face"}:
            crop.update(zoom=0.,framing=status)
        elif status!="detected":
            crop["framing"]=status+"_center"
        planned.append({**e,**crop})
    return limit_zoom(planned,settings)

def zoom_filter(events: list[dict]) -> list[str]:
    active=[e for e in events if e["zoom"]>0 and e["end"]-e["start"]>=.65]
    if not active: return []
    terms=[]; xs=[]; ys=[]
    for e in active:
        a,b=e["start"],e["end"]; cond=f"between(on/30,{a:.6f},{b:.6f})"
        # sin² has zero velocity at both ends, unlike the previous sinus envelope.
        terms.append(f"if({cond},{e['zoom']:.5f}*pow(sin(PI*(on/30-{a:.6f})/{b-a:.6f}),2),0)")
        xs.append(f"if({cond},{e['anchor_x']:.5f}-.5,0)")
        ys.append(f"if({cond},{e['anchor_y']:.5f}-.5,0)")
    z="1+"+"+".join(terms)
    x="(iw-iw/zoom)*(.5+"+"+".join(xs)+")"
    y="(ih-ih/zoom)*(.5+"+"+".join(ys)+")"
    # Supersample crop coordinates to reduce quantized pan jitter.
    return ["scale=2160:3840:flags=bilinear",f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s=1080x1920:fps=30"]
