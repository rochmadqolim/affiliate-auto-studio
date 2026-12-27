"""Subtitle validation, SRT serialization, and local Whisper integration."""
from __future__ import annotations
import json, math, re, os, subprocess
from pathlib import Path
from .transcription_intelligence import preserve_words, clean_words, segment_words, normalize_word, uncovered_speech
from bisect import bisect_left
from .speech_validation import decoder_evidence, SpeechEvidence, validate_speech
from .word_timing import anchors_in, repair_words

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
    previous=previous or []
    starts=[float(c["start"]) for c in previous]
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
        words = preserve_words(start,end,text,previous,starts)
        result.append({"start":start,"end":end,"text":text,"words":words})
        last=end
    return result

def transcribe(video: Path, model_path: Path, progress, *, hotwords: str = "", start:float|None=None, end:float|None=None, recover:bool=True) -> list[dict]:
    if not (model_path/"model.bin").is_file():
        raise RuntimeError("Model Whisper belum tersedia. Jalankan download-model.bat saat online, lalu coba lagi.")
    from .resources import guard
    from .worker_client import run_worker
    name=(model_path.parent.name if model_path.name=="ct2-int8" else model_path.name).removeprefix("faster-whisper-")
    guard(name)
    return run_worker({"task":"transcribe","video":str(video.resolve()),"model":str(model_path.resolve()),"hotwords":hotwords,"start":start,"end":end,"recover":recover},progress)

