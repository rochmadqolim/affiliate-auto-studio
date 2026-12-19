"""Small, deterministic RGB treatments. Final video only; no mutation of prepared media."""
from __future__ import annotations

from typing import Literal

ColorTreatment=Literal["natural","warm","vibrant"]
# CSS filter semantics: saturate, sepia and contrast, in that order.
PROFILES={
    "natural": (1.,0.,1.),
    "warm": (1.045,.085,1.025),
    "vibrant": (1.14,0.,1.035),
}

def state(settings: dict) -> dict:
    requested=settings.get("color_treatment","natural")
    if requested not in PROFILES:
        requested="natural"
    # Older footage was graded irreversibly during preprocessing. Never grade
    # it a second time or present it as neutral/undoable.
    baked=bool(settings.get("warm_grade",False))
    return {"requested":requested,"effective":"natural" if baked else requested,
            "prepared_color":"legacy_warm" if baked else "natural","locked":baked}

def _matrix(saturation:float,sepia:float):
    # Same coefficients as CSS saturate() and sepia() (sRGB).
    s=saturation
    sat=((.213+.787*s,.715-.715*s,.072-.072*s),
         (.213-.213*s,.715+.285*s,.072-.072*s),
         (.213-.213*s,.715-.715*s,.072+.928*s))
    full=((.393,.769,.189),(.349,.686,.168),(.272,.534,.131))
    sep=tuple(tuple((1.-sepia)*(i==j)+sepia*full[i][j] for j in range(3)) for i in range(3))
    return tuple(tuple(sum(sep[i][k]*sat[k][j] for k in range(3)) for j in range(3)) for i in range(3))

def video_filters(settings: dict) -> list[str]:
    mode=state(settings)["effective"]
    if mode=="natural":
        return []
    saturation,sepia,contrast=PROFILES[mode]
    matrix=_matrix(saturation,sepia)
    channels="rgb"
    coefficients=":".join(f"{channels[i]}{channels[j]}={matrix[i][j]:.8f}" for i in range(3) for j in range(3))
    expr=f"'clip((val-maxval/2)*{contrast:.6f}+maxval/2,0,maxval)'"
    # RGB matrix then mild contrast; return to yuv420p before ASS captions.
    return ["format=rgb24","colorchannelmixer="+coefficients,
            "lutrgb="+":".join(f"{c}={expr}" for c in channels),"format=yuv420p"]
