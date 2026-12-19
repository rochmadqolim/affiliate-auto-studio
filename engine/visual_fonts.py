"""System font mapping for Windows and development on Linux. No bundled fonts."""
import os, subprocess
from pathlib import Path
from functools import lru_cache
from PIL import ImageFont

FILES={"Arial":("arial.ttf","arialbd.ttf","ariali.ttf","arialbi.ttf"),
       "Georgia":("georgia.ttf","georgiab.ttf","georgiai.ttf","georgiaz.ttf"),
       "Times New Roman":("times.ttf","timesbd.ttf","timesi.ttf","timesbi.ttf"),
       "Segoe UI":("segoeui.ttf","segoeuib.ttf","segoeuii.ttf","segoeuiz.ttf"),
       "Verdana":("verdana.ttf","verdanab.ttf","verdanai.ttf","verdanaz.ttf"),
       "Impact":("impact.ttf",)*4,
       "Trebuchet MS":("trebuc.ttf","trebucbd.ttf","trebucit.ttf","trebucbi.ttf")}
@lru_cache(maxsize=64)
def font_path(family,weight,italic):
    index=(1 if weight=="bold" else 0)+(2 if italic else 0)
    if os.name=="nt":
        root=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts"
        for name in (FILES[family][index],FILES["Arial"][index], "arial.ttf"):
            if (root/name).exists(): return str(root/name)
    else:
        style=("Bold" if weight=="bold" else "Regular")+(" Italic" if italic else "")
        try:
            path=subprocess.check_output(["fc-match","-f","%{file}",family+":style="+style],text=True,timeout=5)
            if Path(path).is_file(): return path
        except (OSError,subprocess.SubprocessError): pass
    raise RuntimeError("Font sistem tidak ditemukan: "+family)

@lru_cache(maxsize=256)
def font(family,weight,italic,size):
    return ImageFont.truetype(font_path(family,weight,italic),size)
