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
def fonts_dir():
    return Path(os.environ.get("AAS_DATA_DIR",str(Path(__file__).resolve().parents[1])))/"fonts"

def custom_fonts():
    result=[]
    for path in sorted(fonts_dir().glob("*")):
        if path.suffix.lower() not in {".ttf",".otf"} or path.is_symlink():continue
        try:
            name=ImageFont.truetype(str(path),24).getname()[0]
            if name and len(name)<=100 and not any(c in name for c in ",{}\\") and not any(ord(c)<32 for c in name):
                result.append({"family":name,"file":path.name})
        except OSError:pass
    # Editorial font originals live alongside the existing offline subtitle
    # fonts. Only normal faces are exposed to the legacy picker.
    root=Path(__file__).resolve().parent/"subtitle_fonts"/"editorial"
    for path in sorted(root.glob("*-normal.ttf")):
        try:
            name=ImageFont.truetype(str(path),24).getname()[0]
            if name not in {f["family"] for f in result}:result.insert(0,{"family":name,"file":path.name})
        except OSError:pass
    return result

def shared_font_path(name):
    local=fonts_dir()/name
    if local.is_file() and not local.is_symlink():return local
    return Path(__file__).resolve().parent/"subtitle_fonts"/"editorial"/name

@lru_cache(maxsize=64)
def font_path(family,weight,italic):
    for item in custom_fonts():
        if item["family"]==family:return str(shared_font_path(item["file"]))
    if family not in FILES:raise RuntimeError("Font tidak terdaftar: "+family)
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
