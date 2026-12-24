"""Conservative transcript operations shared by ASR, review and benchmark."""
from __future__ import annotations

import math
import re
from bisect import bisect_left
from difflib import SequenceMatcher

def norm(text):
    return re.sub(r'[^\w]', '', str(text).casefold())

def normalize_word(word):
    # Spelling only; never formalize colloquial speech or replace product claims.
    spell = {"kramas": "keramas", "karna": "karena"}
    def sub(m):
        old=m.group()
        new=spell.get(old.casefold(),old)
        return new.upper() if old.isupper() else new.capitalize() if old[:1].isupper() else new
    return re.sub(r"\b\w+\b",sub,word)

def clean_words(words, total):
    """Return monotone, clipped actual boundaries; reject incomplete sequences."""
    out=[]
    for w in words:
        try:
            a,b=float(w["start"]),float(w["end"])
            t=str(w["text"]).strip()
            if not t or not all(map(math.isfinite,(a,b))) or b<=a: return []
            a=round(max(0,a,out[-1]["end"] if out else 0),3)
            b=round(min(total,b),3)
            if b<=a: return []
            row={"text":t,"start":a,"end":b}
            if w.get("probability") is not None:
                probability=float(w["probability"])
                if math.isfinite(probability):row["probability"]=round(max(0,min(1,probability)),4)
            out.append(row)
        except (KeyError,TypeError,ValueError):return []
    return out

def segment_words(words):
    """Keep utterances, punctuation and meaningful groups; prefer natural boundaries."""
    cues=[]; group=[]
    def flush():
        if not group:return
        cues.append({"start":group[0]["start"],"end":group[-1]["end"],
                     "text":" ".join(x["text"] for x in group),"words":list(group)})
        group.clear()
    for w in words:
        if group:
            gap=w["start"]-group[-1]["end"]
            count=len(group)
            length=w["end"]-group[0]["start"]
            sentence=group[-1]["text"].endswith((".","?","!","…"))
            clause=norm(w["text"]) in {"tapi","tetapi","karena","sedangkan","jadi","namun"}
            if gap>=.38 or sentence or (count>=3 and (clause or group[-1]["text"].endswith((",",":",";")))) or count>=8 or length>3.8 or len(" ".join(x["text"] for x in group))+len(w["text"])>54:
                flush()
        group.append(w)
    flush()
    return cues

def same_word(a,b):
    return norm(a)==norm(b) and bool(norm(a))

def likely_spelling(a,b):
    a,b=norm(a),norm(b)
    return bool(a and b and min(len(a),len(b))>=3 and SequenceMatcher(None,a,b,autojunk=False).ratio()>=.72)

def preserve_words(start,end,text,previous,starts=None):
    """Reuse timestamps only from server-owned cues, never client-supplied times.
    Reuse one-to-one spelling edits; keep split/merge when original word boundaries fit.
    """
    tokens=text.split()
    starts=starts if starts is not None else [float(c["start"]) for c in previous]
    pos=max(0,bisect_left(starts,start-.005)-1)
    relevant=[]
    for c in previous[pos:]:
        if float(c["start"])>=end+.005:break
        if float(c["end"])<=start-.005:continue
        relevant.append(c)
    for c in relevant:
        old=str(c["text"]).split(); words=c.get("words") or []
        if abs(float(c["start"])-start)>.002 or abs(float(c["end"])-end)>.002:continue
        if len(old)==len(tokens)==len(words) and all(same_word(w.get("text",""),t) for w,t in zip(words,old)):
            if all(same_word(a,b) or likely_spelling(a,b) for a,b in zip(old,tokens)):
                aligned=clean_words(words,end)
                if len(aligned)==len(tokens) and aligned[0]["start"]>=start-.002:
                    for w,t in zip(aligned,tokens):
                        if not same_word(w["text"],t):w.pop("probability",None)
                        w["text"]=t
                    return aligned
        if c["text"]==text:return []
    # Adjacent splits and merges: only exact word sequence inside new bounds.
    words=[w for c in relevant for w in c.get("words",[]) if float(w["start"])>=start-.002 and float(w["end"])<=end+.002]
    if len(words)==len(tokens) and all(same_word(w.get("text",""),t) for w,t in zip(words,tokens)):
        aligned=clean_words(words,end)
        if len(aligned)==len(tokens) and aligned and aligned[0]["start"]>=start-.002:
            for w,t in zip(aligned,tokens):w["text"]=t
            return aligned
    return []

def uncovered_speech(speech,cues,total,min_gap=.65):
    """Return bounded speech islands not covered by ASR, with no text invention."""
    covered=sorted((float(c["start"]),float(c["end"])) for c in cues)
    gaps=[]
    for a,b in speech:
        cursor=max(0,a); b=min(total,b)
        for x,y in covered:
            if y<=cursor:continue
            if x>=b:break
            if min(x,b)-cursor>=min_gap:gaps.append((cursor,min(x,b)))
            cursor=max(cursor,y)
            if cursor>=b:break
        if b-cursor>=min_gap:gaps.append((cursor,b))
    return gaps

def integrate_span(cues, replacement,start,end,total):
    """Keep untouched cues unchanged; accept only complete, non-overlapping replacement."""
    from .subtitles import validate
    if not replacement:raise ValueError("Tidak ada ucapan yang terdeteksi di bagian tersebut.")
    before=[c for c in cues if c["end"]<=start+.001]
    after=[c for c in cues if c["start"]>=end-.001]
    if any(c["start"]<start-.001 or c["end"]>end+.001 for c in cues if c not in before and c not in after):
        raise ValueError("Range harus mencakup cue utuh.")
    if any(c["start"]<start-.001 or c["end"]>end+.001 for c in replacement):
        raise ValueError("Timing hasil transkripsi ulang berada di luar range.")
    combined=before+replacement+after
    validate(combined,total,combined)
    return combined

def uncertain(cue):
    words=cue.get("words") or []
    return bool(words) and any(w.get("probability",1)<.55 for w in words)
