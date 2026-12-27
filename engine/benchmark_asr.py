"""Offline ASR benchmark. No models are downloaded and no live projects changed.
Run: python -m engine.benchmark_asr dataset.json --models small-id medium large-v3-turbo
Reference list: [{"video":"clip.mp4","text":"teks sesuai ucapan","words":[{"text":"...","start":0.2,"end":0.6}]}]
Words are optional; use human-labelled timestamps to evaluate timing.
"""
from __future__ import annotations
import argparse,json,os,sqlite3,time,statistics
from pathlib import Path
from difflib import SequenceMatcher
from .model_catalog import MODELS_CATALOG, model_ready, model_path
from .subtitles import transcribe
from .transcription_intelligence import norm
from .resources import guard,MIN_AVAILABLE_MIB

def tokens(text):return [norm(t) for t in text.split() if norm(t)]

def error_count(a,b):
    row=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        new=[i]
        for j,y in enumerate(b,1):
            new.append(min(new[-1]+1,row[j]+1,row[j-1]+(x!=y)))
        row=new
    return row[-1]

def metrics(ref,cues):
    a=tokens(ref["text"]); b=tokens(" ".join(c["text"] for c in cues))
    timings=[]
    ref_words=ref.get("words") or []
    hyp_words=[w for c in cues for w in c.get("words",[])]
    for block in SequenceMatcher(None,[norm(w["text"]) for w in ref_words],
                                 [norm(w["text"]) for w in hyp_words],autojunk=False).get_matching_blocks():
        for i in range(block.size):
            x,y=ref_words[block.a+i],hyp_words[block.b+i]
            if not y.get("estimated"):
                timings.extend([abs(float(x["start"])-y["start"]),abs(float(x["end"])-y["end"])])
    return {"edits":error_count(a,b),"reference_words":len(a),
            "timing_errors":timings,"reference_timing_count":2*len(ref_words)}

def choose(results):
    baseline=next((r for r in results if r["model"]=="small-id" and r.get("complete")),None)
    if not baseline:return None
    # Conservative measured criterion; do not upgrade for negligible benefit or
    # worse labelled timing, and avoid more than 3x processing time.
    candidates=[r for r in results if r.get("complete") and r["model"]!="small-id"
        and r["wer"]<=baseline["wer"]-.02 and r["seconds"]<=max(1,baseline["seconds"])*3
        and ((baseline["timing_mae"] is None) or
             (r["timing_mae"] is not None and r["timing_mae"]<=baseline["timing_mae"]+.04
              and r["timing_coverage"]>=baseline["timing_coverage"]-.05))]
    return min(candidates,key=lambda r:(r["wer"],r["seconds"]))["model"] if candidates else "small-id"

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset",type=Path);parser.add_argument("--models",nargs="+",choices=list(MODELS_CATALOG),default=["small-id","medium","large-v3-turbo","large-v3"])
    parser.add_argument("--output",type=Path,default=Path("asr-benchmark.json"));parser.add_argument("--apply",action="store_true")
    args=parser.parse_args()
    dataset=json.loads(args.dataset.read_text(encoding="utf-8-sig"))
    if not isinstance(dataset,list) or not dataset or any(not tokens(x["text"]) for x in dataset):raise SystemExit("Dataset harus berisi video dan transkripsi referensi yang tidak kosong.")
    data=Path(os.getenv("AAS_DATA_DIR",str(Path(__file__).resolve().parents[1]))).resolve()
    models=Path(os.getenv("AAS_MODELS_DIR",str(data/"models"))).resolve()
    results=[]
    for name in dict.fromkeys(args.models):
        r={"model":name,"resource_floor_mib":MIN_AVAILABLE_MIB.get(name),"complete":False}
        try:
            if not model_ready(models,name):raise RuntimeError("Model belum diunduh.")
            guard(name)
            stats=[];elapsed=0
            for entry in dataset:
                path=(args.dataset.parent/entry["video"]).resolve()
                if not path.is_file():raise FileNotFoundError(path)
                t=time.monotonic()
                print(f"{name}: {path.name}",flush=True)
                cues=transcribe(path,model_path(models,name),lambda p,m:None)
                elapsed+=time.monotonic()-t
                stats.append(metrics(entry,cues))
            timings=[v for m in stats for v in m["timing_errors"]]
            expected=sum(m["reference_timing_count"] for m in stats)
            r.update(complete=True,wer=sum(m["edits"] for m in stats)/sum(m["reference_words"] for m in stats),
                     seconds=round(elapsed,2),timing_mae=statistics.mean(timings) if timings else None,
                     timing_coverage=len(timings)/expected if expected else None)
        except Exception as exc:r["error"]=str(exc)
        results.append(r)
    best=choose(results)
    report={"clips":len(dataset),"results":results,"recommended_model":best,
            "note":"WER uses human reference; timing measured only for supplied matching labelled words with observed (not estimated) boundaries. Resource floor is not measured peak RAM."}
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if args.apply:
        if len(dataset)<5 or not best:raise SystemExit("Apply membutuhkan minimal 5 video dan benchmark Small-ID lengkap.")
        baseline=next(r for r in results if r["model"]=="small-id" and r.get("complete"))
        if sum(bool(e.get("words")) for e in dataset)<2 or (baseline.get("timing_coverage") or 0)<.6:
            raise SystemExit("Apply membutuhkan timestamp referensi manual pada minimal 2 video dan coverage alignment Small-ID minimal 60%. Report tetap tersimpan.")
        from backend import transcription_memory as memory
        with sqlite3.connect(data/"studio.sqlite3",timeout=20) as con:
            memory.init(con)
            con.execute("INSERT INTO asr_preferences VALUES('model',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(best,))
        print("Default model tersimpan:",best)
if __name__=="__main__":main()
