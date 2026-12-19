"""Explicit, one-time setup. No network calls during studio startup/render."""
import hashlib,os,subprocess,sys,urllib.request,shutil
from pathlib import Path
root=Path(os.getenv("AAS_MODELS_DIR",str(Path(os.getenv("AAS_DATA_DIR",str(Path(__file__).resolve().parents[1])))/"models")))/"smart-thumbnail"
root.mkdir(parents=True,exist_ok=True)
def fetch(url,path,expected=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    def valid(p):
        return p.is_file() and p.stat().st_size>100000 and (not expected or hashlib.md5(p.read_bytes()).hexdigest()==expected)
    if valid(path):print("Ready:",path);return
    temp=path.with_suffix(".download")
    try:
        with urllib.request.urlopen(url,timeout=90) as src,temp.open("wb") as dst:
            shutil.copyfileobj(src,dst)
        if not valid(temp):raise RuntimeError("Download/checksum invalid: "+str(path))
        temp.replace(path)
    finally:temp.unlink(missing_ok=True)
    print("Downloaded:",path)
def main():
    subprocess.run([sys.executable,"-m","pip","install","onnxruntime"],check=True)
    fetch("https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx",root/"u2net.onnx","60024c5c889badc19c04ad937298a77b")
    for lang in ("eng","ind"):
        fetch("https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/"+lang+".traineddata",root/"tessdata"/(lang+".traineddata"))
    import onnxruntime as ort
    session=ort.InferenceSession(str(root/"u2net.onnx"),providers=["CPUExecutionProvider"])
    print("U2-Net loaded:",session.get_inputs()[0].shape)
    exe=os.getenv("AAS_TESSERACT","tesseract")
    if not shutil.which(exe):
        print("Tesseract executable not found. Install Tesseract 5 for Windows, add to PATH or set AAS_TESSERACT; restart Studio.")
        return 1
    subprocess.run([exe,"--tessdata-dir",str(root/"tessdata"),"--list-langs"],check=True)
    print("Smart Thumbnail model setup complete")
    return 0
if __name__=="__main__":
    try:sys.exit(main())
    except Exception as exc:print("SETUP FAILED:",exc);sys.exit(1)