def _transcribe_local(video: Path, model_path: Path, progress, *, hotwords: str = "", start:float|None=None, end:float|None=None, recover:bool=True) -> list[dict]:
    if not (model_path/"model.bin").exists():
        raise RuntimeError("Model Whisper belum tersedia. Jalankan download-model.bat saat online, lalu coba lagi.")
    from .resources import profile,process_options,ffmpeg_threads
    progress(.01,"Ekstraksi audio untuk transkripsi")
    # Decode audio with our known FFmpeg executable, avoiding PyAV API differences.
    import numpy as np
    from .video import binary
    # Match the prepared video presentation timeline, including nonzero stream PTS.
    # Decode whole main clip once; partial retry slices PCM using the same timeline.
    audio=subprocess.run([binary("ffmpeg"),"-hide_banner","-v","error","-nostdin","-threads",ffmpeg_threads(),"-i",str(video.resolve()),
                          "-map","0:a:0","-vn","-af","aresample=async=1:first_pts=0:osr=16000",
                          "-ac","1","-ar","16000","-f","f32le","pipe:1"],
                         capture_output=True,**process_options())
    if audio.returncode:
        raise RuntimeError("Ekstraksi audio gagal: "+audio.stderr.decode(errors="replace")[-1000:])
    samples=np.frombuffer(audio.stdout,dtype="<f4")
    del audio
    if not len(samples) or not np.isfinite(samples).all():
        raise RuntimeError("Audio kosong atau tidak valid setelah preprocessing.")
    duration=len(samples)/16000
    low=max(0.,float(start or 0)); high=min(duration,float(end) if end is not None else duration)
    if high<=low:raise ValueError("Range audio kosong.")
    # Gentle, ASR-only gain on quiet recording; no spectral deletion or final audio change.
    # Use peak/RMS sample to avoid large allocations; preserve pauses and timing.
    probe=samples[::16]
    rms=float(np.sqrt(np.mean(probe*probe))); peak=float(np.max(np.abs(probe)))
    gain=min(3.,.95/max(peak,.01),.06/max(rms,.006)) if .001<rms<.035 else 1.
    if gain>1.05:samples=np.clip(samples*gain,-1,1)
    # FFmpeg must exit before native model initialization (no overlapping workspaces).
    from faster_whisper import WhisperModel
    progress(.04,"Memuat Faster Whisper CPU INT8")
    model=WhisperModel(str(model_path),device="cpu",compute_type="int8",
                      cpu_threads=profile().whisper_threads,num_workers=1,local_files_only=True)
    progress(.05,"Transkripsi Bahasa Indonesia")
    small_id=model_path.name=="ct2-int8" and model_path.parent.name=="faster-whisper-small-id"
    decoding={"beam_size":1,"temperature":0.0} if small_id else {"beam_size":5,"temperature":0.0}

    def infer(a,b,retry=False):
        # Use the prepared-audio coordinate system; no VAD removal/time compression.
        pos=round(a*16000); stop=round(b*16000); offset=pos/16000
        region=samples[pos:stop]
        kwargs=dict(decoding)
        if small_id:kwargs["max_new_tokens"]=min(256 if hotwords.strip() else 320,max(64,math.ceil(min(30,len(region)/16000)*14)+24))
        if retry and not small_id:kwargs["beam_size"]=3
        segments,info=model.transcribe(region,language="id",task="transcribe",word_timestamps=True,
            vad_filter=False,condition_on_previous_text=False,
            hotwords=hotwords.strip() or None,**kwargs)
        cues=[]
        for seg in segments:
            before=len(cues)
            raw=[]
            for w in seg.words or []:
                if w.word.strip() and w.start is not None and w.end is not None:
                    raw.append({"text":normalize_word(w.word.strip()),"start":offset+w.start,
                                "end":offset+w.end,"probability":getattr(w,"probability",None)})
            words=anchors_in(raw,a,b)
            text=" ".join(normalize_word(t) for t in seg.text.split())
            # If Whisper only partially aligned a segment, retain all recognized text
            # rather than silently losing it. Such cues explicitly have estimated timing.
            actual_text=" ".join(w["text"] for w in words)
            sa=max(a,offset+seg.start,cues[-1]["end"] if cues else a)
            sb=min(b,offset+seg.end)
            if words and actual_text==text and words[0]["start"]>=sa-.03:
                groups=segment_words(words)
                if cues and groups[0]["start"]<cues[-1]["end"]:
                    groups=[]
                if groups:cues.extend(groups)
                elif text and sb>sa:cues.append({"start":round(sa,3),"end":round(sb,3),"text":text,"words":anchors_in(words,sa,sb)})
            elif text and sb>sa:
                cues.append({"start":round(sa,3),"end":round(sb,3),"text":text,"words":anchors_in(words,sa,sb)})
            for c in cues[before:]:
                c["_decoder_evidence"]=decoder_evidence(seg)
            if not retry:
                progress(min(.82,max(.04,.82*(offset+seg.end-a)/max(b-a,.1))),"Transkripsi Bahasa Indonesia")
        return cues

    if start is not None or end is not None:
        # Give the recognizer acoustic context across cue boundaries, but never
        # replace adjacent subtitle text. Select only actual words in the target.
        padded=infer(max(0,low-.25),min(duration,high+.25))
        cues=[]; uncertain_boundary=False
        for c in padded:
            if c["start"]>=low and c["end"]<=high:
                cues.append(c);continue
            if c["text"].split()!=[w["text"] for w in c.get("words",[])] or any(w.get("estimated") for w in c.get("words",[])):
                if c["end"]>low and c["start"]<high:uncertain_boundary=True
                continue
            kept=[w for w in c.get("words",[]) if low<=(w["start"]+w["end"])/2<high]
            for w in kept:
                w["start"]=max(low,w["start"]);w["end"]=min(high,w["end"])
            cleaned=clean_words(kept,high)
            if cleaned:
                cues.extend({**g,"_decoder_evidence":c["_decoder_evidence"]} for g in segment_words(cleaned))
        if not cues or uncertain_boundary:cues=infer(low,high)
    else:cues=infer(low,high)
    # Run the existing local VAD once on the same PCM, including context
    # for a partial retry. Do not shorten the video, or feed compressed time
    # coordinates into Whisper. Use VAD for both validation and gap recovery.
    progress(.83,"Memvalidasi ucapan dan subtitle")
    acoustic=None
    removed=trimmed=0
    try:
        from faster_whisper.vad import VadOptions,get_speech_timestamps
        opts=VadOptions(threshold=.35,min_speech_duration_ms=180,min_silence_duration_ms=220,speech_pad_ms=100)
        pos=round(max(0,low-.4)*16000); stop=round(min(duration,high+.4)*16000)
        offset=pos/16000
        region=samples[pos:stop]
        speech=[(offset+x["start"]/16000,offset+x["end"]/16000) for x in
                get_speech_timestamps(region,vad_options=opts,sampling_rate=16000)]
        evidence=SpeechEvidence(samples,speech,offset,stop/16000)
        cues,removed,trimmed=validate_speech(cues,evidence)
        acoustic=evidence
    except Exception:
        # Fail open: uncertain or unavailable VAD must not destroy an
        # otherwise usable transcript (or trigger unbounded inference).
        import logging
        logging.getLogger("aas.transcription").warning("Speech validation unavailable",exc_info=True)
        progress(.85,"Validasi ucapan tidak tersedia; subtitle dipertahankan")
    if recover and acoustic is not None:
        progress(.86,"Memeriksa ucapan yang belum memiliki subtitle")
        try:
            gaps=uncovered_speech([(max(low,a),min(high,b)) for a,b in speech if a<high and b>low],cues,high)
            # Retain the current bounded recovery policy. A recovered cue also
            # goes through validation, using the very same acoustic evidence.
            for a,b in gaps[:8]:
                if b-a>20: b=a+20
                recovered,drop,trim=validate_speech(infer(a,b,retry=True),acoustic)
                removed+=drop;trimmed+=trim
                for c in recovered:
                    if c["start"]>=a-.001 and c["end"]<=b+.001 and not any(c["start"]<x["end"] and c["end"]>x["start"] for x in cues):
                        probs=[w.get("probability",0) for w in c.get("words",[])]
                        if probs and sum(probs)/len(probs)>=.55:cues.append(c)
        except Exception:
            import logging
            logging.getLogger("aas.transcription").warning("Speech-gap recovery unavailable",exc_info=True)
    if acoustic is not None:
        progress(.97,f"Validasi subtitle: {removed} cue dan {trimmed} kata tanpa dukungan ucapan disaring")
    for c in cues:
        c.pop("_decoder_evidence",None)
        c["words"]=repair_words(c["start"],c["end"],c["text"],c.get("words") or [],
                                estimate_all=True,speech=speech if acoustic is not None else None)
    cues.sort(key=lambda c:c["start"])
    progress(1,"Transkripsi selesai")
    return cues

def write_json(path: Path, data) -> None:
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(path)
