"""Install from a separate extracted folder; only manifest payload paths are replaced."""
import argparse, hashlib, json, os, re, shutil, socket, sqlite3, subprocess, sys, tempfile
from datetime import datetime
from pathlib import Path

HERE=Path(__file__).resolve().parent
PAYLOAD=HERE/"payload"
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def copy_atomic(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    temp=dst.with_name(dst.name+".aas-patch-tmp")
    try:
        shutil.copy2(src,temp);os.replace(temp,dst)
    finally:
        if temp.exists():temp.unlink()
def ensure_stopped():
    with socket.socket() as s:
        s.settimeout(.5)
        if s.connect_ex(("127.0.0.1",8765))==0:
            raise RuntimeError("Hentikan server dengan Ctrl+C sebelum update (port 8765 masih aktif).")
def rollback(target,backup,records):
    for rel,existed in reversed(list(records.items())):
        dst=target/rel
        if existed:copy_atomic(backup/"source"/rel,dst)
        elif dst.is_file():dst.unlink()
def install(target):
    target=target.resolve()
    if target==HERE or HERE.is_relative_to(target):
        raise RuntimeError("Ekstrak patch di folder terpisah, bukan di dalam instalasi.")
    ensure_stopped()
    main=target/"backend/main.py"
    if not main.is_file() or not re.search(r'version\s*=\s*["\']0\.2\.0["\']',main.read_text(encoding="utf-8")):
        raise RuntimeError("Patch ini membutuhkan instalasi v0.2.0.")
    python=target/(".venv/Scripts/python.exe" if os.name=="nt" else ".venv/bin/python")
    if not python.is_file():raise RuntimeError("Virtual environment instalasi tidak ditemukan.")
    files=json.loads((HERE/"manifest.json").read_text(encoding="utf-8"))
    for rel,digest in files.items():
        path=PAYLOAD/rel
        if not path.resolve().is_relative_to(PAYLOAD.resolve()) or not (target/rel).resolve().is_relative_to(target):raise RuntimeError("Invalid path")
        if sha(path)!=digest:raise RuntimeError("Checksum gagal: "+rel)
    subprocess.run([str(python),"-c","import PIL,numpy,fastapi,uvicorn; print('Dependencies visual OK')"],check=True,cwd=target)
    backup=target/"patch_backups"/datetime.now().strftime("v0.2.0-%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True)
    records={}
    for rel in files:
        dst=target/rel
        records[rel]=dst.is_file()
        if dst.is_file():copy_atomic(dst,backup/"source"/rel)
    # SQLite backup captures WAL state; the patch itself does not alter DB schema.
    data=Path(os.environ.get("AAS_DATA_DIR",str(target))).resolve()
    if (data/"studio.sqlite3").exists():
        with sqlite3.connect(data/"studio.sqlite3") as src,sqlite3.connect(backup/"studio.sqlite3") as dest:src.backup(dest)
    if (data/"visual_templates.json").is_file():copy_atomic(data/"visual_templates.json",backup/"visual_templates.json")
    (backup/"records.json").write_text(json.dumps(records,indent=2),encoding="utf-8")
    print("Backup:",backup,flush=True)
    try:
        ensure_stopped()
        for rel in files:copy_atomic(PAYLOAD/rel,target/rel)
        # Smoke check with isolated data; do not touch actual projects or models.
        with tempfile.TemporaryDirectory(prefix="aas-update-smoke-") as temp:
            env={**os.environ,"AAS_DATA_DIR":temp,"AAS_MODELS_DIR":str(Path(temp)/"models")}
            subprocess.run([str(python),"-c","from backend.main import app; assert app.version=='0.2.1'; print('Backend OK',app.version)"],check=True,cwd=target,env=env)
        index=(target/"frontend/dist/index.html").read_text(encoding="utf-8")
        for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"',index):
            if not (target/"frontend/dist"/asset.lstrip("/")).is_file():raise RuntimeError("Missing frontend asset "+asset)
    except Exception:
        rollback(target,backup,records)
        raise
    print("Update berhasil. Jalankan start.bat. Project, model, output, dan konfigurasi tidak diubah.")
def main():
    parser=argparse.ArgumentParser();parser.add_argument("target",nargs="?");parser.add_argument("--restore",type=Path)
    args=parser.parse_args()
    target=Path(args.target or input("Folder instalasi v0.2.0 (contoh D:\\AffiliateAutoStudio-v0.1.0): ").strip().strip('"')).resolve()
    if args.restore:
        ensure_stopped();backup=args.restore.resolve()
        if not backup.is_relative_to(target/"patch_backups"):raise RuntimeError("Pilih backup di patch_backups instalasi.")
        records=json.loads((backup/"records.json").read_text(encoding="utf-8"))
        if any(not (target/rel).resolve().is_relative_to(target) or not (backup/"source"/rel).resolve().is_relative_to(backup/"source") for rel in records):raise RuntimeError("Invalid backup path")
        rollback(target,backup,records);print("Source dipulihkan. Database dan data project tidak diubah.")
    else:install(target)
if __name__=="__main__":
    try:main()
    except Exception as exc:
        print("UPDATE GAGAL:",exc,file=sys.stderr);sys.exit(1)
