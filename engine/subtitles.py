"""Subtitle validation, SRT serialization, and local Whisper integration."""
from __future__ import annotations
import json, math, re, os, subprocess
from pathlib import Path

def stamp(seconds: float) -> str:
    ms = round(max(0,seconds)*1000)
    hours, ms = divmod(ms,3600000)
    mins, ms = divmod(ms,60000)
    secs, ms = divmod(ms,1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{ms:03d}"

def srt_text(cues: list[dict]) -> str:
    return "".join(f"{i}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}\n\n"
                   for i,c in enumerate(cues,1))

def parse_srt(raw: str) -> list[dict]:
    def seconds(value: str) -> float:
        m = re.fullmatch(r"(\d+):(\d{2}):(\d{2})[,\.](\d{3})",value.strip())
        if not m:
            raise ValueError("Format timestamp SRT tidak valid.")
        h,mn,s,ms = map(int,m.groups())
        return h*3600+mn*60+s+ms/1000
    cues = []
    for block in re.split(r"\n\s*\n",raw.strip().replace("\r\n","\n").lstrip("\ufeff")):
        lines = block.splitlines()
        if not lines or not any(lines):
            continue
        index = next((i for i,line in enumerate(lines) if "-->" in line),None)
        if index is None:
            raise ValueError("Blok SRT tidak memiliki timestamp.")
        a,b = lines[index].split("-->",1)
        cues.append({"start":seconds(a),"end":seconds(b),"text":" ".join(lines[index+1:]),"words":[]})
    return cues

def validate(cues: list[dict], total: float, previous: list[dict] | None = None) -> list[dict]:
    if len(cues)>10000:
        raise ValueError("Terlalu banyak cue.")
    # Only trust actual word alignments retained from the existing review.
    old = {(round(float(c["start"]),3),round(float(c["end"]),3),c["text"]):c.get("words",[])
           for c in (previous or [])}
    result, last = [], 0.
    for i,c in enumerate(cues,1):
        start,end = round(float(c["start"]),3),round(float(c["end"]),3)
        text = " ".join(str(c["text"]).split())
        if not math.isfinite(start) or not math.isfinite(end) or start<0 or end<=start or start<last-.001 or end>total+.05:
            raise ValueError(f"Cue {i}: timestamp harus berurutan, tidak overlap, dan dalam durasi video.")
        if not text or len(text)>500:
            raise ValueError(f"Cue {i}: teks wajib diisi (maksimal 500 karakter).")
        end = min(end,round(total,3))
        if end<=start:
            raise ValueError(f"Cue {i}: durasi tidak valid.")
        words = old.get((start,end,text),[])
        result.append({"start":start,"end":end,"text":text,"words":words})
        last=end
    return result

def transcribe(video: Path, model_path: Path, progress, *, hotwords: str = "") -> list[dict]:
    if not (model_path/"model.bin").is_file():
        raise RuntimeError("Model Whisper belum tersedia. Jalankan download-model.bat saat online, lalu coba lagi.")
    from .resources import guard
    from .worker_client import run_worker
    name=(model_path.parent.name if model_path.name=="ct2-int8" else model_path.name).removeprefix("faster-whisper-")
    guard(name)
    return run_worker({"task":"transcribe","video":str(video.resolve()),"model":str(model_path.resolve()),"hotwords":hotwords},progress)

def _transcribe_local(video: Path, model_path: Path, progress, *, hotwords: str = "") -> list[dict]:
    if not (model_path/"model.bin").exists():
        raise RuntimeError("Model Whisper belum tersedia. Jalankan download-model.bat saat online, lalu coba lagi.")
    from .resources import profile,process_options
    from faster_whisper import WhisperModel
    progress(.04,"Memuat Faster Whisper CPU INT8")
    model=WhisperModel(str(model_path),device="cpu",compute_type="int8",
                      cpu_threads=profile().whisper_threads,num_workers=1,local_files_only=True)
    # Decode audio with our known FFmpeg executable, avoiding PyAV API differences.
    import numpy as np
    from .video import binary
    audio=subprocess.run([binary("ffmpeg"),"-hide_banner","-v","error","-nostdin","-i",str(video.resolve()),
                          "-vn","-ac","1","-ar","16000","-f","f32le","pipe:1"],
                         capture_output=True,**process_options())
    if audio.returncode:
        raise RuntimeError("Ekstraksi audio gagal: "+audio.stderr.decode(errors="replace")[-1000:])
    samples=np.frombuffer(audio.stdout,dtype=np.float32)
    if not len(samples):
        raise RuntimeError("Audio kosong setelah preprocessing.")
    # Product names and optional user vocabulary bias decoding, not a forced
    # transcript. Standard models explore more candidates (beam=5).
    decoding={"beam_size":5}
    if model_path.name=="ct2-int8" and model_path.parent.name=="faster-whisper-small-id":
        # Publisher recommends greedy decoding for this fine-tuned variant.
        # Bound tokens on short inputs and avoid repeated temperature fallback;
        # a synthetic-audio test with beam=5 was prohibitively slow on CPU.
        seconds=min(30,len(samples)/16000)
        decoding={"beam_size":1,"temperature":0.0,
                  "max_new_tokens":min(256,max(64,math.ceil(seconds*12)+24))}
    segments, info=model.transcribe(samples,language="id",task="transcribe",word_timestamps=True,
                                  vad_filter=False,condition_on_previous_text=False,
                                  hotwords=hotwords.strip() or None,**decoding)
    cues=[]
    # Build readable groups from actual words: 6 words or 2.8 seconds.
    for seg in segments:
        words=[{"text":w.word.strip(),"start":round(max(0,w.start),3),"end":round(w.end,3)}
               for w in (seg.words or []) if w.word.strip() and w.start is not None and w.end is not None and w.end>w.start]
        group=[]
        def flush():
            if group:
                start=max(group[0]["start"],cues[-1]["end"] if cues else 0)
                end=max(start+.001,group[-1]["end"])
                cues.append({"start":start,"end":end,"text":" ".join(w["text"] for w in group),"words":list(group)})
                group.clear()
        for word in words:
            if group and (len(group)>=6 or word["end"]-group[0]["start"]>2.8):
                flush()
            group.append(word)
        flush()
        if not words and seg.text.strip():
            start=max(seg.start,cues[-1]["end"] if cues else 0)
            if seg.end>start:
                cues.append({"start":round(start,3),"end":round(seg.end,3),"text":" ".join(seg.text.split()),"words":[]})
        progress(min(.99,max(.04,seg.end/max(info.duration,.1))),"Transkripsi Bahasa Indonesia")
    progress(1,"Transkripsi selesai")
    return cues

def write_json(path: Path, data) -> None:
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(path)
