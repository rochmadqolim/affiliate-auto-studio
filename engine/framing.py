"""Manual Affiliate framing, without additional encoding or timeline changes."""
from __future__ import annotations
import math
from pydantic import BaseModel, Field

class Framing(BaseModel):
    scale: int = Field(default=100, ge=100, le=150)
    x: float = Field(default=0, ge=-25, le=25, allow_inf_nan=False)
    y: float = Field(default=0, ge=-25, le=25, allow_inf_nan=False)

def normalize(value=None) -> Framing:
    f=Framing.model_validate(value or {})
    limit=(f.scale-100)/2
    return Framing(scale=f.scale,x=max(-limit,min(limit,f.x)),y=max(-limit,min(limit,f.y)))

def config(settings) -> Framing:
    from .sharing import is_sharing
    return normalize(None if is_sharing(settings) else settings.get("framing"))

def geometry(f:Framing, width=1080, height=1920):
    # Integer 9:16 multiples, even dimensions for yuv420p. At preview sizes
    # use the exact same 1080-grid proportion, rounding only output pixels.
    units=math.ceil(f.scale*60/100)
    scale=units/60
    w,h=round(width*scale/2)*2,round(height*scale/2)*2
    def crop(size,canvas,offset):
        return max(0,min(size-canvas,round(((size-canvas)/2-offset*canvas/100)/2)*2))
    return w,h,crop(w,width,f.x),crop(h,height,f.y)

def filters(settings,width=1080,height=1920):
    f=config(settings)
    if f.scale==100:return []
    w,h,x,y=geometry(f,width,height)
    return [f"scale={w}:{h}:flags=bilinear",f"crop={width}:{height}:{x}:{y}","setsar=1"]

def relative_boxes(boxes,settings):
    f=config(settings);w,h,x,y=geometry(f)
    return [((a*w-x)/1080,(b*h-y)/1920,c*w/1080,d*h/1920) for a,b,c,d in boxes]

def limit_zoom(events,settings):
    f=config(settings)
    if f.scale==100:return events
    w,h,_,_=geometry(f)
    max_extra=max(0,1620/w-1)
    return [{**e,"zoom":min(max_extra,e["zoom"])} for e in events]
