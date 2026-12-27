"""Read-only recovery projection, verified media checkpoints, and per-attempt profiling."""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
import json
import math
import re
import time
from threading import Event, Thread
from backend.daily_logging import LOG
from backend.storage import safe_path
from engine import resources
from engine.video import probe
from engine.subtitles import validate, write_json
from engine.speech_validation import ASR_VALIDATION_REVISION
from engine.transcription_intelligence import words_on_screen

PREP_KEYS=("unmirror","cut_mode","remove_silence","silence_db","silence_min","normalize_audio","warm_grade")
ASR_KEYS=("model","vocabulary","reference_script","sharing_title","product")
LEGACY_MEMORY=re.compile(r"^RAM tersedia \d+ MB; ([a-z0-9-]+) memerlukan ruang kerja awal sekitar \d+ MB\.")

def candidate(p):
    return p.get("status")=="error" and p.get("stage") in {"prepare","transcribe"} and not p.get("cues")

def memory_stage(p):
    if not candidate(p):return None
    stage=p.get("memory_stage")
    if stage in resources.MIN_AVAILABLE_MIB:return stage
    match=LEGACY_MEMORY.match(p.get("error") or "")
    return match.group(1) if match and match.group(1) in resources.MIN_AVAILABLE_MIB else None

def file_ok(path):
    try:return safe_path(path) and path.is_file() and path.stat().st_size>0
    except OSError:return False

def projection(p, root, available):
    """Never mutate the stored error from a GET; old releases can still read it."""
    stage=memory_stage(p)
    if not stage:return None
    # Even if preparation originally failed, the next attempt also needs the selected model.
    model=p["settings"].get("model","small-id")
    if stage=="prepare" and model in resources.MIN_AVAILABLE_MIB:stage=model
    required=resources.MIN_AVAILABLE_MIB[stage]
    original=root/p["original_file"]
    if not file_ok(original):
        return {"status":"error","message":"Video sumber tidak tersedia. Project tetap disimpan.","retry":False,
                "available_mb":None if available is None else available//resources.MIB,"required_mb":required}
    enough=available is not None and available>=required*resources.MIB
    status="ready_to_retry" if enough or available is None else "waiting_memory"
    if available is None:
        message="RAM tidak dapat dibaca. Klik Coba lagi untuk memeriksa ulang dan melanjutkan."
    elif enough:
        message=f"RAM tersedia {available//resources.MIB} MB; cukup untuk pemeriksaan awal ({required} MB). Klik Coba lagi untuk melanjutkan."
    else:
        message=resources.memory_message(stage,available)
    return {"status":status,"message":message,"retry":status=="ready_to_retry",
            "available_mb":None if available is None else available//resources.MIB,"required_mb":required}

def fingerprint(path):
    s=path.stat()
    return [s.st_size,s.st_mtime_ns]

def prep_identity(p,root):
    return {"source":fingerprint(root/p["original_file"]),
            "settings":{k:p["settings"].get(k) for k in PREP_KEYS}}

def record_prepared(p,root):
    path=root/"cut_map.json"
    data=json.loads(path.read_text(encoding="utf-8"))
    data["checkpoint"]={**prep_identity(p,root),"prepared":fingerprint(root/"prepared.mp4")}
    write_json(path,data)

def prepared_duration(p,root):
    """Accept committed v0.7.0 prepared media only with a consistent cut map and streams."""
    try:
        original=root/p["original_file"]; prepared=root/"prepared.mp4"; cut=root/"cut_map.json"
        if not all(file_ok(f) for f in (original,prepared,cut)):return None
        info=json.loads(cut.read_text(encoding="utf-8"))
        checkpoint=info.get("checkpoint")
        if checkpoint is not None and checkpoint!={**prep_identity(p,root),"prepared":fingerprint(prepared)}:return None
        meta=probe(prepared)
        total=float(meta["format"]["duration"])
        video=next(s for s in meta["streams"] if s["codec_type"]=="video")
        if not any(s["codec_type"]=="audio" for s in meta["streams"]):return None
        if (video["width"],video["height"])!=(1080,1920) or not math.isfinite(total) or total<=0:return None
        if abs(float(info["prepared_duration"])-total)>.2:return None
        # Reject invalid or truncated cut metadata. Legacy projects have no file fingerprint.
        source_duration=float(info["original_duration"]); intervals=info["kept_intervals"]
        if not math.isfinite(source_duration) or source_duration<=0 or not intervals:return None
        last=0.; kept=0.
        for a,b in intervals:
            if not (0<=last<=a<b<=source_duration+.1):return None
            kept+=b-a;last=b
        if abs(total-kept)>max(.25,.12*len(intervals)):return None
        if checkpoint is None:
            original_meta=probe(original)
            if abs(float(original_meta["format"]["duration"])-source_duration)>.2:return None
        return total
    except (OSError,ValueError,KeyError,TypeError,StopIteration,RuntimeError):return None

def transcript_identity(p,root,hotwords):
    return {"prepared":fingerprint(root/"prepared.mp4"),"settings":{k:p["settings"].get(k) for k in ASR_KEYS},"hotwords":hotwords,
            "validation_revision":ASR_VALIDATION_REVISION,"segmentation_revision":1,"words_on_screen":words_on_screen(p["settings"])}

def load_transcript(p,root,total,hotwords):
    path=root/"processing_checkpoint.json"
    try:
        if not file_ok(path):return None
        data=json.loads(path.read_text(encoding="utf-8"))
        if data["identity"]!=transcript_identity(p,root,hotwords):return None
        return validate(data["cues"],total,data["cues"])
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return None

def record_transcript(p,root,cues,hotwords):
    write_json(root/"processing_checkpoint.json",{"identity":transcript_identity(p,root,hotwords),"cues":cues})

class Profiler:
    """Monotonic wall clock; system available RAM sampled, not child RSS."""
    def __init__(self,pid):
        self.pid=pid;self.start=time.perf_counter();self.stages=[]
        self.minimum=None;self.stop=Event()
        self.sample()
        self.thread=Thread(target=self.monitor,daemon=True,name="processing-resource-sample")
        self.thread.start()
    def sample(self):
        try:_,available=resources.memory_bytes()
        except OSError:return
        if available is not None:
            mb=available//resources.MIB
            self.minimum=mb if self.minimum is None else min(self.minimum,mb)
    def monitor(self):
        while not self.stop.wait(1):self.sample()
    @contextmanager
    def stage(self,name):
        started=time.perf_counter();ok=False
        self.sample()
        try:
            yield
            ok=True
        finally:
            self.sample()
            seconds=round(time.perf_counter()-started,3)
            self.stages.append({"name":name,"seconds":seconds,"ok":ok})
            LOG.info("processing project=%s stage=%s seconds=%.3f ok=%s",self.pid,name,seconds,ok)
    def finish(self,ok):
        self.stop.set();self.thread.join(timeout=1);self.sample()
        report={"total_seconds":round(time.perf_counter()-self.start,3),"min_available_mb":self.minimum,
                "stages":self.stages,"ok":ok}
        LOG.info("processing_report project=%s %s",self.pid,json.dumps(report))
        return report
