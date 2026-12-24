"""Conservative local silence cutting, gated by speech detection.

The original input is never changed. Only gaps with both low audio level and
no detected speech qualify. VAD failure or no detected speech preserves the input.
"""
from __future__ import annotations

import logging
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path

LOG = logging.getLogger("aas.smart_cut")
MAX_ANALYSIS_SECONDS = 20 * 60

@dataclass(frozen=True)
class CutProfile:
    quiet_db: int
    min_quiet: float
    padding: float

PROFILES = {
    "natural": CutProfile(-40, .90, .26),
    "dynamic": CutProfile(-36, .60, .16),
}


def merge_intervals(items, total: float) -> list[tuple[float, float]]:
    """Normalize valid intervals; never let malformed VAD output authorize cuts."""
    merged = []
    for a, b in sorted(items):
        a, b = float(a), float(b)
        if not (math.isfinite(a) and math.isfinite(b)) or b < a:
            raise ValueError("Invalid detection interval")
        a, b = max(0., a), min(total, b)
        if a >= b:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def plan_cuts(total: float, speech, quiet, mode: str):
    """Return kept intervals and outcome; preserve all audible or protected material."""
    if mode == "off":
        return [(0., total)], "disabled"
    p = PROFILES[mode]
    speech = merge_intervals(speech, total)
    quiet = merge_intervals(quiet, total)
    if not speech:
        return [(0., total)], "no_speech"
    gaps, prev = [], 0.
    for a, b in speech:
        if a > prev:
            gaps.append((prev, a))
        prev = max(prev, b)
    if prev < total:
        gaps.append((prev, total))
    cuts = []
    q_index = 0
    for a, b in gaps:
        # Preserve breathing room next to speech and at the start/end of video.
        candidates = []
        while q_index < len(quiet) and quiet[q_index][1] <= a:
            q_index += 1
        for i in range(q_index, len(quiet)):
            c, d = quiet[i]
            if c >= b:
                break
            start, end = max(a, c), min(b, d)
            if end-start + 1e-9 >= p.min_quiet:
                candidates.append((start+p.padding, end-p.padding))
        if candidates:
            # A single cut per gap avoids rapid jump cuts around background noise.
            start, end = max(candidates, key=lambda v: v[1]-v[0])
            if end-start >= .18:
                # Cut boundaries snap inward to output frame grid (30 fps).
                start, end = math.ceil(start*30)/30, math.floor(end*30)/30
                if end-start >= .16:
                    cuts.append((start, end))
    # Sparse speech may be an important product demo. Err on the side of keeping it.
    removed = sum(b-a for a,b in cuts)
    if removed > total*.65 or len(cuts)>150:
        return [(0., total)], "safety_limit"
    kept, prev = [], 0.
    for a,b in cuts:
        if a>prev:
            kept.append((prev,a))
        prev=b
    if prev<total:
        kept.append((prev,total))
    return kept or [(0.,total)], "applied" if cuts else "no_safe_gaps"


def detect_speech(path: Path, total: float) -> list[tuple[float,float]]:
    from .resources import guard
    from .worker_client import run_worker
    guard("thumbnail")
    return [tuple(x) for x in run_worker({"task":"vad","video":str(path.resolve()),"duration":total})]

def _detect_speech_local(path: Path, total: float) -> list[tuple[float,float]]:
    # The pinned faster-whisper distribution already bundles the local VAD model.
    import numpy as np
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    from .video import binary
    from .resources import process_options
    audio = subprocess.run([binary("ffmpeg"), "-hide_banner", "-loglevel", "error",
        "-nostdin","-i",str(path.resolve()),"-map","0:a:0","-vn",
        "-af","aresample=async=1:first_pts=0", "-ac","1", "-ar","16000",
        "-f","f32le","pipe:1"], capture_output=True, check=True, timeout=180,**process_options())
    samples=np.frombuffer(audio.stdout,dtype="<f4")
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError("Invalid audio samples")
    # A large timeline discrepancy is unsafe, e.g. an audio stream shorter
    # than the video; don't trim based on incomplete audio.
    if abs(len(samples)/16000-total) > .30:
        raise ValueError("Audio/video timeline mismatch")
    options=VadOptions(threshold=.28, min_speech_duration_ms=0,
                       min_silence_duration_ms=200, speech_pad_ms=220)
    result=get_speech_timestamps(samples, vad_options=options, sampling_rate=16000)
    return [(x["start"]/16000,x["end"]/16000) for x in result]


def choose_intervals(path: Path, total: float, settings: dict):
    from .video import detect_silences, keep_intervals
    mode=settings.get("cut_mode")
    if mode is None:
        # Pre-v0.3.2 projects / API requests retain their exact original settings.
        silences=detect_silences(path,total,settings["silence_db"],settings["silence_min"]) if settings["remove_silence"] else []
        return keep_intervals(total,silences), {"mode":"legacy", "outcome":"legacy"}
    if mode=="off":
        return [(0.,total)], {"mode":mode, "outcome":"disabled"}
    if total>MAX_ANALYSIS_SECONDS:
        return [(0.,total)], {"mode":mode, "outcome":"safety_limit"}
    p=PROFILES[mode]
    try:
        quiet=detect_silences(path,total,p.quiet_db,p.min_quiet, smart=True)
        if not quiet:
            return [(0.,total)], {"mode":mode, "outcome":"no_safe_gaps"}
        speech=detect_speech(path,total)
        kept,outcome=plan_cuts(total,speech,quiet,mode)
        return kept, {"mode":mode,"outcome":outcome}
    except Exception:
        LOG.warning("Smart Cut analysis unavailable; preserving full duration",exc_info=True)
        return [(0.,total)], {"mode":mode,"outcome":"analysis_unavailable"}
