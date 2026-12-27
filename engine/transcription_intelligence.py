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


def _subtitle_groups(words,chunk):
    """Normal visual grouping; None relaxes everything except the text limit."""
    groups=[];group=[];chars=0
    for w in words:
        if group:
            gap=w["start"]-group[-1]["end"]
            sentence=group[-1]["text"].endswith((".","?","!","…"))
            clause=chunk==0 and (len(group)>=10 or group[-1]['end']-group[0]['start']>=4.2) and (group[-1]["text"].endswith((",",";",":")) or norm(w["text"]) in {"tapi","tetapi","karena","sedangkan","jadi","namun"})
            soft=chunk is not None and (gap>=.38 or sentence or clause or len(group)>=(chunk or 18) or w["end"]-group[0]["start"]>(6.0 if not chunk else 3.8))
            limit=140 if chunk==0 else 500
            if soft or chars+1+len(w["text"])>limit:
                groups.append(group);group=[];chars=0
        chars+=len(w["text"])+bool(group)
        group.append(w)
    if group:groups.append(group)
    return groups


def _attach_zero_groups(groups):
    """Zero-length words may share an adjacent cue, never form a zero-length cue."""
    from .word_timing import ms
    result=[];pending=[]
    for group in groups:
        if pending and group[0]["start"]-pending[-1]["end"]>=.38:return None
        group=pending+group;pending=[]
        start,end=group[0]["start"],group[-1]["end"]
        text=" ".join(w["text"] for w in group)
        if len(text)>500:return None
        if ms(end)<=ms(start):
            if result and start-result[-1]["end"]<.38 and len(result[-1]["text"])+1+len(text)<=500:
                result[-1]["words"].extend(group)
                result[-1]["text"]+=" "+text
                result[-1]["end"]=max(result[-1]["end"],end)
            else:pending=group
            continue
        result.append(dict(start=start,end=end,text=text,words=group))
    if pending or len(result)>10000:return None
    return result


def _allocate_subtitle_groups(groups,start,end):
    """Last-resort local timing, with a minimum of one millisecond per cue.

    Relax visual grouping before altering measured timing. Keep intact positive
    anchors by index; any word whose old bounds cannot fit is estimated only
    between the surviving anchors. Never label a moved boundary as observed.
    """
    from .word_timing import estimate,ms,weight
    lo,hi=ms(start),ms(end)
    n=len(groups)
    if not n:return []
    if n>10000 or hi-lo<n:return None
    base=min(34,(hi-lo)//n)
    remaining=hi-lo-base*n
    weights=[sum(weight(w["text"]) for w in group) for group in groups]
    total=sum(weights);used=0;cursor=lo;result=[]
    for i,(group,wgt) in enumerate(zip(groups,weights),1):
        used+=wgt
        stop=lo+base*i+remaining*used//total
        a,b=cursor/1000,stop/1000
        text=" ".join(w["text"] for w in group)
        aligned=[];pos=0;last=a
        for j,w in enumerate(group):
            if a<=w["start"]<w["end"]<=b:
                aligned.extend(estimate([x["text"] for x in group[pos:j]],last,w["start"]))
                aligned.append(dict(w));last=w["end"];pos=j+1
        aligned.extend(estimate([x["text"] for x in group[pos:]],last,b))
        result.append(dict(start=a,end=b,text=text,words=aligned))
        cursor=stop
    return result


def segment_transcript(cues,total,chunk,*,bounds=None):
    """Preserve ASR text and observed times; relax word count only if necessary.

    Recover zero-duration/overfull groups inside their source cue first. Only
    if that cue has insufficient milliseconds use a wider permitted interval.
    Media duration and strict manual/import validation are unchanged.
    """
    from .word_timing import repair_words,estimate
    import logging
    log=logging.getLogger("aas.transcription")
    low,high=bounds if bounds is not None else (0.,total)
    low,high=round(max(0.,low),3),round(min(total,high),3)
    words=[];blocks=[];previous_end=low
    for c in cues:
        text=" ".join(str(c.get("text") or "").split())
        if not text:continue
        raw_start,raw_end=float(c["start"]),float(c["end"])
        if not all(map(math.isfinite,(raw_start,raw_end))) or raw_end<raw_start or raw_start<0:
            raise ValueError("Timestamp transkripsi tidak valid.")
        start=min(high,max(low,previous_end,round(raw_start,3)))
        end=max(start,min(high,round(raw_end,3)))
        previous_end=end
        aligned=repair_words(start,end,text,c.get("words") or [],estimate_all=True) if end>start else estimate(text.split(),start,end)
        block=[]
        for w in aligned:
            if len(w["text"])>500:
                fragments=[w["text"][i:i+500] for i in range(0,len(w["text"]),500)]
                block.extend(estimate(fragments,w["start"],w["end"]))
            else:block.append(w)
        blocks.append((start,end,block));words.extend(block)
    if not words:return []
    normal=_attach_zero_groups(_subtitle_groups(words,chunk))
    if normal is not None:return normal
    result=[];fallback_count=0
    for start,end,block in blocks:
        local=_attach_zero_groups(_subtitle_groups(block,chunk))
        if local is None:
            fallback_count+=1
            hard=_subtitle_groups(block,None)
            local=_attach_zero_groups(hard)
            if local is None:local=_allocate_subtitle_groups(hard,start,end)
        if local is None:break
        result.extend(local)
    else:
        if len(result)<=10000:
            log.warning("Subtitle segmentation recovered using %s local fallback block(s)",fallback_count)
            return result
    # A source cue may be shorter than even the minimum legal partition.
    # Widen only when necessary, never outside a partial-retry range.
    hard=_subtitle_groups(words,None)
    result=_allocate_subtitle_groups(hard,blocks[0][0],blocks[-1][1])
    if result is None:result=_allocate_subtitle_groups(hard,low,high)
    if result is None:
        raise ValueError("Teks transkripsi tidak muat dalam durasi subtitle yang valid (maksimal 500 karakter per cue).")
    log.warning("Subtitle segmentation recovered using wider bounded timing estimates")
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
