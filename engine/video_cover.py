"""Shared cover compositor. Timing uses 30 fps and never removes narration."""
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field

class VideoCover(BaseModel):
    enabled: bool = False
    type: Literal["static", "motion", "overlay"] = "overlay"
    duration: Literal[0.5, 1.0, 1.5, 2.0, 2.5, 3.0] = 1.5
    transition: Literal["cut", "fade"] = "cut"

def config(settings):
    return VideoCover.model_validate(settings.get("video_cover") or {})

def added_seconds(settings):
    c = config(settings)
    return float(c.duration) if c.enabled and c.type != "overlay" else 0.

def render_layer(root, video, settings, model, target):
    """Overlay uses the same saved typography, not the still source image."""
    from . import thumbnail_studio as modern, smart_thumbnail as legacy
    if settings.get("thumbnail_studio"):
        d = modern.StudioDesign.model_validate(settings["thumbnail_studio"])
        im = modern.render(root, video, d, model, overlay_only=True)
    elif settings.get("smart_thumbnail"):
        d = legacy.Design.model_validate(settings["smart_thumbnail"])
        im = legacy.render(legacy.source_image(root, video, d), d, root, model, overlay_only=True)
    else:
        raise ValueError("Simpan desain Cover Studio sebelum menggunakan Video Cover.")
    im.save(target, "PNG")

def append_graph(args, graph, video, audio, settings, total, image, input_index, width=1080, height=1920, fade_source=None):
    """Append a finite 30fps cover stream. Prefix audio has silence; overlay audio is unchanged.

    Fade on prefixes dissolves to the frozen first frame of the main video,
    then actual playback starts at the original first frame.
    """
    c = config(settings)
    if not c.enabled:
        return video, audio, total
    if image is None or not Path(image).is_file():
        raise ValueError("Video Cover aktif tetapi desain cover gagal dibuat.")
    d = min(float(c.duration), total) if c.type == "overlay" else float(c.duration)
    n = max(1, round(d*30))
    d = n/30
    args.extend(["-loop","1","-framerate","30","-i",str(Path(image).resolve())])
    layer = f"[{input_index}:v]scale={width}:{height},setsar=1"
    if c.type == "motion":
        layer += f",zoompan=z='1+0.06*min(on/{max(1,n-1)},1)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30"
    layer += f",format=rgba,trim=end_frame={n},setpts=N/(30*TB)"
    if c.transition == "fade":
        fade = min(.3,d)
        layer += f",fade=t=out:st={d-fade:.6f}:d={fade:.6f}:alpha=1"
    graph.append(layer+"[cover_layer]")
    if c.type == "overlay":
        graph.append(video+"[cover_layer]overlay=eof_action=pass:repeatlast=0:format=auto,format=yuv420p[cover_v]")
        return "[cover_v]", audio, total
    # Generate the dissolve against the first fully treated frame, not black.
    if c.transition == "fade":
        if fade_source:
            graph += [video+"null[cover_main]",fade_source+"null[cover_first]"]
        else:
            graph += [video+"split=2[cover_main][cover_first]"]
        graph += [f"[cover_first]trim=end_frame=1,loop=loop={n-1}:size=1:start=0,setpts=N/(30*TB),format=yuv420p[cover_bg]",
                  "[cover_bg][cover_layer]overlay=shortest=1:format=auto,format=yuv420p[cover_intro]"]
    else:
        graph += ["[cover_layer]format=yuv420p[cover_intro]",video+"null[cover_main]"]
    graph += ["[cover_intro][cover_main]concat=n=2:v=1:a=0,setpts=N/(30*TB)[cover_v]",
              audio+f"adelay={n*1600}S:all=1[cover_a]"]
    return "[cover_v]", "[cover_a]", total+d

def output_captions(captions, settings):
    import copy
    from .opening_hook import shift_item
    offset = added_seconds(settings)
    return [shift_item(c,offset) for c in captions] if offset else copy.deepcopy(captions)
