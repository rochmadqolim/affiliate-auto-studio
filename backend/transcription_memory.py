"""Local, bounded learning from approved subtitles; no model weight training."""
from __future__ import annotations
import json
from difflib import SequenceMatcher
from engine.transcription_intelligence import norm, likely_spelling

MAX_ENTRIES=750
MAX_PROJECTS=8

def init(con):
    con.execute("CREATE TABLE IF NOT EXISTS asr_preferences (key TEXT PRIMARY KEY,value TEXT NOT NULL)")
    con.execute("""CREATE TABLE IF NOT EXISTS asr_memory (
        source TEXT NOT NULL,target TEXT NOT NULL,projects TEXT NOT NULL,ignored INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(source,target))""")

def enabled(con):
    init(con)
    row=con.execute("SELECT value FROM asr_preferences WHERE key='learn'").fetchone()
    return not row or row[0]=='1'

def set_enabled(con,value):
    init(con)
    con.execute("INSERT INTO asr_preferences VALUES('learn',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",('1' if value else '0',))

def preferred(con):
    init(con)
    row=con.execute("SELECT value FROM asr_preferences WHERE key='model'").fetchone()
    return row[0] if row else None

def candidates(original,reviewed):
    """Only near-spelling, same-time, bounded replacements. Deletion, insertion,
    timing changes and arbitrary paraphrase do not become global rules."""
    old={(round(c["start"],3),round(c["end"],3)):c["text"] for c in original}
    pairs=set()
    for c in reviewed:
        text=old.get((round(c["start"],3),round(c["end"],3)))
        if not text:continue
        a=text.split(); b=c["text"].split()
        ops=SequenceMatcher(None,[norm(x) for x in a],[norm(x) for x in b],autojunk=False).get_opcodes()
        changes=[op for op in ops if op[0]!="equal"]
        if len(changes)==1:
            tag,i,j,k,l=changes[0]
            if tag=="replace" and 1<=j-i<=3 and 1<=l-k<=3:
                x=" ".join(norm(w) for w in a[i:j]);y=" ".join(b[k:l]).strip(".,!?;:\"'()")
                if likely_spelling(x,y) and 3<=len(x)<=48 and 3<=len(y)<=48 and norm(y):pairs.add((x,y))
        # Learn explicit acronym/brand spelling, not sentence-initial capitalization.
        if not changes and len(a)==len(b):
            for i,(x,y) in enumerate(zip(a,b)):
                x=x.strip(".,!?;:");y=y.strip(".,!?;:")
                if i>0 and x!=y and len(y)>=3 and (y.isupper() or y[:1].isupper()) and norm(x)==norm(y):
                    pairs.add((x.casefold(),y))
    return pairs

def learn(con,pid,original,reviewed):
    if not enabled(con):return
    accepted=candidates(original,reviewed)
    # If a user changes their mind on re-approval, remove this project's prior vote.
    normalized={(a,norm(b)) for a,b in accepted}
    for a,b,raw in con.execute("SELECT source,target,projects FROM asr_memory WHERE ignored=0").fetchall():
        if (a,norm(b)) in normalized:continue
        projects=json.loads(raw)
        if pid in projects:
            projects.remove(pid)
            if projects:con.execute("UPDATE asr_memory SET projects=? WHERE source=? AND target=?",(json.dumps(projects),a,b))
            else:con.execute("DELETE FROM asr_memory WHERE source=? AND target=?",(a,b))
    for a,b in sorted(accepted):
        # Case-insensitive target identity while preserving the user's spelling.
        entries=con.execute("SELECT target,projects,ignored FROM asr_memory WHERE source=?",(a,)).fetchall()
        row=next((r for r in entries if norm(r[0])==norm(b)),None)
        if row:
            b,raw,ignored=row
            if ignored:continue
            projects=json.loads(raw)
            if pid not in projects and len(projects)<MAX_PROJECTS:
                projects.append(pid)
                con.execute("UPDATE asr_memory SET projects=? WHERE source=? AND target=?",(json.dumps(projects),a,b))
        elif con.execute("SELECT COUNT(*) FROM asr_memory").fetchone()[0]<MAX_ENTRIES:
            con.execute("INSERT INTO asr_memory(source,target,projects) VALUES(?,?,?)",(a,b,json.dumps([pid])))

def state(con):
    init(con)
    rows=[]
    for a,b,p,ignored in con.execute("SELECT source,target,projects,ignored FROM asr_memory ORDER BY source,target"):
        if not ignored:rows.append({"source":a,"target":b,"projects":len(json.loads(p))})
    counts={}
    for r in rows:
        if r["source"]!="@manual":counts[r["source"]]=counts.get(r["source"],0)+1
    for r in rows:r["active"]=r["source"]=="@manual" or (r["projects"]>=2 and counts.get(r["source"])==1)
    return {"enabled":enabled(con),"entries":rows}

def add_term(con,term):
    init(con)
    term=" ".join(term.split())
    if not 2<=len(term)<=48 or not norm(term):raise ValueError("Kosakata harus 2–48 karakter.")
    match=next((r[0] for r in con.execute("SELECT target FROM asr_memory WHERE source='@manual'") if norm(r[0])==norm(term)),None)
    if match:con.execute("UPDATE asr_memory SET ignored=0 WHERE source='@manual' AND target=?",(match,))
    elif con.execute("SELECT COUNT(*) FROM asr_memory").fetchone()[0]>=MAX_ENTRIES:raise ValueError("Learning memory penuh.")
    else:con.execute("INSERT INTO asr_memory(source,target,projects) VALUES('@manual',?,'[]')",(term,))

def dismiss(con,a,b):
    init(con)
    # Tombstone prevents silent relearning after user removes a candidate.
    con.execute("UPDATE asr_memory SET ignored=1,projects='[]' WHERE source=? AND target=?",(a,b))

def terms(con,context):
    s=state(con)
    if not s["enabled"]:return []
    # A learned target is a decoding hint only, never a global substitution.
    words=set(norm(x) for x in context.split() if norm(x))
    active=[r for r in s["entries"] if r["active"]]
    active.sort(key=lambda r:(norm(r["target"]) in words or r["source"] in words,r["source"]=="@manual",r["projects"],r["target"]),reverse=True)
    return [r["target"] for r in active[:16]]
