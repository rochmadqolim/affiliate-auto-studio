from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, date
from pathlib import Path
from threading import RLock, Event, Thread
from typing import Literal
import sys
from starlette.concurrency import run_in_threadpool
from backend.storage import Storage, Policy, MiB, safe_path, safe_tree, size as storage_size
import logging, copy, json, os, re, shutil, sqlite3, subprocess, uuid, time, tempfile
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from engine.video import binary, duration, prepare, WRITE_BUDGET, make_preview, get_preview, preview_path
from engine import resources, framing
from engine.upload_validation import validate_source, InvalidSource
from backend.media_stream import stream_video, media_version
from engine.transcription_intelligence import integrate_span, segment_transcript, words_on_screen
from backend import transcription_memory as memory, release_history, processing_recovery as recovery, production
from tools import backup_management
from engine.subtitles import transcribe, validate, write_json, parse_srt, srt_text
from engine.creative import analyze, render, build_ass, video_filters
from engine.opening_hook import state as hook_state, selected as selected_hook, describe as describe_hook, compose_direction
from engine.smart_color import ColorTreatment, state as color_state
from engine import sharing, subtitle_studio as studio
from engine.smart_audio import state as audio_state
from engine.output_naming import output_stem
from engine.smart_caption import ensure as ensure_caption
from engine.visual_templates import TemplateStore, CoverStyle, SubtitleStyle
from engine.thumbnail import hook_for, extract_hook, generate, rank_frames, compose
from PIL import Image
from starlette.background import BackgroundTask
from engine.model_catalog import ModelName, MODELS_CATALOG, DEFAULT_MODEL, model_path, model_ready

from backend.daily_logging import LOG, configure, measured
from backend.secure_auth import SecureAccess, SessionError, COOKIE, store as auth_store

ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.getenv("AAS_DATA_DIR",str(ROOT))).resolve()
PROJECTS=DATA/"projects"
OUTPUT=DATA/"output"
MUSIC=DATA/"music"
MODELS=Path(os.getenv("AAS_MODELS_DIR",str(DATA/"models"))).resolve()
DIST=ROOT/"frontend"/"dist"
DB=DATA/"studio.sqlite3"
TEMPLATES=TemplateStore(DATA/"visual_templates.json")

VISUAL_LOCK=RLock()
LOG_HANDLER=configure(DATA/"logs", retention_days=None)
for p in (PROJECTS,OUTPUT,MUSIC,MODELS):
    p.mkdir(parents=True,exist_ok=True)
LOCK=RLock()
EXEC=ThreadPoolExecutor(max_workers=1,thread_name_prefix="editing")
BUSY={"queued","processing","rendering"}
VIDEO_EXT={".mp4",".mov",".m4v",".mkv",".webm",".avi"}
AUDIO_EXT={".mp3",".wav",".m4a",".aac",".ogg",".flac"}
Framework=Literal["AIDA","PAS","BAB"]
Style=Literal["Cinematic Editorial","Dynamic UGC","Minimalist"]
EditingProfile=Literal["clean","dynamic","cinematic"]
EDITING_PROFILES={
    "clean":{"style":"Minimalist","motion":False,"auto_zoom":False,"color_treatment":"natural"},
    "dynamic":{"style":"Dynamic UGC","motion":True,"auto_zoom":True,"color_treatment":"vibrant"},
    "cinematic":{"style":"Cinematic Editorial","motion":True,"auto_zoom":True,"color_treatment":"natural"},
}


class RenderConfig(BaseModel):
    style: Style="Cinematic Editorial"
    caption_mode: Literal["word","phrase"]="word"
    motion: bool=True
    auto_zoom: bool=True
    music: str|None=None
    music_volume: int=Field(default=10,ge=0,le=30)
    noise_reduction: bool=False

class Settings(RenderConfig):
    product: str=Field(min_length=1,max_length=100)
    problem: str=Field(min_length=1,max_length=500)
    framework: Framework="AIDA"
    unmirror: bool=True
    cut_mode: Literal["off","natural","dynamic"]|None=None
    remove_silence: bool=True
    silence_db: int=Field(default=-35,ge=-65,le=-15)
    silence_min: float=Field(default=.55,ge=.2,le=3)
    normalize_audio: bool=True
    warm_grade: bool=False  # explicit True remains supported for legacy clients
    color_treatment: ColorTreatment="natural"
    model: ModelName=DEFAULT_MODEL
    vocabulary: str=Field(default="",max_length=300)
    reference_script: str=Field(default="",max_length=12000)
    hook_text: str=Field(default="",max_length=400)

class SharingSettings(Settings):
    # Sharing is explicitly a separate content contract. The internal product
    # field carries the project display name for legacy history compatibility,
    # not an affiliate brief; framework sentinel prevents legacy sales render.
    content_mode: Literal["sharing"]="sharing"
    sharing_title: str=Field(default="",max_length=100)
    sharing_profile: sharing.SharingProfile="cinematic_editorial"
    product: str=Field(default="",max_length=100)
    problem: str=Field(default="",max_length=500)
    framework: Literal["Sharing"]="Sharing"
    cut_mode: Literal["off","natural","dynamic"]="natural"

class SharingRenderProfile(BaseModel):
    revision: int=Field(ge=0)
    profile: sharing.SharingProfile

class Cue(BaseModel):
    start: float
    end: float
    text: str=Field(min_length=1,max_length=500)

class Review(BaseModel):
    revision: int=Field(ge=0)
    cues: list[Cue]=Field(max_length=10000)

class OpeningHook(BaseModel):
    revision: int=Field(ge=0)
    cue_index: int|None=Field(ge=0,strict=True)

class RenderColor(BaseModel):
    revision: int=Field(ge=0)
    color_treatment: ColorTreatment

class RenderProfile(BaseModel):
    revision: int=Field(ge=0)
    profile: EditingProfile

class FramingRequest(BaseModel):
    revision: int=Field(ge=0)
    framing_revision: int=Field(ge=0)
    framing: framing.Framing

class Approval(BaseModel):
    revision: int=Field(ge=0)
    visual_revision: int|None=None
    framing_revision: int|None=None

class Retranscribe(BaseModel):
    revision: int=Field(ge=0)
    model: ModelName
    vocabulary: str=Field(default="",max_length=300)
    reference_script: str=Field(default="",max_length=12000)

class SegmentRetranscribe(BaseModel):
    revision: int=Field(ge=0)
    cue_index: int=Field(ge=0)
    model: ModelName|None=None

class LearningPreference(BaseModel):
    enabled: bool

class ManualVocabulary(BaseModel):
    term: str=Field(min_length=2,max_length=48)

class MemoryEntry(BaseModel):
    source: str=Field(min_length=1,max_length=48)
    target: str=Field(min_length=1,max_length=48)

class ImportSRT(BaseModel):
    revision: int=Field(ge=0)
    text: str=Field(min_length=1,max_length=2000000)

def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")

