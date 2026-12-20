"""Deterministic local media pipeline. No shell invocation or remote inputs."""
from __future__ import annotations
import json, math, os, re, shutil, subprocess
from pathlib import Path
from typing import Callable
from contextvars import ContextVar

# Per editing worker: optional maximum writable bytes for each FFmpeg output.
WRITE_BUDGET=ContextVar("ffmpeg_write_budget",default=None)

Progress = Callable[[float, str], None]
THREADS = os.environ.get("AAS_FFMPEG_THREADS", "4")

def binary(name: str) -> str:
    configured = os.environ.get(name.upper() + "_PATH")
    result = shutil.which(configured or name)
    if not result:
        raise RuntimeError(f"{name} tidak ditemukan. Instal FFmpeg full build dan tambahkan ke PATH.")
    return result

def probe(path: Path) -> dict:
    p = subprocess.run([binary("ffprobe"), "-v", "error", "-show_format",
                        "-show_streams", "-of", "json", str(path.resolve())],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError("Video tidak dapat dibaca: " + p.stderr[-1000:])
    return json.loads(p.stdout)

def duration(path: Path) -> float:
    value = float(probe(path)["format"]["duration"])
    if not math.isfinite(value) or value <= 0:
        raise RuntimeError("Durasi media tidak valid.")
    return value

def run_ffmpeg(args: list[str], cwd: Path, seconds: float, progress: Progress | None = None,
               label: str = "FFmpeg") -> None:
    cwd.mkdir(parents=True, exist_ok=True)
    log = cwd / "ffmpeg.log"
    budget=WRITE_BUDGET.get()
    cap=None
    if budget is not None:
        # Leave room for mux trailer/faststart and never publish a truncated
        # success if FFmpeg stops early because of -fs.
        cap=budget()-8*1024**2
        if cap<=0:raise RuntimeError("Storage tidak cukup untuk FFmpeg.")
        args=[*args[:-1],"-fs",str(cap),args[-1]]
    cmd = [binary("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-loglevel", "warning",
           "-filter_threads", THREADS, "-filter_complex_threads", THREADS,
           "-progress", "pipe:1", "-nostats", *args]
    with log.open("w", encoding="utf-8") as err:
        with subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=err,
                              text=True, encoding="utf-8", errors="replace") as proc:
            assert proc.stdout
            for line in proc.stdout:
                if progress and line.startswith("out_time_us="):
                    try:
                        progress(min(0.99, max(0, int(line.split("=")[1]) / 1e6 / max(seconds, .1))), label)
                    except ValueError:
                        pass
                    except BaseException:
                        proc.kill();proc.wait();raise
            code = proc.wait()
    if code:
        raise RuntimeError(f"{label} gagal (FFmpeg {code}): {log.read_text(encoding='utf-8', errors='replace')[-3500:]}")
    if cap is not None:
        output=cwd/args[-1]
        if output.is_file() and (output.stat().st_size>=cap or duration(output)<seconds-max(.2,2/30)):
            raise RuntimeError("Storage limit tercapai; hasil FFmpeg tidak lengkap.")
    if progress:
        progress(1, label)

def keep_intervals(total: float, silences: list[tuple[float, float]], padding: float = .12) -> list[tuple[float,float]]:
    cursor, keep = 0.0, []
    for start, end in sorted(silences):
        a, b = max(0., start + padding), min(total, end - padding)
        if start <= .01:
            a = 0.
        if end >= total - .05:
            b = total
        if b <= a or b <= cursor:
            continue
        if a > cursor + .04:
            keep.append((cursor, a))
        cursor = max(cursor, b)
    if total > cursor + .04:
        keep.append((cursor, total))
    return keep or [(0., total)]  # wholly silent: preserve video rather than produce an empty file

def detect_silences(path: Path, total: float, threshold: int, minimum: float, *, smart: bool=False) -> list[tuple[float,float]]:
    p = subprocess.run([binary("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path.resolve()),
                        "-vn", "-af", ("aresample=async=1:first_pts=0," if smart else "")+f"silencedetect=noise={threshold}dB:d={minimum}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError("Deteksi silence gagal: " + p.stderr[-1000:])
    current, result = None, []
    for match in re.finditer(r"silence_(start|end):\s*(-?[\d.]+)", p.stderr):
        typ, value = match.group(1), float(match.group(2))
        if typ == "start":
            current = max(0, value)
        elif current is not None:
            result.append((current, min(total, value)))
            current = None
    if current is not None:
        result.append((current, total))
    return result

def encode_video(preset: str = "veryfast") -> list[str]:
    return ["-c:v","libx264","-threads",THREADS,"-preset",preset,"-crf","20",
            "-pix_fmt","yuv420p","-r","30","-c:a","aac","-b:a","160k","-ar","48000",
            "-ac","2","-movflags","+faststart"]

def prepare(original: Path, folder: Path, settings: dict, progress: Progress) -> Path:
    meta = probe(original)
    if not any(s["codec_type"] == "video" for s in meta["streams"]):
        raise ValueError("File harus berisi video.")
    if not any(s["codec_type"] == "audio" for s in meta["streams"]):
        raise ValueError("Video tidak memiliki audio narasi.")
    total = duration(original)
    progress(.03, "Menganalisis ritme ucapan" if settings.get("cut_mode") in {"natural","dynamic"} else "Memeriksa audio")
    from .smart_cut import choose_intervals
    intervals, cut_info = choose_intervals(original, total, settings)
    clip_seconds = sum(b-a for a,b in intervals)
    if clip_seconds < .1:
        raise ValueError("Video terlalu pendek.")
    work = folder / "work"
    work.mkdir(exist_ok=True)
    filters = []
    if settings["unmirror"]:
        filters.append("hflip")
    filters += ["scale=1080:1920:force_original_aspect_ratio=increase:force_divisible_by=2",
                "crop=1080:1920", "setsar=1", "fps=30"]
    if settings["warm_grade"]:
        filters += ["eq=contrast=1.035:saturation=1.05:brightness=0.005", "colorbalance=rm=0.045:gm=0.008:bm=-0.035"]
    done = 0.0
    names = []
    for i, (start,end) in enumerate(intervals):
        length = end-start
        name = f"clip_{i:05d}.mp4"
        run_ffmpeg(["-ss",f"{start:.6f}","-i",str(original.resolve()),"-t",f"{length:.6f}",
                    "-map","0:v:0","-map","0:a:0","-vf",",".join(filters),
                    *encode_video(),name], work,length,
                   lambda p,_: progress(.07+.77*(done+length*p)/clip_seconds,
                                        f"Memproses potongan {i+1}/{len(intervals)}"),"Preprocessing")
        names.append(name)
        done += length
    (work/"concat.txt").write_text("".join("file '"+name+"'\n" for name in names),encoding="utf-8")
    run_ffmpeg(["-f","concat","-safe","1","-i","concat.txt","-c","copy","joined.mp4"],
               work,clip_seconds,lambda _,msg:progress(.85,msg),label="Menggabungkan video")
    joined = work/"joined.mp4"
    actual = duration(joined)
    tmp = folder/"prepared.tmp.mp4"
    args = ["-i",str(joined.resolve()),"-map","0:v:0","-map","0:a:0","-c:v","copy"]
    if settings["normalize_audio"]:
        args += ["-af","loudnorm=I=-16:TP=-1.5:LRA=11","-c:a","aac","-b:a","160k","-ar","48000","-ac","2"]
    else:
        args += ["-c:a","copy"]
    run_ffmpeg([*args,"-movflags","+faststart",str(tmp.resolve())],work,actual,
               lambda p,_: progress(.85+.15*p,"Normalisasi audio"),"Normalisasi audio")
    tmp.replace(folder/"prepared.mp4")
    (folder/"cut_map.json").write_text(json.dumps({"original_duration":total,
        "prepared_duration":duration(folder/"prepared.mp4"),"kept_intervals":intervals,
        **cut_info, "cut_count":max(0,len(intervals)-1),
        "removed_seconds":max(0,total-clip_seconds)},indent=2),encoding="utf-8")
    shutil.rmtree(work)
    return folder/"prepared.mp4"
