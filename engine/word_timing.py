"""Canonical word alignment. Observed anchors are never replaced by uniform timing.

Estimated slots are explicitly marked; an inserted word between touching
anchors may have zero unclaimed duration. It then stays visible without an
active highlight rather than stealing another word's measured interval.
"""
from __future__ import annotations
import math
import re


def key(text):
    raw=str(text).lower()
    return re.sub(r"[^\w]","",raw) or raw


def ms(value):
    return math.floor(value*1000+.5)


def weight(token):
    return 2+min(16,len(re.sub(r"[^\w]","",str(token).lower())))


def _pairs(a,b):
    # A bounded LCS with deterministic tie-breaking, mirrored by the editor.
    if a==b:return list(zip(range(len(a)),range(len(b))))
    if len(a)*len(b)>262144:
        result=[]; j=0
        positions={}
        for k,v in enumerate(b):positions.setdefault(v,[]).append(k)
        from bisect import bisect_left
        for i,v in enumerate(a):
            slots=positions.get(v,[])
            at=bisect_left(slots,j)
            if at<len(slots):
                j=slots[at];result.append((i,j));j+=1
        return result
    rows=[[0]*(len(b)+1) for _ in range(len(a)+1)]
    for i in range(len(a)-1,-1,-1):
        for j in range(len(b)-1,-1,-1):
            rows[i][j]=1+rows[i+1][j+1] if a[i]==b[j] else max(rows[i+1][j],rows[i][j+1])
    result=[];i=j=0
    while i<len(a) and j<len(b):
        if a[i]==b[j]:result.append((i,j));i+=1;j+=1
        elif rows[i+1][j]>=rows[i][j+1]:i+=1
        else:j+=1
    return result


def _similar(a,b):
    if a==b:return True
    if min(len(a),len(b))<3 or max(len(a),len(b))>128:return False
    return 2*len(_pairs(a,b))/(len(a)+len(b))>=.72


def estimate(tokens,a,b,speech=None):
    """Weighted unobserved timing, using existing acoustic bounds if available."""
    if not tokens:return []
    lo,hi=ms(a),ms(max(a,b))
    if speech:
        spans=[(max(lo,ms(x)),min(hi,ms(y))) for x,y in speech if y>a and x<b]
        spans=[(x,y) for x,y in spans if y>x]
        if spans:
            # Do not advance a highlight into a leading/trailing detected pause.
            lo,hi=spans[0][0],spans[-1][1]
    weights=[weight(t) for t in tokens];total=sum(weights)
    out=[]; used=0; cursor=lo
    for token,w in zip(tokens,weights):
        used+=w
        end=lo+math.floor((hi-lo)*used/total+.5)
        out.append(dict(text=token,start=cursor/1000,end=end/1000,estimated=True))
        cursor=end
    return out


def anchors_in(words,start,end):
    """Keep usable individual anchors, rejecting invalid ones in isolation."""
    lo,hi=ms(start),ms(end); cursor=lo;out=[]
    for w in words:
        try:
            a,b=float(w["start"]),float(w["end"]);tokens=str(w["text"]).split()
            if not tokens or not math.isfinite(a) or not math.isfinite(b):continue
            is_est=w.get("estimated") is True
            if b<a or (b==a and not is_est):continue
            a=max(cursor,lo,ms(a));b=min(hi,ms(b))
            if b<a or (b==a and not is_est):continue
            if a>hi:continue
            if len(tokens)>1:
                out.extend(estimate(tokens,a/1000,b/1000))
            else:
                row=dict(text=tokens[0],start=a/1000,end=b/1000)
                if is_est:row["estimated"]=True
                elif w.get("probability") is not None:
                    try:prob=float(w["probability"])
                    except (TypeError,ValueError,OverflowError):prob=float("nan")
                    if math.isfinite(prob):row["probability"]=round(max(0,min(1,prob)),4)
                out.append(row)
            cursor=b
        except (KeyError,TypeError,ValueError,OverflowError):continue
    return out


def repair_words(start,end,text,words,*,estimate_all=False,speech=None):
    """Align words by their text, then fill only the missing slots."""
    tokens=text.split()
    if not tokens or not (math.isfinite(start) and math.isfinite(end) and end>start):return []
    old=anchors_in(words,start,end)
    if not old:return estimate(tokens,start,end,speech) if estimate_all else []
    a=[key(w["text"]) for w in old];b=[key(t) for t in tokens]
    exact=_pairs(a,b)
    matches=[]; prev_i=prev_j=-1
    for i,j in exact+[(len(a),len(b))]:
        # Conservative spelling substitution in one-to-one unmatched runs.
        if i-prev_i==j-prev_j:
            matches.extend((x,y) for x,y in zip(range(prev_i+1,i),range(prev_j+1,j)) if _similar(a[x],b[y]))
        if i<len(a):matches.append((i,j))
        prev_i,prev_j=i,j
    if not matches:return estimate(tokens,start,end,speech) if estimate_all else []
    result=[];cursor=start;index=0
    for i,j in matches:
        row={**old[i],"text":tokens[j]}
        if a[i]!=b[j]:row.pop("probability",None)
        result.extend(estimate(tokens[index:j],cursor,row["start"],speech))
        result.append(row);cursor=row["end"];index=j+1
    result.extend(estimate(tokens[index:],cursor,end,speech))
    return result


def cue_words(cue):
    """All consumers use the same persisted anchors and weighted fallback."""
    return repair_words(float(cue["start"]),float(cue["end"]),cue["text"],cue.get("words") or [],estimate_all=True)


def intervals(cue):
    start,end=float(cue["start"]),float(cue["end"])
    if end<=start:return []
    result=[];cursor=start
    for i,w in enumerate(cue_words(cue)):
        a=max(cursor,start,min(end,w["start"]));b=max(a,min(end,w["end"]))
        if a>cursor:result.append((cursor,a,-1))
        if b>a:result.append((a,b,i))
        cursor=b
    if cursor<end and cue["text"].split():result.append((cursor,end,-1))
    return result
