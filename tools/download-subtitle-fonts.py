"""Optional developer recovery: fetch official fonts using pinned source hashes.
Normal patch install copies the verified fonts, works entirely offline.
Variable sources require fontTools only during recovery/build, not Studio runtime.
"""
import hashlib,json,os,tempfile,urllib.request
from pathlib import Path
from PIL import ImageFont
ROOT=Path(__file__).resolve().parents[1]
SOURCES=json.loads((Path(__file__).with_name("subtitle-font-sources.json")).read_text())
DEST=ROOT/"engine/subtitle_fonts"
def main():
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        outputs=[]
        for name,rec in SOURCES.items():
            stem=name.split(".")[0]
            names=rec.get("outputs",[stem+"_400Regular.ttf",stem+"_700Bold.ttf"] if name.endswith(".variable.ttf") else [name])
            if all((DEST/n).is_file() for n in names):
                print("Already installed:",", ".join(names));continue
            p=tmp/name
            with urllib.request.urlopen(rec["url"],timeout=45) as r:
                data=r.read(20*1024*1024)
            if hashlib.sha256(data).hexdigest()!=rec["sha256"]:
                raise RuntimeError("Upstream font checksum changed; do not install: "+name)
            p.write_bytes(data)
            if name.endswith(".variable.ttf"):
                for weight,n in zip(rec.get("weights",(400,700)),names):
                    f=TTFont(p);axes={a.axisTag:a.defaultValue for a in f["fvar"].axes};axes["wght"]=weight
                    instantiateVariableFont(f,axes,inplace=True,updateFontNames=True).save(tmp/n)
            for n in names:
                ImageFont.truetype(str(tmp/n),24)
                outputs.append(n)
        DEST.mkdir(parents=True,exist_ok=True)
        for n in outputs:
            if not (DEST/n).exists():
                dest=DEST/(n+".tmp");dest.write_bytes((tmp/n).read_bytes());os.replace(dest,DEST/n)
        print("Fonts ready:",len(outputs),"new files. Keep the bundled OFL licenses.")
if __name__=="__main__":main()