class ClosingConnection(sqlite3.Connection):
    """Transaction context closes the handle explicitly (Windows-safe)."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()

def connect():
    # Preserve the existing raw connection API used by project deletion.
    con=sqlite3.connect(DB,timeout=20,factory=ClosingConnection)
    try:
        con.execute("PRAGMA journal_mode=WAL")
        return con
    except BaseException:
        con.close()
        raise

def init():
    with LOCK,connect() as con:
        memory.init(con)
        production.init(con)
        con.execute("CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, updated TEXT NOT NULL, body TEXT NOT NULL)")
        for pid,raw in con.execute("SELECT id,body FROM projects").fetchall():
            data=json.loads(raw)
            production.record_project(con,data)
            if data["status"] in BUSY:
                data.update(status="error",message="Proses terhenti saat server ditutup. Coba ulangi.",
                            error="Interrupted",updated_at=now())
                con.execute("UPDATE projects SET updated=?,body=? WHERE id=?",(data["updated_at"],json.dumps(data),pid))
init()
STORAGE=Storage(sys.modules[__name__])

def get(pid:str) -> dict:
    with LOCK,connect() as con:
        row=con.execute("SELECT body FROM projects WHERE id=?",(pid,)).fetchone()
    if not row:
        raise HTTPException(404,"Project tidak ditemukan.")
    return json.loads(row[0])

def put(p:dict, *, record_production=False) -> dict:
    p["updated_at"]=now()
    with LOCK,connect() as con:
        con.execute("INSERT INTO projects(id,updated,body) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET updated=excluded.updated,body=excluded.body",
                    (p["id"],p["updated_at"],json.dumps(p,ensure_ascii=False)))
        if record_production:
            production.init(con)
            production.record_project(con,p)
    return p

def update(pid:str,**kwargs):
    with LOCK:
        p=get(pid); p.update(kwargs); return put(p)

def folder(pid:str)->Path:
    return PROJECTS/pid

def public(p:dict, available_ram=None, preview_width=None, publication_states=None)->dict:
    # A prepared file is usable even when transcription fails.
    d=copy.deepcopy(p)
    d.pop("learning_baseline",None)
    d.pop("publishing",None)  # dedicated API; avoid polling caption drafts
    if d.get("outputs"):
        if publication_states is None:
            with LOCK,connect() as con:
                publication_states=production.publication_states(con,p["id"]).get(p["id"],{})
        for output in d["outputs"]:
            output.update(publication_states.get(output["id"],production.publication_state()))
    prepared=folder(p["id"])/"prepared.mp4"
    d["has_preview"]=recovery.file_ok(prepared)
    if d["has_preview"]:
        try:
            # The frontend pins this representation for its current playback session.
            width=resources.profile().preview_width if preview_width is None else preview_width
            chosen=get_preview(prepared,width or 540)
            d["preview_variant"]=chosen.name
            d["preview_version"]=media_version(chosen)
            d["preview_master_version"]=media_version(prepared)
        except OSError:
            d["preview_variant"]="prepared.mp4"
    if recovery.memory_stage(p):
        available=resources.memory_bytes()[1] if available_ram is None else available_ram
        state=recovery.projection(p,folder(p["id"]),available)
        d.update(status=state["status"],message=state["message"],error=state["message"],recovery=state)

    # Read the stored preprocessing summary only; do not modify existing projects.
    try:
        cut=json.loads((folder(p["id"])/"cut_map.json").read_text(encoding="utf-8"))
        if cut.get("mode") in {"off","natural","dynamic"} and d["has_preview"]:
            d["cut_summary"]={k:cut[k] for k in ("mode","outcome","original_duration","prepared_duration","removed_seconds","cut_count")}
    except (OSError,ValueError,KeyError,TypeError):
        pass
    d["has_original_srt"]=(folder(p["id"])/"original.srt").is_file()
    d["cover_hook"]=hook_for(p)
    if d["has_preview"]:
        d["smart_color"]=color_state(p["settings"])
    if d["has_preview"] and p.get("duration") and not sharing.is_sharing(p["settings"]):
        d["opening_hook"]=hook_state(p)
    d["has_reviewed_srt"]=(folder(p["id"])/"reviewed.srt").is_file()
    return d

def ensure_idle(p):
    if p["status"] in BUSY:
        raise HTTPException(409,"Project sedang diproses.")

def ensure_revision(p,revision):
    if p["revision"]!=revision:
        raise HTTPException(409,"Versi subtitle berubah. Muat ulang project.")

def resolve_music(name):
    if not name:
        return None
    candidate=MUSIC/name
    if Path(name).name!=name or candidate.suffix.lower() not in AUDIO_EXT or not candidate.is_file() or candidate.resolve().parent!=MUSIC.resolve():
        raise HTTPException(400,"File musik tidak tersedia dalam folder music.")
    return candidate

def reserve_output(p):
    stem=output_stem(p["settings"])
    for offset in range(10000):
        name=stem if not offset else f"{stem}_{offset+1:02d}"
        target=OUTPUT/name
        try:
            target.mkdir()
            return target
        except FileExistsError:
            pass
    raise RuntimeError("Tidak dapat membuat folder output unik.")

def progress(pid,base,span):
    last=[0.,-1]
    message_state=[None,time.monotonic()]
    def cb(fraction,message):
        value=max(last[1],round(base+span*max(0,min(1,fraction))))
        t=time.monotonic()
        if message!=message_state[0]:
            if message_state[0] is not None:
                LOG.info("processing_detail project=%s step=%s seconds=%.3f",pid,message_state[0],t-message_state[1])
            message_state[:]=[message,t]
        if t-last[0]>.75 or value>=base+span:
            STORAGE.check(pid=pid,force=False)
            update(pid,progress=value,message=message)
            last[:]=[t,value]
    return cb

def atomic_text(path,text):
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(text,encoding="utf-8")
    tmp.replace(path)

def save_review_files(p, original=False):
    f=folder(p["id"])
    if original and not (f/"original.srt").exists():
        write_json(f/"original_words.json",p["cues"])
        atomic_text(f/"original.srt",srt_text(p["cues"]))
    elif original and p["revision"]==1 and not (f/"original_words.json").exists():
        write_json(f/"original_words.json",p["cues"])
    write_json(f/"reviewed.json",p["cues"])
    atomic_text(f/"reviewed.srt",srt_text(p["cues"]))

def recommended_model():
    with LOCK,connect() as con:
        preferred=memory.preferred(con)
    # Keep Small-ID until the user's measured benchmark selects a different model.
    for name in dict.fromkeys([preferred,DEFAULT_MODEL,"base","small","medium","large-v3-turbo","large-v3","tiny"]):
        if name not in MODELS_CATALOG or not model_ready(MODELS,name):continue
        return name
    return DEFAULT_MODEL

def hotwords_for(settings):
    context=", ".join(x.strip() for x in
                     (settings.get("sharing_title","") if sharing.is_sharing(settings) else settings.get("product",""),
                      settings.get("vocabulary",""))
                     if x and x.strip())
    with LOCK,connect() as con:
        learned=memory.terms(con,context)
    # User context always takes precedence, bounded to avoid prompt overflow.
    return ", ".join([context,*learned]).strip(", ")[:420]

def transcribe_prepared(pid,prepared,total,settings,base,span,start=None,end=None,hotwords=None):
    if not model_ready(MODELS,settings["model"]):raise RuntimeError(f"Model {settings['model']} belum tersedia. Jalankan download-model.bat {settings['model']} atau pilih model tersedia.")
    with measured("transcription",pid):
        raw=transcribe(prepared,model_path(MODELS,settings["model"]),progress(pid,base,span),
                       hotwords=hotwords_for(settings) if hotwords is None else hotwords,start=start,end=end)
    LOG.info("transcription project=%s model=%s cues=%s",pid,settings["model"],len(raw))
    clipped=[]
    for c in raw:
        if not str(c.get("text") or "").strip():continue
        if c["start"]>total or (start is not None and c["start"]<start-.001) or (end is not None and c["start"]>end):continue
        c={**c,"end":min(total,c["end"],end if end is not None else total)}
        if c["end"]>=c["start"]:
            clipped.append(c)
    from engine.script_guide import guide
    script=settings.get("reference_script","")
    if script.strip():
        if start is None:write_json(folder(pid)/"raw_whisper.json",clipped)
        clipped=guide(clipped,script)
    try:
        grouped=segment_transcript(clipped,total,words_on_screen(settings),
                                   bounds=(start if start is not None else 0.,end if end is not None else total))
        return validate(grouped,total,grouped)
    except ValueError:
        # Keep the recognized text locally in the rare genuinely impossible
        # case; never replace an existing reviewed transcript with invalid cues.
        try:write_json(folder(pid)/"segmentation_recovery.json",{"start":start,"end":end,"cues":clipped})
        except OSError:LOG.warning("Unable to save segmentation recovery project=%s",pid,exc_info=True)
        raise

def deferred_preview(pid):
    """Optional proxy runs serially after Review is committed; never changes project status."""
    reservation="proxy-"+pid
    held=False
    token=None
    try:
        with LOCK:
            p=get(pid); prepared=folder(pid)/"prepared.mp4"
            if p["status"] in BUSY or not prepared.is_file():return
            width=resources.profile().preview_width
            if not width or get_preview(prepared,width)!=prepared:return
            STORAGE.begin(pid);held=True
            STORAGE.admit(reservation,max(32*MiB,int(p["duration"]*MiB)))
        token=WRITE_BUDGET.set(lambda:STORAGE.available(reservation))
        if not VISUAL_LOCK.acquire(blocking=False):return
        try:
            with measured("deferred_preview",pid):
                make_preview(prepared,p["duration"],width)
        finally:VISUAL_LOCK.release()
    except Exception:
        LOG.info("Optional preview unavailable project=%s",pid,exc_info=True)
    finally:
        if token is not None:WRITE_BUDGET.reset(token)
        if held:
            STORAGE.release(reservation);STORAGE.end(pid)

def process_job(pid):
    p=get(pid); f=folder(pid); phase="prepare"; ok=False
    profiler=recovery.Profiler(pid)
    def cleanup():
        for path in (f/"work",f/"prepared.tmp.mp4"):
            if not STORAGE.protected_path(path) and safe_tree(path):
                try:
                    if path.is_dir():shutil.rmtree(path)
                    else:path.unlink()
                except OSError:LOG.exception("temporary cleanup failed")
    budget_token=WRITE_BUDGET.set(lambda:STORAGE.available(pid))
    try:
        update(pid,status="processing",progress=0,message="Memeriksa checkpoint dan RAM",error=None,memory_stage=None,stage=phase)
        prepared=f/"prepared.mp4"
        with profiler.stage("preflight"):
            if not recovery.file_ok(f/p["original_file"]):raise RuntimeError("Video sumber tidak tersedia. Project tetap disimpan.")
            total=recovery.prepared_duration(p,f)
            hotwords=hotwords_for(p["settings"])
            cues=recovery.load_transcript(p,f,total,hotwords) if total is not None else None
            if cues is None:
                # If a model is missing, still prepare media so manual SRT import
                # remains available as in earlier releases. Never silently change models.
                if model_ready(MODELS,p["settings"]["model"]):
                    resources.guard(p["settings"]["model"])
                if total is None:resources.guard("prepare")
        if total is None:
            with LOCK:
                need=max(32*MiB,(f/p["original_file"]).stat().st_size*3)
                if STORAGE.reservations.get(pid,0)<need:STORAGE.admit(pid,need)
            if STORAGE.read()["policy"]["limit_bytes"]:STORAGE.check(int(duration(f/p["original_file"])*8*MiB),pid)
            with profiler.stage("preprocess"),measured("preprocess",pid):
                prepared=prepare(f/p["original_file"],f,p["settings"],progress(pid,0,55))
                total=float(json.loads((f/"cut_map.json").read_text(encoding="utf-8"))["prepared_duration"])
                recovery.record_prepared(p,f)
        else:
            LOG.info("checkpoint reused project=%s stage=prepare",pid)
        LOG.info("prepared project=%s duration_s=%.3f bytes=%s",pid,total,prepared.stat().st_size)
        update(pid,duration=total,progress=55,stage="transcribe",message="Memulai transkripsi")
        phase="transcribe"
        if cues is None:
            with profiler.stage("transcription"):
                cues=transcribe_prepared(pid,prepared,total,p["settings"],55,40,None,None,hotwords)
                # Persist completed ASR before saving review; avoid rerunning it after interruption.
                STORAGE.check(pid=pid)
                recovery.record_transcript(p,f,cues,hotwords)
        else:
            LOG.info("checkpoint reused project=%s stage=transcribe",pid)
        update(pid,progress=96,message="Menyimpan subtitle")
        with LOCK:
            with profiler.stage("review_save"):
                p=get(pid)
                p.update(cues=cues,learning_baseline=copy.deepcopy(cues),revision=p["revision"]+1,approved_revision=None,opening_hook_choice=None,subtitle_source="whisper",
                         status="needs_review",stage="review",progress=100,message="Review subtitle sebelum render",error=None,memory_stage=None)
                save_review_files(p,original=True)
                STORAGE.check(pid=pid)
            cleanup()
            p["processing_report"]=profiler.finish(True)
            put(p);ok=True
            try:(f/"processing_checkpoint.json").unlink(missing_ok=True)
            except OSError:LOG.warning("Unable to remove completed checkpoint project=%s",pid)
            # End this job's reservation before exposing Review to another request.
            STORAGE.release(pid)
    except Exception as exc:
        LOG.exception("process failed project=%s stage=%s",pid,phase)
        cleanup()
        with LOCK:
            STORAGE.release(pid)
            update(pid,status="error",stage=phase,message=str(exc)[:2000],error=str(exc)[:4000],
                   memory_stage=exc.stage if isinstance(exc,resources.InsufficientMemory) else None,
                   processing_report=profiler.finish(False))
    finally:
        WRITE_BUDGET.reset(budget_token)

    # Queue behind any already-admitted jobs. Review is available immediately
    # and user actions remain independent of this best-effort cache.
    if ok:
        try:EXEC.submit(deferred_preview,pid)
        except RuntimeError:LOG.info("Preview skipped during shutdown project=%s",pid)

def backup_transcript(p):
    if not p["cues"]:
        return
    bid=uuid.uuid4().hex
    history=folder(p["id"])/"subtitle_history"/bid
    history.mkdir(parents=True,exist_ok=False)
    record={"id":bid,"created_at":now(),"revision":p["revision"],"model":p["settings"].get("model","base"),
            "subtitle_source":p.get("subtitle_source"),"vocabulary":p["settings"].get("vocabulary","")}
    write_json(history/"reviewed.json",{"metadata":record,"cues":p["cues"],"approved_revision":p["approved_revision"]})
    (history/"reviewed.srt").write_text(srt_text(p["cues"]),encoding="utf-8")
    p.setdefault("transcript_backups",[]).append(record)

def retranscribe_job(pid,settings,previous_status,previous_stage):
    try:
        p=get(pid)
        prepared=folder(pid)/"prepared.mp4"
        total=duration(prepared)
        update(pid,status="processing",stage="transcribe",progress=0,error=None,
               message="Transkripsi ulang dengan "+settings["model"])
        cues=transcribe_prepared(pid,prepared,total,settings,0,100)
        # A blank result must not replace a reviewed transcript.
        if not cues:
            raise RuntimeError("Model tidak mendeteksi ucapan. Subtitle sebelumnya tetap disimpan.")
        with LOCK:
            p=get(pid)
            STORAGE.check(2*MiB,pid)
            backup_transcript(p)
            p["settings"].update(model=settings["model"],vocabulary=settings.get("vocabulary",""),reference_script=settings.get("reference_script",""))
            p.update(cues=cues,learning_baseline=copy.deepcopy(cues),duration=total,revision=p["revision"]+1,approved_revision=None,opening_hook_choice=None,
                     subtitle_source="whisper",status="needs_review",stage="review",progress=100,
                     message="Transkripsi ulang selesai. Review dan approve versi baru.",error=None)
            save_review_files(p,original=True)
            put(p)
    except Exception as exc:
        LOG.exception("retranscription failed project=%s",pid)
        # Inference errors do not change the existing reviewed captions/approval.
        update(pid,status=previous_status,stage=previous_stage,progress=100,
               message="Transkripsi ulang gagal: "+str(exc)[:1900],error=str(exc)[:4000])
    finally:
        STORAGE.release(pid)

def render_job(pid):
    out=None;committed=False
    budget_token=WRITE_BUDGET.set(lambda:STORAGE.available(pid))
    try:
        p=get(pid)
        resources.guard("render")
        music=resolve_music(p["settings"]["music"])
        update(pid,status="rendering",stage="render",progress=0,message="Menganalisis narasi",error=None)
        out=reserve_output(p)
        cues=copy.deepcopy(p["cues"])
        s=p["settings"]
        if sharing.is_sharing(s):
            total=p["duration"]
            direction=sharing.analyze(cues,s,total)
        else:
            direction=analyze(cues,s["product"],s["problem"],s["framework"],s["style"],p["duration"])
            hook=selected_hook(p)
            direction,total=compose_direction(direction,hook,p["duration"])
        write_json(out/"render_settings.json",{"settings":s,"revision":p["revision"],"approved_revision":p["approved_revision"],
                   "opening_hook":direction["opening_hook"],"prepared_duration":p["duration"],"timeline_duration":total,
                   "smart_color":color_state(s) if not sharing.is_sharing(s) else {"profile":s["sharing_profile"],"grade":sharing.profile(s)["grade"]},
                   "smart_audio":audio_state(s,total,music is not None)})
        cover_error=None
        cover_name=out.name+"_thumbnail.jpg"
        video_name=out.name+".mp4"
        try:
            if not s.get("thumbnail_studio") and not s.get("smart_thumbnail") and not hook_for(p): raise ValueError("Hook tidak tersedia. Isi Hook pada Cover Studio.")
            with measured("cover_render",pid):
                if s.get("thumbnail_studio"):
                    from engine.thumbnail_studio import StudioDesign,render as render_cover
                    from engine.smart_thumbnail import jpeg
                    design=StudioDesign.model_validate(s["thumbnail_studio"])
                    image=render_cover(folder(pid)/"smart_thumbnail",folder(pid)/"prepared.mp4",design,MODELS/"smart-thumbnail"/"u2net.onnx")
                    (out/cover_name).write_bytes(jpeg(image))
                    cover_meta={"thumbnail_studio":design.model_dump()}
                elif s.get("smart_thumbnail"):
                    from engine.smart_thumbnail import Design,render_project,jpeg
                    design=Design.model_validate(s["smart_thumbnail"])
                    image=render_project(folder(pid)/"smart_thumbnail",folder(pid)/"prepared.mp4",design,MODELS/"smart-thumbnail"/"u2net.onnx")
                    (out/cover_name).write_bytes(jpeg(image))
                    cover_meta={"smart_thumbnail":design.model_dump()}
                else:
                    cover_meta=generate(folder(pid)/"prepared.mp4",p["cues"],hook_for(p),
                    s.get("cover_visual") or TEMPLATES.default("cover") or CoverStyle().model_dump(),
                    out/cover_name,s.get("cover_index",0),s.get("cover_keywords",""),ranked_for(p,hook_for(p)))
            write_json(out/"cover_metadata.json",cover_meta)
        except Exception as exc:
            LOG.exception("cover render failed project=%s",pid)
            cover_error=str(exc)
            (out/"cover-error.txt").write_text(cover_error,encoding="utf-8")
        from engine.video_cover import config as video_cover_config, added_seconds, render_layer
        cover_config=video_cover_config(s)
        cover_image=None
        if cover_config.enabled:
            if cover_error: raise ValueError("Video Cover gagal: "+cover_error)
            cover_image=out/cover_name
            if cover_config.type=="overlay":
                cover_image=out/"video_cover_overlay.png"
                render_layer(folder(pid)/"smart_thumbnail",folder(pid)/"prepared.mp4",s,MODELS/"smart-thumbnail"/"u2net.onnx",cover_image)
        with measured("final_render",pid):
            if sharing.is_sharing(s):
                final=sharing.render(folder(pid)/"prepared.mp4",out,direction,s,total,music,progress(pid,5,95),MODELS,cover_image)
            else:
                final=render(folder(pid)/"prepared.mp4",out,direction,s,total,music,progress(pid,5,95),cover_image)
        if cover_config.enabled and cover_config.type=="overlay":cover_image.unlink(missing_ok=True)
        total+=added_seconds(s)
        meta=json.loads((out/"render_settings.json").read_text(encoding="utf-8"))
        meta.update(timeline_duration=total,video_cover=cover_config.model_dump(),cover_added_seconds=added_seconds(s))
        write_json(out/"render_settings.json",meta)
        LOG.info("render output project=%s bytes=%s duration_s=%.3f",pid,final.stat().st_size,total)
        if not final.exists() or final.stat().st_size==0:
            raise RuntimeError("Hasil render tidak ditemukan.")
        STORAGE.check(pid=pid)
        final=final.rename(out/video_name)
        with LOCK:
            p=get(pid)
            p["outputs"].append({"id":uuid.uuid4().hex,"folder":out.name,"video_filename":video_name,"cover_filename":cover_name,"created_at":now(),"revision":p["revision"],"has_cover":(out/cover_name).is_file(),"cover_error":cover_error,"duration":total,"video_cover":cover_config.model_dump(),"opening_hook":direction["opening_hook"],"smart_color":color_state(s) if not sharing.is_sharing(s) else None,
                                 **({"sharing_profile":s["sharing_profile"]} if sharing.is_sharing(s) else {})})
            p.update(status="rendered",stage="done",progress=100,message="Video final selesai"+("; cover gagal: "+cover_error if cover_error else ""),error=None)
            # Publishing is optional; failure cannot invalidate a successful render.
            try:
                if not sharing.is_sharing(s): ensure_caption(p)
            except Exception:
                LOG.exception("smart caption initialization failed project=%s",pid)
            put(p,record_production=True);committed=True
    except Exception as exc:
        LOG.exception("render failed project=%s",pid)
        if out and not committed and safe_tree(out):
            try:shutil.rmtree(out)
            except OSError:LOG.exception("failed render temporary output cleanup failed")
        update(pid,status="error",stage="render",message=str(exc)[:2000],error=str(exc)[:4000])
    finally:
        WRITE_BUDGET.reset(budget_token)
        STORAGE.release(pid)

@asynccontextmanager
async def lifespan(app):
    stop=Event()
    def daily_tick():
        while not stop.wait(20):
            try: LOG_HANDLER.rotate()
            except OSError: LOG.exception("log rotation failed")
    thread=Thread(target=daily_tick,daemon=True,name="log-retention")
    thread.start()
    def storage_tick():
        STORAGE.tick()
        while not stop.wait(3600):STORAGE.tick()
    storage_thread=Thread(target=storage_tick,daemon=True,name="storage-retention")
    storage_thread.start()
    LOG.info("system event=start version=0.10.4 logical_cpus=%s",os.cpu_count())
    try: yield
    finally:
        stop.set();thread.join(timeout=1);storage_thread.join(timeout=1)
        LOG.info("system event=shutdown")
app=FastAPI(title="Affiliate Auto Studio",version="0.10.4",lifespan=lifespan)
class StorageGuard:
    """Bound the multipart stream before Starlette spools it, and hold
    request protection until the response (including FileResponse) completes."""
    def __init__(self, app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        path=scope["path"];method=scope["method"]
        match=re.match(r"^/api/projects/([a-f0-9]{32})(?:/|$)",path)
        pid=match.group(1) if match else None
        headers=dict(scope.get("headers",[]))
        multipart=method=="POST" and b"multipart/form-data" in headers.get(b"content-type",b"").lower()
        upload=path=="/api/projects" and method=="POST"
        job=method=="POST" and path.endswith(("/render","/retry","/retranscribe","/retranscribe-segment")) and pid
        # Bound all media writes (including optional font installs and regenerable
        # visual assets) without interfering with quota settings or cleanup.
        auxiliary=method in {"POST","PUT"} and (path in {"/api/fonts","/api/thumbnail-studio/fonts","/api/smart/templates"} or bool(pid and ("/smart/" in path or path.endswith(("/cover-preview","/subtitle-preview","/smart"))))) or (method=="GET" and path.endswith(("/smart/frames","/smart/studio/video-layer")) and pid)
        rid="request-"+uuid.uuid4().hex;reserved=False;begun=False;started=False
        received=0;length=0;last_check=0
        async def capped_receive():
            nonlocal received,last_check
            msg=await receive()
            if multipart and msg["type"]=="http.request":
                received+=len(msg.get("body",b""))
                if received>length:raise HTTPException(413,"Ukuran upload melebihi batas.")
                if received-last_check>=8*MiB:
                    last_check=received
                    if min(shutil.disk_usage(x).free for x in {DATA,Path(tempfile.gettempdir())})<128*MiB:
                        raise HTTPException(507,"Ruang disk tidak cukup.")
            return msg
        async def track_send(msg):
            nonlocal started
            if msg["type"]=="http.response.start":started=True
            await send(msg)
        try:
            if pid:
                await run_in_threadpool(STORAGE.begin,pid);begun=True
                if method not in {"GET","HEAD","OPTIONS","DELETE"} and not path.endswith("/pin") and "/output-view/" not in path:
                    await run_in_threadpool(STORAGE.touch,pid)
            if multipart:
                try:length=int(headers.get(b"content-length",b"0"))
                except ValueError:raise HTTPException(400,"Content-Length tidak valid.")
                max_body=(int(os.getenv("AAS_UPLOAD_MAX_BYTES",str(2*1024**3)))+2*MiB) if upload else 22*MiB
                if length<=0:raise HTTPException(411,"Upload memerlukan Content-Length.")
                if length>max_body:raise HTTPException(413,"Ukuran upload melebihi batas.")
            if upload or job or auxiliary or multipart:
                estimate=length*5 if upload else (32*MiB if job or auxiliary else length)
                await run_in_threadpool(storage_admission_cleanup,estimate)
            if multipart or auxiliary:
                # Multipart spool + decoded image/font/cache budget. Reservation
                # is atomic and persists through response completion.
                await run_in_threadpool(STORAGE.admit,rid,length+(32*MiB if auxiliary else 0));reserved=True
            await self.app(scope,capped_receive,track_send)
        except HTTPException as exc:
            if started:raise
            await JSONResponse({"detail":exc.detail},status_code=exc.status_code)(scope,receive,send)
        finally:
            if reserved:await run_in_threadpool(STORAGE.release,rid)
            if begun:await run_in_threadpool(STORAGE.end,pid)
app.add_middleware(StorageGuard)
app.add_middleware(SecureAccess)


def storage_admission_cleanup(extra=0):
    policy=STORAGE.read()["policy"]
    if not policy["enabled"]:return
    if not policy["limit_bytes"]:
        if min(shutil.disk_usage(x).free for x in {ROOT,DATA,MODELS})>=max(512*MiB,extra+128*MiB):return
    d=STORAGE.inventory()
    if (policy["limit_bytes"] and d["total_bytes"]+extra>=policy["limit_bytes"]*.9) or d["minimum_free"]<max(512*MiB,extra+128*MiB):
        STORAGE.cleanup(automatic=True)

@app.get("/api/storage")
def storage_overview():
    return STORAGE.inventory()

@app.put("/api/storage/policy")
def storage_policy(body:Policy):
    with LOCK:
        d=STORAGE.read();d["policy"]=body.model_dump();STORAGE.write(d,invalidate=False)
        return STORAGE.inventory(allow_scan=False)

class CleanupRequest(BaseModel):
    categories:list[Literal["projects","cache","logs","temp"]]
    confirm:Literal[True]
    token:str=Field(pattern=r"^[a-f0-9]{64}$")

@app.get("/api/storage/cleanup")
def storage_preview():return STORAGE.preview()

@app.post("/api/storage/cleanup")
def storage_cleanup(body:CleanupRequest):return STORAGE.cleanup(list(set(body.categories)),token=body.token)

def backup_protected_roots():
    return (ROOT,DATA,MODELS,PROJECTS,OUTPUT,MUSIC,ROOT/"secure_access")

@app.get("/api/storage/legacy-backups")
def legacy_backup_preview():
    try:return backup_management.legacy_preview(ROOT,backup_protected_roots())
    except (backup_management.BackupError,OSError):raise HTTPException(409,"Inventaris backup tidak aman.")

class LegacyBackupCleanup(BaseModel):
    confirm:Literal[True]
    token:str=Field(pattern=r"^[a-f0-9]{64}$")

@app.post("/api/storage/legacy-backups")
def legacy_backup_cleanup(body:LegacyBackupCleanup):
    with LOCK:
        try:
            result=backup_management.legacy_cleanup(ROOT,body.token,backup_protected_roots())
            STORAGE.cached=None
            LOG.info("legacy backup cleanup deleted=%s bytes=%s",result["deleted"],result["bytes"])
            return result
        except (backup_management.BackupError,OSError) as e:raise HTTPException(409,str(e))

@app.get("/api/releases")
def releases():
    try:return {"releases":release_history.read(ROOT)}
    except (ValueError,OSError):raise HTTPException(503,"Riwayat release tidak tersedia.")

class PinRequest(BaseModel):
    pinned:bool

@app.put("/api/projects/{pid}/pin")
def storage_pin(pid:str,body:PinRequest):return STORAGE.pin(pid,body.pinned)

@app.post("/api/projects/{pid}/lease")
def storage_lease(pid:str):
    STORAGE.touch(pid);return {"protected":True}

@app.get("/api/health")
def health():
    try:
        ff=binary("ffmpeg"); binary("ffprobe")
        ffmpeg=True
    except RuntimeError:
        ffmpeg=False
    return {"ffmpeg":ffmpeg,"models":[size for size in MODELS_CATALOG if model_ready(MODELS,size)],
            "music":sorted(p.name for p in MUSIC.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXT and p.resolve().parent==MUSIC.resolve()),
            "output_dir":str(OUTPUT),"version":"0.10.4","resource":resources.report(),"default_model":recommended_model()}

class SessionLimit(BaseModel):
    limit:int=Field(ge=1,le=5,strict=True)

def session_operation(request:Request, method:str, *args):
    auth=auth_store()
    if auth is None:raise HTTPException(503,"Secure Access belum tersedia.")
    if method!="devices" and request.headers.get("origin")!="http://"+request.headers.get("host","").lower():
        raise HTTPException(403,"Origin Device Management tidak diizinkan.")
    try:return getattr(auth,method)(request.cookies.get(COOKIE,""),*args)
    except SessionError as exc:raise HTTPException(exc.status,exc.detail) from exc

@app.get("/api/devices")
def device_sessions(request:Request,details:bool=False):
    return session_operation(request,"devices",details)

@app.put("/api/devices/limit")
def device_limit(request:Request,body:SessionLimit):
    return session_operation(request,"set_limit",body.limit)

@app.delete("/api/devices/{public_id}")
def disconnect_device(request:Request,public_id:str):
    if not re.fullmatch(r"[a-f0-9]{32}",public_id):
        raise HTTPException(404,"Sesi perangkat sudah tidak tersedia.")
    return session_operation(request,"disconnect",public_id)

@app.get("/api/content-overview")
def content_overview(period:Literal["day","week","month","year"]="month",
                     mode:Literal["all","affiliate","sharing"]="all",anchor:date|None=None):
    try:
        with LOCK,connect() as con:
            return production.overview(con,period,mode,anchor)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

@app.get("/api/projects")
def list_projects():
    with LOCK,connect() as con:
        available=resources.memory_bytes()[1];width=resources.profile().preview_width
        states=production.publication_states(con)
        rows=[json.loads(row[0]) for row in con.execute("SELECT body FROM projects ORDER BY updated DESC")]
        return [public(p,available,width,states.get(p["id"],{})) for p in rows]

@app.post("/api/projects",status_code=201)
def create_project(config:str=Form(...),video:UploadFile=File(...)):
    try:
        value=json.loads(config)
        if not isinstance(value,dict): raise ValueError("Konfigurasi harus berupa objek.")
        mode=value.get("content_mode","affiliate")
        if "model" not in value:value["model"]=recommended_model()
        if mode=="sharing":
            s=SharingSettings.model_validate(value)
            # Ignore sales fields supplied by legacy clients. No required topic,
            # product, problem, framework or commercial copy in Sharing.
            s.sharing_title=s.sharing_title.strip()
            s.product=s.sharing_title or Path(video.filename or "Sharing").stem[:100].strip() or "Sharing"
            s.problem=""
            s.hook_text=""
            s.reference_script=""
            s.warm_grade=False
            s.color_treatment="natural"
            s.remove_silence=s.cut_mode!="off"
        elif mode=="affiliate":
            s=Settings.model_validate(value)
            s.product=s.product.strip(); s.problem=s.problem.strip()
            if not s.product or not s.problem:
                raise HTTPException(422,"Nama produk dan permasalahan wajib diisi.")
        else: raise ValueError("Mode konten tidak valid.")
    except (ValidationError,ValueError) as exc:
        raise HTTPException(422,str(exc))
    resolve_music(s.music)
    ext=Path(video.filename or "").suffix.lower()
    if ext not in VIDEO_EXT:
        raise HTTPException(400,"Format video tidak didukung.")
    return store_upload(s,video,ext)

def store_upload(s,video,ext):
    pid=uuid.uuid4().hex
    upload_size=video.size
    if upload_size is None:
        video.file.seek(0,2);upload_size=video.file.tell();video.file.seek(0)
    if upload_size>int(os.environ.get("AAS_UPLOAD_MAX_BYTES",str(2*1024**3))):raise HTTPException(413,"Video melebihi batas upload.")
    STORAGE.admit(pid,max(upload_size*4,32*MiB))
    f=folder(pid); name="original"+ext
    try:
        f.mkdir()
        with (f/name).open("xb") as dst:
            size=0
            while chunk:=video.file.read(1024*1024):
                size+=len(chunk)
                if size>int(os.environ.get("AAS_UPLOAD_MAX_BYTES",str(2*1024**3))):
                    raise HTTPException(413,"Video melebihi batas upload.")
                if shutil.disk_usage(PROJECTS).free<len(chunk)+128*MiB:raise HTTPException(507,"Ruang disk tidak cukup.")
                dst.write(chunk)
            if size==0:
                raise HTTPException(400,"Video kosong.")
        try:validate_source(f/name)
        except InvalidSource as exc:raise HTTPException(422,str(exc)) from exc
    except Exception:
        if f.exists():shutil.rmtree(f)
        STORAGE.release(pid)
        raise
    finally:
        video.file.close()
    try:STORAGE.check(pid=pid)
    except HTTPException:
        shutil.rmtree(f);STORAGE.release(pid);raise
    try:
        settings=s.model_dump()
        settings["cover_visual"]=TEMPLATES.default("cover") or CoverStyle().model_dump()
        settings["subtitle_visual"]=TEMPLATES.active_subtitle_default()
        studio.save_config(settings,studio.default_style(sharing.is_sharing(settings)))
        p=put({"id":pid,"created_at":now(),"settings":settings,"original_name":video.filename,
               "original_file":name,"status":"queued","stage":"prepare","progress":0,"message":"Dalam antrean",
               "error":None,"duration":None,"cues":[],"revision":0,"approved_revision":None,"subtitle_source":None,"outputs":[]})
        STORAGE.cached=None
        EXEC.submit(process_job,pid)
        return public(p)
    except Exception:
        try:get(pid)
        except HTTPException:
            if safe_tree(f):shutil.rmtree(f)
        STORAGE.release(pid)
        raise

@app.get("/api/projects/{pid}")
def project(pid:str):
    return public(get(pid))

def deletion_path(root:Path,name:str)->Path:
    """Only a direct, real child of its designated root may be staged."""
    if not isinstance(name,str) or not name or name in {".",".."} or any(c in name for c in ("/","\\",":")) or name.casefold().startswith(".aas-delete-") or name.endswith((".", " ")) or any(ord(c)<32 for c in name):
        raise HTTPException(409,"Lokasi data project tidak aman.")
    if not safe_path(root) or root.resolve()!=root:
        raise HTTPException(409,"Root data project tidak aman.")
    path=root/name
    if STORAGE.protected_path(path):raise HTTPException(409,"Folder memuat data sistem/model yang dilindungi.")
    try:
        if path.is_symlink() or (hasattr(path,"is_junction") and path.is_junction()) or path.resolve()!=root/name:
            raise HTTPException(409,"Lokasi data project tidak aman.")
        if path.exists() and (not path.is_dir() or not safe_tree(path)):
            raise HTTPException(409,"Lokasi data project bukan folder.")
    except OSError as exc:
        raise HTTPException(409,"Lokasi data project tidak dapat diperiksa.") from exc
    return path

@app.delete("/api/projects/{pid}")
def delete_project(pid:str,delete_outputs:bool=False):
    # Visual previews use the same lock; never remove media they are reading.
    if not VISUAL_LOCK.acquire(blocking=False):
        LOG.warning("delete refused project=%s reason=visual_busy",pid)
        raise HTTPException(409,"Preview visual sedang diproses. Coba lagi setelah selesai.")
    try:
        with LOCK, measured("delete_project",pid):
            p=get(pid); ensure_idle(p)
            if STORAGE.requests.get(pid,0)>1:raise HTTPException(409,"Project sedang diakses. Coba lagi.")
            if pid in STORAGE.read()["pins"]:raise HTTPException(409,"Unpin project sebelum menghapus.")
            primary=deletion_path(PROJECTS,pid)
            paths=[primary]
            if delete_outputs:
                with connect() as con:
                    other=[json.loads(row[0]) for row in con.execute("SELECT body FROM projects WHERE id<>?",(pid,))]
                shared={o.get("folder","").casefold() for q in other for o in q.get("outputs",[]) if isinstance(o.get("folder"),str)}
                for record in p.get("outputs",[]):
                    name=record.get("folder")
                    path=deletion_path(OUTPUT,name)
                    if name.casefold() in shared:
                        raise HTTPException(409,"Folder output juga dirujuk project lain; hapus tanpa output.")
                    if path not in paths: paths.append(path)
            # Move on the same volume first. A failed move or DB commit restores
            # prior moves; no recursive removal occurs before a successful commit.
            moves=[]
            con=connect()
            try:
                for path in paths:
                    if not path.exists(): continue
                    staged=path.parent/(".aas-delete-"+uuid.uuid4().hex)
                    LOG.info("delete stage project=%s original=%s staged=%s",pid,path,staged)
                    path.rename(staged)
                    moves.append((path,staged))
                # Preserve any legacy render records in the same transaction.
                production.init(con)
                production.record_project(con,p)
                con.execute("DELETE FROM projects WHERE id=?",(pid,))
                con.commit()
            except Exception as exc:
                con.rollback()
                failed=[]
                for original,staged in reversed(moves):
                    try: staged.rename(original)
                    except OSError:
                        failed.append(str(staged))
                        LOG.exception("delete restore failed project=%s original=%s staged=%s",pid,original,staged)
                LOG.exception("delete failed project=%s",pid)
                detail="Project gagal dihapus. Tutup video/folder yang sedang digunakan lalu coba lagi."
                if failed: detail="Penghapusan gagal; pemulihan folder tidak lengkap. Periksa log dan folder: "+", ".join(failed)
                raise HTTPException(409,detail) from exc
            finally:
                con.close()
            warnings=[]
            for original,staged in moves:
                try: shutil.rmtree(staged)
                except OSError:
                    LOG.exception("delete cleanup failed project=%s staged=%s",pid,staged)
                    warnings.append(str(staged))
            LOG.info("delete complete project=%s delete_outputs=%s folders=%d cleanup_pending=%d",pid,delete_outputs,len(moves),len(warnings))
            STORAGE.cached=None
            return {"id":pid,"deleted":True,"delete_outputs":delete_outputs,"cleanup_pending":warnings}
    finally:
        VISUAL_LOCK.release()

@app.get("/api/projects/{pid}/history-thumbnail")
def history_thumbnail(pid:str):
    from fastapi.responses import Response
    from engine.smart_thumbnail import extract_frame,jpeg
    p=get(pid);root=folder(pid)
    if not safe_path(root):raise HTTPException(404,"Thumbnail belum tersedia.")
    cover=root/"cover_preview.jpg"
    if safe_path(cover) and cover.is_file():return FileResponse(cover,media_type="image/jpeg",headers={"Cache-Control":"private, max-age=120"})
    video=root/"prepared.mp4"
    if not safe_path(video) or not video.is_file():raise HTTPException(404,"Thumbnail belum tersedia.")
    # One small frame, no media writes. Serialize with other visual work.
    try:
        with VISUAL_LOCK:
            raw=jpeg(extract_frame(video,0,135,240))
        return Response(raw,media_type="image/jpeg",headers={"Cache-Control":"private, max-age=120"})
    except Exception:raise HTTPException(404,"Thumbnail belum tersedia.")

@app.api_route("/api/projects/{pid}/preview",methods=["GET","HEAD"])
def preview(pid:str,request:Request,variant:str|None=None,version:str|None=None):
    get(pid); path=folder(pid)/"prepared.mp4"
    if not recovery.file_ok(path): raise HTTPException(404,"Preview belum tersedia.")
    if variant is None or variant=="prepared.mp4":chosen=path
    else:
        chosen=next((candidate for w in (480,540) if (candidate:=preview_path(path,w)).name==variant and recovery.file_ok(candidate)),None)
        if chosen is None:raise HTTPException(404,"Preview ringan tidak tersedia; buka ulang project.")
    return stream_video(chosen,request,version)

@app.get("/api/projects/{pid}/subtitles/{kind}")
def subtitles_file(pid:str,kind:Literal["original","reviewed"]):
    get(pid); path=folder(pid)/f"{kind}.srt"
    if not path.exists(): raise HTTPException(404,"Subtitle belum tersedia.")
    return FileResponse(path,filename=path.name,media_type="application/x-subrip")

@app.put("/api/projects/{pid}/review")
def review(pid:str,body:Review):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not (folder(pid)/"prepared.mp4").exists() or not p["duration"]:
            raise HTTPException(409,"Video belum diproses.")
        try:
            cues=validate([c.model_dump() for c in body.cues],p["duration"],p["cues"])
        except ValueError as exc:
            raise HTTPException(422,str(exc))
        if cues!=p["cues"]:
            p.update(cues=cues,revision=p["revision"]+1,approved_revision=None,opening_hook_choice=None,
                     status="needs_review",stage="review",error=None,message="Subtitle disimpan. Approval diperlukan.")
            save_review_files(p)
            put(p)
        return public(p)

@app.post("/api/projects/{pid}/review/resegment")
def resegment_review(pid:str,body:Approval):
    """Explicitly apply current Words on screen to existing reviewed text."""
    with LOCK:
        p=get(pid);ensure_idle(p);ensure_revision(p,body.revision)
        if not p.get("duration") or not p.get("cues"):
            raise HTTPException(409,"Subtitle belum tersedia.")
        try:
            valid=validate(p["cues"],p["duration"],p["cues"])
            grouped=segment_transcript(valid,p["duration"],words_on_screen(p["settings"]))
            cues=validate(grouped,p["duration"],grouped)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from exc
        if cues!=p["cues"]:
            STORAGE.check(2*MiB,pid)
            backup_transcript(p)
            p.update(cues=cues,revision=p["revision"]+1,approved_revision=None,opening_hook_choice=None,
                     status="needs_review",stage="review",error=None,progress=100,
                     message="Subtitle disesuaikan dengan Words on screen. Review dan approve kembali.")
            save_review_files(p);put(p)
        return public(p)

@app.post("/api/projects/{pid}/import-srt")
def import_srt(pid:str,body:ImportSRT):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not p["duration"] or not (folder(pid)/"prepared.mp4").exists():
            raise HTTPException(409,"Video belum diproses.")
        try:
            cues=validate(parse_srt(body.text),p["duration"])
        except ValueError as exc:
            raise HTTPException(422,str(exc))
        if not cues:
            raise HTTPException(422,"SRT kosong.")
        p.update(cues=cues,learning_baseline=[],revision=p["revision"]+1,approved_revision=None,opening_hook_choice=None,subtitle_source="imported",
                 status="needs_review",stage="review",error=None,progress=100,message="SRT diimpor. Approval diperlukan.")
        save_review_files(p,original=True); put(p)
        return public(p)

@app.put("/api/projects/{pid}/opening-hook")
def opening_hook(pid:str,body:OpeningHook):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not p.get("duration") or not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Video belum diproses.")
        if sharing.is_sharing(p["settings"]):
            raise HTTPException(409,"Sharing mempertahankan urutan rekaman.")
        if body.cue_index is not None and not describe_hook(p["cues"],body.cue_index,p["duration"]):
            raise HTTPException(422,"Pilih subtitle dalam durasi 0.55–12 detik yang valid.")
        p["opening_hook_choice"]={"revision":body.revision,"cue_index":body.cue_index} if body.cue_index is not None else None
        return public(put(p))

@app.post("/api/projects/{pid}/approve")
def approve(pid:str,body:Approval):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not p["cues"] or not p["duration"] or not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Tidak ada subtitle untuk disetujui.")
        p.update(approved_revision=p["revision"],status="approved",stage="review",message="Subtitle disetujui.",error=None)
        # Commit approved text first, then learn once per project. Memory failure is
        # non-fatal and must not invalidate manual subtitle approval.
        put(p)
        if p.get("subtitle_source")=="whisper" and p.get("learning_baseline"):
            try:
                with connect() as con:
                    memory.learn(con,pid,p["learning_baseline"],p["cues"])
            except Exception:LOG.exception("Adaptive transcription memory failed project=%s",pid)
        return public(p)

@app.get("/api/projects/{pid}/framing")
def get_framing(pid:str):
    p=get(pid)
    if sharing.is_sharing(p["settings"]):raise HTTPException(409,"Framing tidak tersedia untuk Sharing.")
    return {"framing":framing.config(p["settings"]).model_dump(),"framing_revision":p.get("framing_revision",0)}

@app.put("/api/projects/{pid}/framing")
def save_framing(pid:str,body:FramingRequest):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if sharing.is_sharing(p["settings"]) or not p.get("duration") or not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Framing hanya tersedia untuk video Affiliate yang sudah diproses.")
        if body.framing_revision!=p.get("framing_revision",0):
            raise HTTPException(409,"Framing berubah di perangkat lain. Muat ulang.")
        p["settings"]["framing"]=framing.normalize(body.framing.model_dump()).model_dump()
        p["framing_revision"]=body.framing_revision+1
        put(p)
        return {"framing":p["settings"]["framing"],"framing_revision":p["framing_revision"]}

@app.put("/api/projects/{pid}/render-config")
def render_config(pid:str,body:RenderConfig):
    with LOCK:
        p=get(pid); ensure_idle(p); resolve_music(body.music)
        if sharing.is_sharing(p["settings"]):
            raise HTTPException(409,"Gunakan profil Sharing untuk treatment render.")
        changes=body.model_dump()
        if "noise_reduction" not in body.model_fields_set:changes.pop("noise_reduction",None)
        p["settings"].update(changes); return public(put(p))

@app.put("/api/projects/{pid}/render-profile")
def render_profile(pid:str,body:RenderProfile):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not p.get("duration") or not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Video belum diproses.")
        if sharing.is_sharing(p["settings"]):
            raise HTTPException(409,"Gunakan profil Sharing.")
        changes=EDITING_PROFILES[body.profile].copy()
        if color_state(p["settings"])["locked"]:
            changes.pop("color_treatment")
        # Preprocessing, review approval, music, caption mode, and noise
        # reduction are explicitly preserved.
        p["settings"].update(changes)
        return public(put(p))

@app.put("/api/projects/{pid}/render-color")
def render_color(pid:str,body:RenderColor):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not p.get("duration") or not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Video belum diproses.")
        if sharing.is_sharing(p["settings"]):
            raise HTTPException(409,"Warna mengikuti profil Sharing.")
        if color_state(p["settings"])["locked"] and body.color_treatment!="natural":
            raise HTTPException(409,"Warm grade sudah diterapkan pada prepared video lama. Buat project baru dari video asli untuk mengganti treatment.")
        p["settings"]["color_treatment"]=body.color_treatment
        return public(put(p))

@app.put("/api/projects/{pid}/sharing-profile")
def sharing_profile(pid:str,body:SharingRenderProfile):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not sharing.is_sharing(p["settings"]):
            raise HTTPException(409,"Profil Sharing hanya tersedia untuk Sharing Mode.")
        if not p.get("duration") or not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Video belum diproses.")
        p["settings"]["sharing_profile"]=body.profile
        p["visual_revision"]=p.get("visual_revision",0)+1
        return public(put(p))

@app.post("/api/projects/{pid}/render",status_code=202)
def start_render(pid:str,body:Approval):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if body.framing_revision is not None and body.framing_revision!=p.get("framing_revision",0):
            raise HTTPException(409,"Framing berubah. Muat ulang project.")
        if body.visual_revision is not None and body.visual_revision!=p.get("visual_revision",0):
            raise HTTPException(409,"Style subtitle berubah. Muat ulang project sebelum render.")
        if not p["cues"] or p["approved_revision"]!=p["revision"]:
            raise HTTPException(409,"Setujui versi subtitle terbaru sebelum render.")
        resolve_music(p["settings"]["music"])
        STORAGE.admit(pid,max((folder(pid)/"prepared.mp4").stat().st_size*2 if (folder(pid)/"prepared.mp4").exists() else 0,int((p.get("duration") or 0)*3*MiB),32*MiB))
        p.update(status="queued",stage="render",progress=0,message="Render dalam antrean",error=None)
        put(p); EXEC.submit(render_job,pid)
        return public(p)

@app.post("/api/projects/{pid}/retranscribe",status_code=202)
def start_retranscribe(pid:str,body:Retranscribe):
    with LOCK:
        p=get(pid); ensure_idle(p); ensure_revision(p,body.revision)
        if not (folder(pid)/"prepared.mp4").is_file():
            raise HTTPException(409,"Video preview belum tersedia.")
        if not model_ready(MODELS,body.model):
            raise HTTPException(400,f"Model {body.model} belum tersedia. Jalankan download-model.bat {body.model}.")
        settings=copy.deepcopy(p["settings"])
        settings.update(model=body.model,vocabulary=body.vocabulary.strip(),reference_script="" if sharing.is_sharing(settings) else body.reference_script.strip())
        STORAGE.admit(pid,32*MiB)
        previous_status,previous_stage=p["status"],p["stage"]
        p.update(status="queued",stage="transcribe",progress=0,message="Transkripsi ulang dalam antrean",error=None)
        put(p)
        EXEC.submit(retranscribe_job,pid,settings,previous_status,previous_stage)
        return public(p)

def segment_retranscribe_job(pid,settings,revision,index,previous_status,previous_stage):
    try:
        p=get(pid)
        selected=p["cues"][index]; a,b=selected["start"],selected["end"]
        update(pid,status="processing",stage="transcribe",progress=0,error=None,message="Transkripsi ulang cue")
        replacement=transcribe_prepared(pid,folder(pid)/"prepared.mp4",p["duration"],settings,0,100,a,b)
        updated=integrate_span(p["cues"],replacement,a,b,p["duration"])
        with LOCK:
            p=get(pid); ensure_revision(p,revision)
            STORAGE.check(2*MiB,pid)
            backup_transcript(p)
            # Keep other cues verbatim. Forget only the original learning baseline
            # within this replaced span, without counting machine edits as corrections.
            baseline=[c for c in p.get("learning_baseline",[]) if c["end"]<=a or c["start"]>=b]
            if p.get("subtitle_source")=="whisper":
                baseline=sorted(baseline+replacement,key=lambda c:c["start"])
            p.update(cues=updated,learning_baseline=baseline,revision=p["revision"]+1,
                     approved_revision=None,opening_hook_choice=None,status="needs_review",stage="review",
                     progress=100,message="Cue ditranskripsi ulang. Review hasil sebelum approve.",error=None)
            save_review_files(p);put(p)
    except Exception as exc:
        LOG.exception("Partial transcription failed project=%s",pid)
        update(pid,status=previous_status,stage=previous_stage,progress=100,
               message="Transkripsi cue gagal: "+str(exc)[:1900],error=str(exc)[:4000])
    finally:STORAGE.release(pid)

@app.post("/api/projects/{pid}/retranscribe-segment",status_code=202)
def start_segment_retranscribe(pid:str,body:SegmentRetranscribe):
    with LOCK:
        p=get(pid); ensure_idle(p);ensure_revision(p,body.revision)
        if not p.get("duration") or not (folder(pid)/"prepared.mp4").is_file() or body.cue_index>=len(p["cues"]):
            raise HTTPException(409,"Cue atau video belum tersedia.")
        settings=copy.deepcopy(p["settings"])
        settings["model"]=body.model or settings.get("model",DEFAULT_MODEL)
        if not model_ready(MODELS,settings["model"]):
            raise HTTPException(400,"Model belum tersedia. Unduh model terlebih dahulu.")
        STORAGE.admit(pid,32*MiB)
        status,stage=p["status"],p["stage"]
        p.update(status="queued",stage="transcribe",progress=0,message="Cue dalam antrean",error=None)
        put(p)
        EXEC.submit(segment_retranscribe_job,pid,settings,body.revision,body.cue_index,status,stage)
        return public(p)

@app.get("/api/transcription-memory")
def get_transcription_memory():
    with LOCK,connect() as con:return memory.state(con)

@app.put("/api/transcription-memory")
def set_transcription_memory(body:LearningPreference):
    with LOCK,connect() as con:
        memory.set_enabled(con,body.enabled)
        return memory.state(con)

@app.post("/api/transcription-memory/add")
def add_transcription_vocabulary(body:ManualVocabulary):
    with LOCK,connect() as con:
        try:memory.add_term(con,body.term)
        except ValueError as exc:raise HTTPException(422,str(exc))
        return memory.state(con)

@app.post("/api/transcription-memory/dismiss")
def dismiss_transcription_memory(body:MemoryEntry):
    with LOCK,connect() as con:
        memory.dismiss(con,body.source,body.target)
        return memory.state(con)

@app.get("/api/projects/{pid}/transcript-backups/{bid}")
def transcript_backup(pid:str,bid:str):
    p=get(pid)
    record=next((r for r in p.get("transcript_backups",[]) if r["id"]==bid),None)
    if not record: raise HTTPException(404,"Backup tidak ditemukan.")
    path=folder(pid)/"subtitle_history"/record["id"]/"reviewed.srt"
    if not path.is_file(): raise HTTPException(404,"File backup tidak ditemukan.")
    return FileResponse(path,filename=f"reviewed-rev{record['revision']}-{record['model']}.srt",media_type="application/x-subrip")

@app.post("/api/projects/{pid}/retry",status_code=202)
def retry(pid:str):
    with LOCK:
        p=get(pid); ensure_idle(p)
        if not recovery.candidate(p):
            raise HTTPException(409,"Retry tersedia untuk preprocessing/transkripsi yang gagal.")
        if not recovery.file_ok(folder(pid)/p["original_file"]):
            raise HTTPException(409,"Video sumber tidak tersedia. Project tetap disimpan.")
        # A completed checkpoint can be recovered even if no AI inference is needed.
        # Revalidate in the worker; requests never auto-start on GET.
        STORAGE.admit(pid,max(32*MiB,(folder(pid)/p["original_file"]).stat().st_size*3 if not (folder(pid)/"prepared.mp4").is_file() else 32*MiB))
        p.update(status="queued",stage=p["stage"],progress=0,message="Dalam antrean",error=None,memory_stage=None)
        put(p); EXEC.submit(process_job,pid); return public(p)

def output_record(pid,oid):
    p=get(pid)
    record=next((o for o in p["outputs"] if o["id"]==oid),None)
    if not record: raise HTTPException(404,"Output tidak ditemukan.")
    return record

@app.post("/api/projects/{pid}/outputs/{oid}/output-view/{viewer}")
def start_output_view(pid:str,oid:str,viewer:str):
    if not re.fullmatch(r"[a-f0-9]{32}",viewer):
        raise HTTPException(422,"ID preview tidak valid.")
    with LOCK:
        output_file(output_record(pid,oid),"video")
        STORAGE.output_view(pid,oid,viewer)
    return {"active":True}

@app.delete("/api/projects/{pid}/outputs/{oid}/output-view/{viewer}")
def end_output_view(pid:str,oid:str,viewer:str):
    if not re.fullmatch(r"[a-f0-9]{32}",viewer):
        raise HTTPException(422,"ID preview tidak valid.")
    STORAGE.output_view(pid,oid,viewer,False)
    return {"active":False}

@app.delete("/api/projects/{pid}/outputs/{oid}")
def delete_render_output(pid:str,oid:str):
    """Delete exactly one owned output; preserve project data and ledgers."""
    with LOCK,measured("delete_render_output",pid):
        p=get(pid);ensure_idle(p)
        matches=[o for o in p["outputs"] if o["id"]==oid]
        if not matches:raise HTTPException(404,"Output tidak ditemukan.")
        if len(matches)!=1:raise HTTPException(409,"ID hasil render tidak unik.")
        record=matches[0]
        if pid in STORAGE.read()["pins"]:raise HTTPException(409,"Unpin project sebelum menghapus hasil render.")
        if STORAGE.requests.get(pid,0)>1 or STORAGE.viewing_output(pid,oid):
            raise HTTPException(409,"Hasil render sedang diakses. Tutup preview atau tunggu download selesai, lalu coba lagi.")
        path=deletion_path(OUTPUT,record.get("folder"))
        con=connect()
        staged=None
        try:
            # Refuse shared folders, including duplicate references within one project.
            for raw, in con.execute("SELECT body FROM projects"):
                q=json.loads(raw)
                for other in q.get("outputs",[]):
                    if q["id"]==pid and other.get("id")==oid:continue
                    if isinstance(other.get("folder"),str) and other["folder"].casefold()==path.name.casefold():
                        raise HTTPException(409,"Folder hasil render juga dirujuk output lain.")
            if path.exists():
                target=path.parent/(".aas-delete-"+uuid.uuid4().hex)
                path.rename(target)
                staged=target
            # Preserve old output metadata before removing it from the live project.
            production.init(con)
            production.record_project(con,p)
            p["outputs"]=[o for o in p["outputs"] if o["id"]!=oid]
            if not p["outputs"] and p["status"]=="rendered":
                approved=p.get("approved_revision")==p.get("revision") and bool(p.get("cues"))
                p.update(status="approved" if approved else "needs_review",stage="review",progress=100,
                         message="Hasil render dihapus. Project tetap tersimpan.",error=None)
            p["updated_at"]=now()
            con.execute("UPDATE projects SET updated=?,body=? WHERE id=?",(p["updated_at"],json.dumps(p,ensure_ascii=False),pid))
            con.commit()
        except Exception as exc:
            con.rollback()
            if staged is not None:
                try:staged.rename(path)
                except OSError:
                    LOG.exception("output restore failed project=%s output=%s staged=%s",pid,oid,staged)
                    raise HTTPException(409,"Penghapusan gagal; pemulihan folder tidak lengkap. Periksa log: "+str(staged)) from exc
            if isinstance(exc,HTTPException):raise
            LOG.exception("output deletion failed project=%s output=%s",pid,oid)
            raise HTTPException(409,"Hasil render gagal dihapus. Tutup video/folder yang sedang digunakan lalu coba lagi.") from exc
        finally:
            con.close()
        warnings=[]
        if staged is not None:
            try:shutil.rmtree(staged)
            except OSError:
                LOG.exception("output cleanup failed project=%s output=%s staged=%s",pid,oid,staged)
                warnings.append(str(staged))
        STORAGE.cached=None
        LOG.info("output deleted project=%s output=%s cleanup_pending=%d",pid,oid,len(warnings))
        return {"id":oid,"deleted":True,"cleanup_pending":warnings,"project":public(p)}

class PublicationRequest(BaseModel):
    published: bool=Field(strict=True)
    publication_revision: int=Field(ge=0,strict=True)

@app.put("/api/projects/{pid}/outputs/{oid}/publication")
def output_publication(pid:str,oid:str,body:PublicationRequest):
    with LOCK,connect() as con:
        p=get(pid)
        record=next((o for o in p["outputs"] if o["id"]==oid),None)
        if not record: raise HTTPException(404,"Output tidak ditemukan.")
        try:
            return production.set_publication(con,p,record,body.published,body.publication_revision)
        except production.PublicationConflict as exc:
            raise HTTPException(409,str(exc)) from exc

def output_file(record,kind):
    root=deletion_path(OUTPUT,record["folder"])
    legacy="final.mp4" if kind=="video" else "cover.jpg"
    name=record.get(kind+"_filename") or legacy
    # Only a stored basename with the correct suffix, not a path or symlink.
    suffix=".mp4" if kind=="video" else ".jpg"
    if not isinstance(name,str) or not name.endswith(suffix) or name in {".",".."} or any(c in name for c in ("/","\\",":")) or any(ord(c)<32 for c in name):
        raise HTTPException(409,"Nama file output tidak aman.")
    path=root/name
    if path.is_symlink() or path.resolve()!=path or not path.is_file():
        raise HTTPException(404,"File output tidak ditemukan.")
    return path

def output_path(pid,oid):
    return output_file(output_record(pid,oid),"video").parent

@app.api_route("/api/projects/{pid}/outputs/{oid}/video",methods=["GET","HEAD"])
def output_video(pid:str,oid:str,request:Request):
    return stream_video(output_file(output_record(pid,oid),"video"),request)

@app.get("/api/projects/{pid}/outputs/{oid}/download")
def output_download(pid:str,oid:str):
    path=output_file(output_record(pid,oid),"video")
    return FileResponse(path,filename=path.name,media_type="video/mp4")

@app.post("/api/projects/{pid}/outputs/{oid}/open")
def output_open(pid:str,oid:str):
    path=output_path(pid,oid)
    if os.name=="nt":
        os.startfile(str(path))
    else:
        raise HTTPException(400,"Open folder tersedia pada Windows. Path: "+str(path))
    return {"path":str(path)}

# Visual-only edits are independent from subtitle review revisions.
class TemplateMutation(BaseModel):
    action: Literal["save","duplicate","delete","default"]
    id: str|None=None
    name: str|None=None
    config: dict|None=None

class CoverRequest(BaseModel):
    config: CoverStyle
    hook: str=Field(default="",max_length=400)
    keywords: str=Field(default="",max_length=250)
    index: int=Field(default=0,ge=0,le=10000)

class SubtitleRequest(BaseModel):
    config: SubtitleStyle|None=None
    time: float=Field(default=0,ge=0)
    applied: bool=False
    visual_revision: int|None=None

@app.get("/api/templates/{kind}")
def get_templates(kind:Literal["cover","subtitle"]):
    return TEMPLATES.active_subtitles() if kind=="subtitle" else TEMPLATES.list(kind)

@app.post("/api/templates/{kind}")
def mutate_template(kind:Literal["cover","subtitle"],body:TemplateMutation):
    try: return TEMPLATES.change(kind,body.action,body.id,body.name,body.config)
    except (ValueError,ValidationError) as exc: raise HTTPException(422,str(exc))

def ranked_for(p,hook):
    cache=folder(p["id"])/"cover_rank.json"
    key=[p["revision"],p["duration"],hook]
    with VISUAL_LOCK:
        if cache.exists():
            data=json.loads(cache.read_text(encoding="utf-8"))
            if data["key"]==key: return data["ranked"]
        ranked=rank_frames(folder(p["id"])/"prepared.mp4",p["cues"],hook)
        write_json(cache,{"key":key,"ranked":ranked})
        return ranked

@app.get("/api/projects/{pid}/visuals")
def visual_state(pid:str):
    p=get(pid); s=p["settings"]
    return {"visual_revision":p.get("visual_revision",0),"hook":hook_for(p),"manual_hook":s.get("hook_text",""),
            "script_hook":extract_hook(s.get("reference_script","")),
            "keywords":s.get("cover_keywords",""),"index":s.get("cover_index",0),
            "cover":CoverStyle.model_validate(s.get("cover_visual") or TEMPLATES.default("cover") or {}).model_dump(),
            "subtitle":SubtitleStyle.model_validate(s["subtitle_visual"]).model_dump() if s.get("subtitle_visual") else None,
            "has_cover":(folder(pid)/"cover_preview.jpg").exists()}

@app.put("/api/projects/{pid}/visuals/cover")
def apply_cover(pid:str,body:CoverRequest):
    with LOCK:
        p=get(pid); ensure_idle(p)
        hook=body.hook.strip() or hook_for({**p,"settings":{**p["settings"],"hook_text":""}})
        if hook:
            try: compose(Image.new("RGB",(1080,1920)),hook,body.config.model_dump(),{"top":0,"middle":1,"bottom":2},body.keywords)
            except (ValueError,RuntimeError) as exc: raise HTTPException(422,str(exc))
        p["settings"].pop("smart_thumbnail",None)
        p["settings"].pop("thumbnail_studio",None);p["settings"].pop("video_cover",None);p["thumbnail_revision"]=p.get("thumbnail_revision",0)+1
        p["settings"].update(cover_visual=body.config.model_dump(),hook_text=body.hook.strip(),cover_keywords=body.keywords,cover_index=body.index)
        return public(put(p))

def subtitle_overlay_data(p):
    """Build the same ASS captions as final render, without video encoding."""
    settings={**p["settings"],"motion":False}
    if sharing.is_sharing(settings):
        direction=sharing.analyze(p["cues"],settings,p["duration"] or 0)
        return {"revision":p["revision"],"visual_revision":p.get("visual_revision",0),
                "ass":sharing.build_ass(direction,settings)}
    direction=analyze(copy.deepcopy(p["cues"]),settings["product"],settings["problem"],
                      settings["framework"],settings["style"],p["duration"] or 0)
    return {"revision":p["revision"],"visual_revision":p.get("visual_revision",0),
            "ass":build_ass(direction,settings)}

@app.get("/api/projects/{pid}/visuals/subtitle-overlay")
def get_subtitle_overlay(pid:str):
    p=get(pid)
    try:
        with measured("subtitle_overlay",pid):
            data=subtitle_overlay_data(p)
    except (ValueError,RuntimeError) as exc:
        raise HTTPException(422,str(exc))
    return JSONResponse(data,headers={"Cache-Control":"no-store"})

@app.put("/api/projects/{pid}/visuals/subtitle")
def apply_subtitle(pid:str,body:SubtitleRequest):
    with LOCK:
        p=get(pid); ensure_idle(p)
        if sharing.is_sharing(p["settings"]):
            raise HTTPException(409,"Subtitle dinamis mengikuti profil Sharing.")
        p["settings"].pop("subtitle_studio",None)
        p["settings"].pop("subtitle_studio_refinement",None)
        p["settings"]["subtitle_visual"]=body.config.model_dump() if body.config else None
        p["visual_revision"]=p.get("visual_revision",0)+1
        # Validate the full timeline before committing; no FFmpeg execution.
        try:
            with measured("subtitle_overlay",pid):
                overlay=subtitle_overlay_data(p)
        except (ValueError,RuntimeError) as exc:
            raise HTTPException(422,str(exc))
        LOG.info("subtitle apply project=%s visual_revision=%s subtitle_revision=%s effect=%s",pid,p["visual_revision"],p["revision"],body.config.effect if body.config else "legacy")
        return {**public(put(p)),"subtitle_overlay":overlay}

# New storage/API is intentionally independent of the legacy visual schema.
class StudioRequest(BaseModel):
    config: studio.StudioStyle
    visual_revision: int|None=None

def studio_catalog():
    return {"templates":[{**t,"ass":studio.build(studio.SAMPLE,t["config"]),
             "font_info":studio.font_info(t["config"]["font"],t["config"]["weight"])} for t in studio.PRESETS],
            "fonts":[studio.font_info(f,w) for f,w in studio.BUNDLED], "case_fonts":studio.CASE_FONTS}

@app.get("/api/subtitle-studio/catalog")
def subtitle_studio_catalog():
    return JSONResponse(studio_catalog(),headers={"Cache-Control":"no-store"})

@app.get("/api/subtitle-studio/fonts/{name}")
def subtitle_studio_font(name:str):
    path=next((p for p in studio.BUNDLED.values() if p.name==name),None)
    if path is None:raise HTTPException(404,"Font tidak ditemukan")
    return FileResponse(path,media_type="font/ttf")

@app.post("/api/subtitle-studio/sample")
def subtitle_studio_sample(body:StudioRequest):
    try:return {"ass":studio.build(studio.SAMPLE,body.config.model_dump())}
    except (ValueError,RuntimeError) as exc:raise HTTPException(422,str(exc))

@app.post("/api/projects/{pid}/subtitle-studio/overlay")
def subtitle_studio_draft(pid:str,body:StudioRequest):
    p=get(pid)
    studio.save_config(p["settings"],body.config.model_dump())
    try:return subtitle_overlay_data(p)
    except (ValueError,RuntimeError) as exc:raise HTTPException(422,str(exc))

@app.get("/api/projects/{pid}/subtitle-studio")
def subtitle_studio_state(pid:str):
    p=get(pid)
    config=studio.config_for_settings(p["settings"])
    return {"config":config,"visual_revision":p.get("visual_revision",0),
            "legacy":config is None}

@app.put("/api/projects/{pid}/subtitle-studio")
def subtitle_studio_apply(pid:str,body:StudioRequest):
    with LOCK:
        p=get(pid);ensure_idle(p)
        if body.visual_revision is not None and body.visual_revision!=p.get("visual_revision",0):
            raise HTTPException(409,"Visual revision berubah. Muat ulang project.")
        studio.save_config(p["settings"],body.config.model_dump())
        p["visual_revision"]=p.get("visual_revision",0)+1
        try:overlay=subtitle_overlay_data(p)
        except (ValueError,RuntimeError) as exc:raise HTTPException(422,str(exc))
        return {**public(put(p)),"subtitle_overlay":overlay}

@app.post("/api/projects/{pid}/visuals/cover-preview")
def cover_preview(pid:str,body:CoverRequest):
    p=get(pid); ensure_idle(p)
    prepared=folder(pid)/"prepared.mp4"
    if not prepared.exists(): raise HTTPException(409,"Prepared video belum tersedia.")
    hook=body.hook.strip() or hook_for({**p,"settings":{**p["settings"],"hook_text":""}})
    if not hook: raise HTTPException(422,"Isi Hook terlebih dahulu.")
    with VISUAL_LOCK:
        get(pid)
        try:
            with measured("cover_preview",pid):
                meta=generate(prepared,p["cues"],hook,body.config.model_dump(),folder(pid)/"cover_preview.jpg",body.index,body.keywords,ranked_for(p,hook))
        except (ValueError,RuntimeError,subprocess.SubprocessError) as exc: raise HTTPException(422,str(exc))
    return {k:v for k,v in meta.items() if k!="ranked"}

@app.get("/api/projects/{pid}/visuals/cover-preview")
def get_cover_preview(pid:str):
    get(pid); path=folder(pid)/"cover_preview.jpg"
    if not path.exists(): raise HTTPException(404,"Preview cover belum tersedia.")
    return FileResponse(path,media_type="image/jpeg",headers={"Cache-Control":"no-store"})

@app.post("/api/projects/{pid}/visuals/subtitle-preview")
def subtitle_preview(pid:str,body:SubtitleRequest):
    p=get(pid); ensure_idle(p)
    prepared=folder(pid)/"prepared.mp4"
    if not prepared.exists() or not p["duration"]: raise HTTPException(409,"Prepared video belum tersedia.")
    if not p["cues"]: raise HTTPException(422,"Subtitle belum tersedia.")
    if body.applied and body.visual_revision!=p.get("visual_revision",0):
        raise HTTPException(409,"Visual revision berubah. Apply ulang.")
    s=dict(p["settings"])
    if not body.applied:
        s.pop("subtitle_studio",None)
        s["subtitle_visual"]=body.config.model_dump() if body.config else None
    if sharing.is_sharing(s):
        d=sharing.plan(prepared,sharing.analyze(p["cues"],s,p["duration"]),s,MODELS)
    else:
        d=analyze(copy.deepcopy(p["cues"]),s["product"],s["problem"],s["framework"],s["style"],p["duration"])
    # Output-side seek deliberately keeps absolute ASS timestamps and zoom timing.
    start=min(body.time,max(0,p["duration"]-.3))
    if body.applied and not any(c["end"]>start and c["start"]<start+3 for c in p["cues"]):
        # Show the closest spoken cue instead of a blank styled clip.
        nearest=min(p["cues"],key=lambda c:abs(c["start"]-start))
        start=max(0,min(nearest["start"],p["duration"]-.3))
    length=min(3,p["duration"]-start)
    temp=Path(tempfile.mkdtemp(prefix="aas-preview-"))
    try:
        ass=sharing.build_ass(d,s) if sharing.is_sharing(s) else build_ass(d,s)
        filters=sharing.video_filters(d,s) if sharing.is_sharing(s) else video_filters(d,s)
        (temp/"motion.ass").write_text(ass,encoding="utf-8")
        if studio.stage_font(s,temp):filters[-1]+=":fontsdir=fonts"
        cmd=[binary("ffmpeg"),"-hide_banner","-loglevel","error","-y","-filter_threads","2","-i",str(prepared.resolve()),
             "-vf",",".join(filters+["scale=360:640"]),"-ss",str(start),"-t",str(length),
             "-map","0:v:0","-map","0:a:0","-c:v","libx264","-threads","2","-preset","ultrafast","-pix_fmt","yuv420p",
             "-c:a","aac","-movflags","+faststart","-fs",str(24*MiB),"preview.mp4"]
        with VISUAL_LOCK, measured("subtitle_preview",pid):
            get(pid)
            result=subprocess.run(cmd,cwd=temp,capture_output=True,text=True,timeout=180)
        if result.returncode: raise RuntimeError(result.stderr[-2000:])
        if duration(temp/"preview.mp4")<length-.2:raise RuntimeError("Preview tidak lengkap.")
        return FileResponse(temp/"preview.mp4",media_type="video/mp4",headers={"Cache-Control":"no-store","X-Preview-Start":str(start),"X-Visual-Revision":str(p.get("visual_revision",0))},background=BackgroundTask(shutil.rmtree,temp,ignore_errors=True))
    except Exception as exc:
        LOG.exception("subtitle preview failed project=%s",pid)
        shutil.rmtree(temp,ignore_errors=True)
        raise HTTPException(422,"Preview gagal: "+str(exc))

from backend.smart_routes import register as register_smart
register_smart(app,get,put,folder,ensure_idle,ranked_for,hook_for,LOCK,VISUAL_LOCK,DATA,MODELS)
from backend.caption_routes import register as register_caption
register_caption(app,get,put,LOCK)

@app.get("/api/projects/{pid}/outputs/{oid}/cover")
def output_cover(pid:str,oid:str):
    path=output_file(output_record(pid,oid),"cover")
    if not path.is_file(): raise HTTPException(404,"Cover tidak tersedia pada output ini.")
    return FileResponse(path,media_type="image/jpeg",filename=path.name)

if DIST.exists():
    app.mount("/assets",StaticFiles(directory=DIST/"assets"),name="assets")
    @app.get("/")
    def index(): return FileResponse(DIST/"index.html")
else:
    @app.get("/")
    def index(): return JSONResponse({"message":"Frontend belum dibangun. Jalankan setup.bat atau npm run build pada frontend."})
