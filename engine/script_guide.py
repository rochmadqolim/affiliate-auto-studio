"""Conservative reference correction; never insert or delete spoken tokens."""
from difflib import SequenceMatcher
import re

def norm(s):
    return re.sub(r'[^\w]', '', s.casefold())

def guide(cues, script):
    from copy import deepcopy
    cues=deepcopy(cues)
    ref=re.findall(r'\S+',script)
    tokens=[]
    for c in cues:
        for i,t in enumerate(c['text'].split()): tokens.append((c,i,t))
    a=[norm(t) for _,_,t in tokens]; b=[norm(t) for t in ref]
    matcher=SequenceMatcher(None,a,b,autojunk=False)
    changes={}
    ops=matcher.get_opcodes()
    for k,(tag,i,j,x,y) in enumerate(ops):
        if tag!='replace' or j-i!=1 or y-x!=1 or k==0 or k==len(ops)-1: continue
        if ops[k-1][0]!='equal' or ops[k+1][0]!='equal': continue
        if min(len(a[i]),len(b[x]))<4 or SequenceMatcher(None,a[i],b[x]).ratio()<.8: continue
        c,n,old=tokens[i]; new=re.sub(r'^\W+|\W+$','',ref[x]); new=new.capitalize() if old[:1].isupper() else new
        new=re.sub(r'\w+',lambda _:new,old,count=1)
        changes.setdefault(id(c),[]).append((n,new))
    for c in cues:
        parts=c['text'].split(); words=c.get('words',[])
        for n,new in changes.get(id(c),[]):
            if len(words)==len(parts) and all(norm(w['text'])==norm(t) for w,t in zip(words,parts)):
                words[n]['text']=new
            else: c['words']=[]; words=[]
            parts[n]=new
        c['text']=' '.join(parts)
    return cues
