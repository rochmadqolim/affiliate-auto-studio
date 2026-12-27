"""Revision-bound, extractive Cold Copy planning. Never modifies the review timeline."""
from __future__ import annotations
import copy
import math
import re

FPS = 30
MIN_SECONDS = .55
MAX_SECONDS = 12.
AT_OPENING = .75

# Keep a whole reviewed cue, not an extracted keyword or a guessed sentence.
_HOOK = re.compile(r"\b(ternyata|kok|kenapa|pernah|bayangin|bayangkan|tau nggak|tahu nggak|nggak nyangka|gak nyangka|jangan|rahasia|buktinya|hasilnya|awalnya|akhirnya)\b", re.I)
_VALUE = re.compile(r"\b(tahan lama|lebih awet|hemat|praktis|tanpa ribet|lebih nyaman|susah|ribet|masalah|cepat hilang|bikin|solusi|manfaat)\b", re.I)
_CTA = re.compile(r"\b(klik|checkout|keranjang|link|beli sekarang|pesan sekarang)\b", re.I)
_DEPENDENT = re.compile(r"^(?:dan|atau|karena|tapi|tetapi|terus|lalu|jadi|sehingga|yang|itu|ini|dengan)\b", re.I)

def cue_segment(cue: dict, total: float) -> tuple[int,int] | None:
    """Return frame-aligned source bounds, nearest frame (<= 1/60 s error)."""
    try:
        a,b = float(cue["start"]),float(cue["end"])
        if not all(map(math.isfinite,(a,b,total))) or a<0 or b>total+.001 or not MIN_SECONDS<=b-a<=MAX_SECONDS or not cue["text"].strip():
            return None
        start=max(0,round(a*FPS))
        end=min(math.floor(total*FPS+1e-6),round(b*FPS))
        return (start,end) if end>start else None
    except (KeyError,TypeError,ValueError,OverflowError):
        return None

def describe(cues: list[dict], index: int, total: float) -> dict | None:
    if not 0<=index<len(cues):
        return None
    bounds=cue_segment(cues[index],total)
    if bounds is None:
        return None
    start,end=bounds
    already_opening=index==0 and start/FPS<=AT_OPENING
    return {"cue_index":index,"start":start/FPS,"end":end/FPS,
            "start_frame":start,"end_frame":end,
            "text":cues[index]["text"],"added_seconds":0. if already_opening else (end-start)/FPS,
            "action":"already_opening" if already_opening else "cold_copy"}

def recommend(cues: list[dict], total: float) -> dict | None:
    candidates=[]
    for i,c in enumerate(cues):
        d=describe(cues,i,total)
        if not d: continue
        text=c["text"].strip()
        words=re.findall(r"\w+",text)
        length=d["end"]-d["start"]
        # Weak or dependent fragments are poor standalone recommendations.
        if len(words)<4 or not .8<=length<=7 or _DEPENDENT.search(text) or _CTA.search(text):
            continue
        signal=4*bool(_HOOK.search(text))+3*bool(_VALUE.search(text))+3*("?" in text)
        if not signal: continue
        score=signal+int(text.endswith((".", "?", "!")))+int(4<=len(words)<=14)
        # Favor fairly early statements as a tie-break, but don't fabricate a hook.
        candidates.append((score,-i,d))
    return max(candidates,key=lambda item:item[:2])[2] if candidates else None

def selected(project: dict) -> dict | None:
    choice=project.get("opening_hook_choice")
    if not isinstance(choice,dict) or choice.get("revision")!=project.get("revision"):
        return None
    index=choice.get("cue_index")
    if type(index) is not int or not project.get("duration"):
        return None
    return describe(project["cues"],index,float(project["duration"]))

def state(project: dict) -> dict:
    total=float(project.get("duration") or 0)
    cues=project.get("cues",[])
    return {"selected":selected(project),"recommended":recommend(cues,total),
            "eligible_indices":[i for i,c in enumerate(cues) if cue_segment(c,total) is not None]}

def shift_item(item: dict, offset: float, *, low: float=0., high: float=math.inf) -> dict:
    result=copy.deepcopy(item)
    result["start"]=max(low,float(item["start"])+offset)
    result["end"]=min(high,float(item["end"])+offset)
    if "words" in item:
        words=[]
        for w in item.get("words") or []:
            word=shift_item(w,offset,low=result["start"],high=result["end"])
            if word["end"]>word["start"] or (word.get("estimated") and word["end"]==word["start"]): words.append(word)
        # Retain actual alignment only if every original word survives.
        result["words"]=words if len(words)==len(item.get("words") or []) else []
    return result

def compose_direction(direction: dict, hook: dict | None, total: float) -> tuple[dict,float]:
    """Copy just the chosen cue and shift complete original caption/event timeline."""
    result=copy.deepcopy(direction)
    if not hook:
        result["opening_hook"]={"action":"none","added_seconds":0.}
        return result,total
    result["opening_hook"]=copy.deepcopy(hook)
    if hook["action"]!="cold_copy":
        return result,total
    a=hook["start"]; offset=hook["added_seconds"]
    copied=shift_item(result["captions"][hook["cue_index"]],-a,high=offset)
    result["captions"]=[copied]+[shift_item(c,offset) for c in result["captions"]]
    # Preserve original framework events and graphic timing; no invented hook text.
    result["events"]=[shift_item(e,offset) for e in result["events"]]
    return result,total+offset
