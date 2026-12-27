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
    """Only server-owned word times are anchors; changed words get local estimates."""
    from .word_timing import repair_words
    starts=starts if starts is not None else [float(c["start"]) for c in previous]
    pos=max(0,bisect_left(starts,start-.005)-1)
    relevant=[]
    for c in previous[pos:]:
        if float(c["start"])>=end+.005:break
        if float(c["end"])<=start-.005:continue
        for w in (c.get("words") or []):
            try:
                if float(w["end"])>=start-.002 and float(w["start"])<=end+.002:relevant.append(w)
            except (KeyError,TypeError,ValueError):continue
    return repair_words(start,end,text,relevant)


def words_on_screen(settings):
    value=(settings.get("subtitle_studio") or {}).get("chunk")
    return value if type(value) is int and 0<=value<=5 else (5 if settings.get("content_mode")=="sharing" else 3)


def segment_transcript(cues,total,chunk):
    """Group ASR text using the saved visual chunk. Never compress media time.

    Positive-duration cues and <=500 chars are required; a pathological long
    token is divided without dropping any non-whitespace characters.
    """
    from .word_timing import repair_words,estimate,ms
    words=[];previous_end=0.
    for c in cues:
        text=" ".join(str(c.get("text") or "").split())
        if not text:continue
        start,end=round(float(c["start"]),3),round(min(total,float(c["end"])),3)
        if not all(map(math.isfinite,(start,end))) or start<0 or end<=start or start<previous_end-.001:
            raise ValueError("Timestamp transkripsi tidak valid.")
        start=max(start,previous_end)
        if end<=start:raise ValueError("Durasi transkripsi tidak valid.")
        previous_end=end
        aligned=repair_words(start,end,text,c.get("words") or [],estimate_all=True)
        for w in aligned:
            if len(w["text"])>500:
                fragments=[w["text"][i:i+500] for i in range(0,len(w["text"]),500)]
                words.extend(estimate(fragments,w["start"],w["end"]))
            else:words.append(w)
    if not words:return []
    groups=[]; group=[]
    maxwords=chunk or 18
    def flush():
        if group:groups.append(list(group));group.clear()
    for w in words:
        if group:
            text=" ".join(x["text"] for x in group)
            gap=w["start"]-group[-1]["end"]
            sentence=group[-1]["text"].endswith((".","?","!","…"))
            clause=chunk==0 and (len(group)>=10 or group[-1]['end']-group[0]['start']>=4.2) and (group[-1]["text"].endswith((",",";",":")) or norm(w["text"]) in {"tapi","tetapi","karena","sedangkan","jadi","namun"})
            if gap>=.38 or sentence or clause or len(group)>=maxwords or w["end"]-group[0]["start"]>(6.0 if not chunk else 3.8) or len(text)+1+len(w["text"])>min(500,140 if not chunk else 500):
                flush()
        group.append(w)
    flush()
    # A zero-duration estimate between touching measured anchors cannot be a
    # valid standalone cue. Attach it to the adjacent positive group.
    result=[];pending=[]
    for group in groups:
        group=pending+group;pending=[]
        start,end=group[0]["start"],group[-1]["end"]
        if ms(end)<=ms(start):
            if result and len(result[-1]["text"])+1+len(" ".join(w["text"] for w in group))<=500:
                result[-1]["words"].extend(group)
                result[-1]["text"]=" ".join(w["text"] for w in result[-1]["words"])
                result[-1]["end"]=max(result[-1]["end"],end)
            else:pending=group
            continue
        text=" ".join(w["text"] for w in group)
        if len(text)>500:
            raise ValueError("Teks transkripsi terlalu rapat untuk dibagi pada timestamp valid.")
        result.append(dict(start=start,end=end,text=text,words=group))
    if pending:raise ValueError("Tidak cukup durasi untuk membagi subtitle.")
    return result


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
