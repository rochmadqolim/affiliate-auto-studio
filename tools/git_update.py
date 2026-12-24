"""AAS Git release updater. Standard-library only; never stages private data."""
from __future__ import annotations
import argparse
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import stat
import sqlite3
import subprocess
import sys
import tempfile

if __package__:
    from . import backup_management as backups
else:
    import backup_management as backups

ROOT = Path(__file__).resolve().parents[1]
RELEASE = "release.json"
BACKUPS = Path("patch_backups/git-updates")
TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
ROOT_FILES = {
    ".gitignore", ".gitattributes", "README.md", "CHANGELOG.md", "GIT_UPDATE.md",
    "TESTING.md", "requirements.txt", "release.json", "start.bat", "setup.bat",
    "download-model.bat", "benchmark-transcription.bat", "run-tests.bat",
    "run-tests-v0.2.1.bat", "run-visual-tests.bat", "setup-sharing-face.bat",
    "setup-smart-thumbnail.bat", "update.bat", "rollback.bat",
    "LICENSE", "LICENSE.txt", "LICENSE.md", "LICENSE.rst", "COPYING", "COPYING.txt",
    "NOTICE", "NOTICE.md", "NOTICE.txt", "THIRD_PARTY_NOTICES.md",
    "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md",
}
FONT_NAMES = {
    "Inter_400Regular.ttf", "Inter_700Bold.ttf", "ChakraPetch-Bold.ttf",
    "Montserrat_400Regular.ttf", "Montserrat_700Bold.ttf", "Poppins_400Regular.ttf",
    "Poppins_700Bold.ttf", "Oswald_700Bold.ttf", "BebasNeue_400Regular.ttf",
    "Bungee-Regular.ttf", "BodoniModa-normal.ttf", "BodoniModa-italic.ttf",
    "PlayfairDisplay-normal.ttf", "PlayfairDisplay-italic.ttf",
    "CormorantGaramond-normal.ttf", "CormorantGaramond-italic.ttf", "ArchivoBlack-normal.ttf",
}
class Failure(RuntimeError): pass

def fail(message): raise Failure(message)

def run(root, *args, capture=True, timeout=300, env=None):
    p = subprocess.run(list(map(str, args)), cwd=root, stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.PIPE if capture else None, timeout=timeout, env=env)
    if p.returncode:
        detail = (p.stderr or b"").decode("utf-8", "replace").strip() if capture else ""
        fail(f"Perintah gagal ({p.returncode}): {args[0]} {args[1] if len(args)>1 else ''}\n{detail}")
    return p.stdout.decode("utf-8", "surrogateescape") if capture else ""

def git(root,*args,**kw):
    # Do not run locally configured Git hooks or recurse into submodules.
    return run(root,"git","-c","core.hooksPath="+os.devnull,"-c","submodule.recurse=false",*args,**kw)

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def version(tag):
    m=TAG.fullmatch(tag)
    if not m: fail("Tag stable tidak valid: "+tag)
    return tuple(map(int,m.groups()))

def allowed(name):
    p=PurePosixPath(name); parts=p.parts
    if not parts or p.is_absolute() or ".." in parts or "\\" in name or ":" in name: return False
    # Exact root example template is the only .env* file allowed into a release.
    if name==".env.example": return True
    low=[s.lower() for s in parts]
    if any(s in {".git",".venv","venv","node_modules","__pycache__","projects","output","models","music",
                 "logs","cache","fonts","secure_access","backups","patch_backups",".aas-git"}
           or s.startswith(".env") or s.endswith((".db",".sqlite",".sqlite3",".pem",".pfx",".key",".pyc"))
           for s in low): return False
    if len(parts)==1:
        return name in ROOT_FILES or bool(re.fullmatch(r"(README_PATCH_|TESTING_)[.\d]+\.md",name))
    top=parts[0]; ext=p.suffix.lower()
    if top in ("backend","tools"): return ext in (".py",".json",".md")
    if top=="engine":
        if len(parts)>1 and parts[1]=="subtitle_fonts":
            return p.name in FONT_NAMES or p.name.endswith("-OFL.txt") or name=="engine/subtitle_fonts/editorial/catalog.json"
        return ext in (".py",".json",".md")
    if top=="tests": return ext in (".py",".mjs",".js",".json",".md")
    if top=="frontend":
        if len(parts)==2: return p.name in {"package.json","package-lock.json","tsconfig.json","vite.config.ts","index.html"}
        if parts[1] in {"src","tests"}: return ext in (".tsx",".ts",".js",".mjs",".json",".css",".html",".md")
        if parts[1] in {"public","dist"}:
            return ext in (".html",".js",".css",".json",".jpg",".jpeg",".png",".webp",".svg",".woff",".woff2")
    if top=="motion-templates": return ext in (".md",".json")
    if top=="docs": return ext in (".md",".png",".jpg",".webp")
    return False

def checked_paths(root, ref=None):
    if ref:
        raw=git(root,"ls-tree","-r","-z",ref)
        paths=[]
        for row in raw.split("\0"):
            if not row: continue
            meta,name=row.split("\t",1)
            if not meta.startswith(("100644 blob ","100755 blob ")): fail("Symlink/submodule ditolak: "+name)
            paths.append(name)
    else:
        paths=[x for x in git(root,"ls-files","-z").split("\0") if x]
    invalid=[p for p in paths if not allowed(p)]
    if invalid: fail("File di luar scope Git AAS:\n"+"\n".join(invalid[:30]))
    if len({p.casefold() for p in paths}) != len(paths): fail("Nama file bentrok pada Windows.")
    return set(paths)

def safe_path(root,rel):
    p=root/rel
    for part in (p,*p.parents):
        if part==root: break
        reparse=False
        try: reparse=bool(getattr(part.lstat(),"st_file_attributes",0) & getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0))
        except FileNotFoundError: pass
        if part.is_symlink() or reparse or (hasattr(part,"is_junction") and part.is_junction()):
            fail("Symlink/junction ditolak: "+str(part))
    if not p.resolve().is_relative_to(root.resolve()): fail("Path tidak aman: "+rel)
    return p

def validate_collision(root, old, new):
    for rel in old | new:
        p=safe_path(root,rel)
        if rel in new-old and os.path.lexists(p):
            fail("Update akan menimpa file lokal yang tidak tercatat: "+rel)
        for parent in p.parents:
            if parent==root: break
            if parent.exists() and not parent.is_dir():
                fail("Konflik folder lokal: "+str(parent))

def clean(root):
    if git(root,"status","--porcelain","--untracked-files=no").strip():
        fail("Tracked source berubah. Periksa git status; commit perubahan dengan sadar atau pulihkan secara manual.")
    if git(root,"branch","--show-current").strip()!="main":
        fail("Update hanya pada branch main (bukan detached HEAD).")
    gitdir=Path(git(root,"rev-parse","--absolute-git-dir").strip())
    for name in ("MERGE_HEAD","CHERRY_PICK_HEAD","REVERT_HEAD","rebase-merge","rebase-apply","index.lock"):
        if (gitdir/name).exists(): fail("Operasi Git lain belum selesai: "+name)

def read_release(root,ref=None):
    raw=git(root,"show",f"{ref}:{RELEASE}") if ref else (root/RELEASE).read_text(encoding="utf-8")
    obj=json.loads(raw)
    version(obj["tag"])
    if not isinstance(obj.get("schema_epoch"),int) or obj["schema_epoch"]<1:
        fail("schema_epoch release tidak valid.")
    return obj

@contextmanager
def idle_lock(root):
    # Same lock used by backend.launch.studio_lock on Windows/Linux.
    p=safe_path(root,"secure_access/run.lock");p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("a+b") as f:
        f.seek(0)
        if not f.read(1): f.write(b"0");f.flush()
        f.seek(0)
        if os.name=="nt":
            import msvcrt
            try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError: fail("Studio masih berjalan. Hentikan dengan Ctrl+C.")
        else:
            import fcntl
            try: fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError: fail("Studio masih berjalan. Hentikan dengan Ctrl+C.")
        try:
            port=os.environ.get("AAS_PORT","8765")
            config=root/".env.aas"
            if "AAS_PORT" not in os.environ and config.is_file():
                for line in config.read_text(encoding="utf-8-sig").splitlines():
                    if line.strip().startswith("AAS_PORT="): port=line.split("=",1)[1].strip()
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
                sock.settimeout(.25)
                if sock.connect_ex(("127.0.0.1",int(port)))==0:
                    fail("Port AAS masih aktif. Tutup server sebelum update.")
            yield
        finally:
            f.seek(0)
            if os.name=="nt": msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def backup_root(root): return safe_path(root,BACKUPS.as_posix())
def atomic_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,indent=2)+"\n",encoding="utf-8")
    os.replace(tmp,path)
def snapshot_db(src,dest):
    if not src.is_file(): return
    # SQLite backup API includes committed WAL content, unlike copying the database file.
    with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as a, closing(sqlite3.connect(dest)) as b:
        a.backup(b,pages=128,sleep=.05)
        if b.execute("PRAGMA quick_check").fetchone()[0]!="ok": fail("Snapshot SQLite tidak valid.")
def snapshot(root,kind,source_files=()):
    folder=backup_root(root)/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")+"-"+kind)
    folder.mkdir(parents=True)
    data=Path(os.environ.get("AAS_DATA_DIR",str(root))).resolve()
    snapshot_db(data/"studio.sqlite3",folder/"studio.sqlite3")
    snapshot_db(root/"secure_access/auth.sqlite3",folder/"auth.sqlite3")
    for name in (".env.aas","storage_policy.json","visual_templates.json"):
        p=(root if name==".env.aas" else data)/name
        if p.is_file(): shutil.copy2(p,folder/name)
    for rel in source_files:
        p=safe_path(root,rel)
        if p.is_file():
            d=folder/"source"/rel; d.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,d)
    return folder

def verify_dist(root):
    index=(root/"frontend/dist/index.html").read_text(encoding="utf-8")
    refs=re.findall(r'(?:src|href)="(/assets/[^"]+)"',index)
    if not any(x.endswith(".js") for x in refs) or not any(x.endswith(".css") for x in refs):
        fail("Production dist tidak lengkap.")
    for ref in refs:
        p=safe_path(root,"frontend/dist"+ref)
        if not p.is_file() or not p.stat().st_size: fail("Asset production hilang: "+ref)

def validate(root, expected, db_snapshot=None, *, smoke=True):
    import ast
    rel=read_release(root)
    if rel["tag"]!=expected: fail("Version release tidak cocok.")
    for folder in ("backend","engine","tools"):
        for p in (root/folder).rglob("*.py"):
            if "__pycache__" not in p.parts: ast.parse(p.read_bytes(),filename=str(p))
    verify_dist(root)
    verify_example_text((root/".env.example").read_text(encoding="utf-8-sig"))
    version_str=expected[1:]
    # Validate package metadata, not a build on user's low-RAM laptop.
    for path in ("frontend/package.json","frontend/package-lock.json"):
        obj=json.loads((root/path).read_text(encoding="utf-8"))
        if obj["version"]!=version_str or (path.endswith("package-lock.json") and obj["packages"][""]["version"]!=version_str):
            fail("Version metadata frontend tidak cocok: "+path)
    if smoke:
        # Import against an isolated copy of DB. Never start lifespan/retention, open port or load AI models.
        with tempfile.TemporaryDirectory(prefix="aas-git-smoke-") as temp:
            data=Path(temp)
            if db_snapshot and db_snapshot.is_file(): shutil.copy2(db_snapshot,data/"studio.sqlite3")
            env=dict(os.environ,AAS_DATA_DIR=str(data),AAS_MODELS_DIR=str(data/"models"),PYTHONDONTWRITEBYTECODE="1")
            code=("from backend.main import app, health; "
                  f"assert app.version == {version_str!r}, app.version; "
                  f"assert health()['version'] == {version_str!r}; "
                  "assert any(r.path == '/api/health' for r in app.routes)")
            run(root,sys.executable,"-c",code,env=env,timeout=90)

def ancestor(root,older,newer):
    p=subprocess.run(["git","merge-base","--is-ancestor",older,newer],cwd=root)
    if p.returncode not in (0,1): fail("Gagal memeriksa sejarah Git.")
    return p.returncode==0

def current(root):
    return git(root,"rev-parse","HEAD").strip()

def check_dependency(root, old, target):
    # Dependency changes require an explicit, separately reviewed dependency migration.
    # Do not mutate the working virtual environment and then claim atomic rollback.
    for rel in ("requirements.txt",):
        if git(root,"show",f"{old}:{rel}") != git(root,"show",f"{target}:{rel}"):
            fail(f"{rel} berubah. Release memerlukan migrasi dependency terpisah; instalasi belum diubah.")

def check_new_history(root,old,target):
    """A tagged public release must not introduce runtime paths, even then delete them.
    Old history before the installed release is deliberately outside this range.
    This is a pathname guard, not a secret/content scanner or a remote upload prevention.
    """
    names=git(root,"log","-m","--format=","--name-only","-z",f"{old}..{target}")
    bad=sorted({p.strip("\n") for p in names.split("\0") if p.strip("\n") and not allowed(p.strip("\n"))})
    if bad: fail("Riwayat release baru memuat path di luar scope:\n"+"\n".join(bad[:30]))

def verify_example_text(text):
    """Allow only non-secret local-start defaults in the public template."""
    expected={"AAS_PORT":"8765","AAS_ACCESS_MODE":"local","AAS_AUTH_ENABLED":"true","AAS_LAN_IP":""}
    actual={}
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith("#"):continue
        key,sep,val=line.partition("=")
        key=key.strip();val=val.strip()
        if not sep or key in actual or key not in expected or val!=expected[key]:
            fail(".env.example must contain only the approved non-secret local defaults.")
        actual[key]=val
    if actual!=expected:fail(".env.example lacks the approved non-secret local defaults.")

def select_release(root, requested=None):
    # Remote tags are fetched into a separate namespace, not over local release tags.
    try: git(root,"remote","get-url","origin")
    except Failure: fail("Remote origin belum dikonfigurasi. Hubungkan repository AAS sesuai GIT_UPDATE.md.")
    git(root,"fetch","--prune","--no-tags","origin",
        "+refs/heads/main:refs/remotes/origin/main",
        "+refs/tags/v*:refs/aas/releases/v*",capture=False,timeout=600)
    refs=git(root,"for-each-ref","--format=%(refname)","refs/aas/releases/").splitlines()
    candidates=[]
    for ref in refs:
        tag=ref.rsplit("/",1)[-1]
        if not TAG.fullmatch(tag): continue
        commit=git(root,"rev-parse",ref+"^{commit}").strip()
        if not ancestor(root,commit,"refs/remotes/origin/main"): continue
        if requested and requested!=tag: continue
        candidates.append((version(tag),tag,commit,git(root,"rev-parse",ref).strip()))
    if not candidates: fail("Tidak ada tag stable vX.Y.Z yang berada di origin/main.")
    _,tag,commit,tag_object=max(candidates)
    if read_release(root,commit)["tag"]!=tag: fail("Tag tidak sesuai release.json.")
    local=subprocess.run(["git","rev-parse","--verify","--quiet","refs/tags/"+tag],cwd=root,stdout=subprocess.PIPE)
    if local.returncode==0 and local.stdout.decode().strip()!=tag_object:
        fail("Tag stable telah berubah di remote. Update ditolak: "+tag)
    return tag,commit,tag_object,local.returncode==0

def journal(root):
    return backup_root(root)/"pending.json"
def last(root):
    return backup_root(root)/"last-update.json"

def switch(root,target):
    # --keep is non-destructive toward tracked local modifications; collision checked separately.
    git(root,"reset","--keep",target,capture=False)

def protected_backup_roots(root):
    data=Path(os.environ.get("AAS_DATA_DIR",str(root))).resolve()
    models=Path(os.environ.get("AAS_MODELS_DIR",str(data/"models"))).resolve()
    return (root,data,models,root/"secure_access",data/"projects",data/"output",data/"music")

def update(root, requested=None, *, smoke=True):
    root=root.resolve()
    with idle_lock(root), backups.maintenance_lock(root):
        if journal(root).exists(): fail("Update sebelumnya terputus. Jalankan rollback.bat untuk recovery.")
        clean(root);old=current(root);oldmeta=read_release(root)
        oldpaths=checked_paths(root,old)
        tag,target,tag_object,has_tag=select_release(root,requested)
        if version(tag)<=version(oldmeta["tag"]):
            if tag==oldmeta["tag"] and target!=old: fail("Tag versi sama menunjuk commit berbeda. Jangan overwrite release.")
            print("Tidak ada update stable lebih baru.");return False
        if not ancestor(root,old,target): fail("Riwayat lokal divergen dari release remote; tidak akan force merge.")
        newmeta=read_release(root,target)
        if newmeta["schema_epoch"]!=oldmeta["schema_epoch"]:
            fail("Schema database berbeda. Release ini membutuhkan migrasi database khusus.")
        newpaths=checked_paths(root,target);validate_collision(root,oldpaths,newpaths)
        check_new_history(root,old,target)
        verify_example_text(git(root,"show",f"{target}:.env.example"))
        check_dependency(root,old,target)
        backup=snapshot(root,"update")
        state={"old":old,"target":target,"old_tag":oldmeta["tag"],"tag":tag,"backup":str(backup),
               "schema_epoch":oldmeta["schema_epoch"]}
        git(root,"update-ref","refs/aas/backups/"+backup.name,old)
        atomic_json(journal(root),state)
        try:
            # Only fast-forward a verified descendant; never use git pull with auto-merge.
            git(root,"merge","--ff-only","--no-edit",target,capture=False)
            validate(root,tag,backup/"studio.sqlite3",smoke=smoke)
            clean(root)
            if not has_tag: git(root,"update-ref","refs/tags/"+tag,tag_object,"")
            atomic_json(last(root),state)
            journal(root).unlink()
        except BaseException:
            print("Update gagal; mencoba mengembalikan source sebelumnya.",file=sys.stderr)
            try:
                if current(root)==target:
                    clean(root);validate_collision(root,newpaths,oldpaths);switch(root,old)
                if current(root)==old:
                    clean(root);journal(root).unlink(missing_ok=True)
            except Exception as exc:
                print(f"Recovery otomatis belum selesai: {exc}. Backup: {backup}",file=sys.stderr)
            raise
        # Cleanup is best-effort and must never undo a validated release.
        try:
            backups.mark_completed(backup,"update",old)
            result=backups.git_cleanup_locked(root,protected_backup_roots(root))
            print(f"Git backup cleanup: {result['deleted']} folder; {result['bytes']} bytes.")
            for warning in result["errors"]:print("Backup cleanup warning:",warning,file=sys.stderr)
        except Exception as exc:
            print(f"Backup cleanup ditunda: {exc}",file=sys.stderr)
        print(f"Update sukses: {oldmeta['tag']} -> {tag}. Backup: {backup}")
        return True

def rollback(root,*,smoke=True):
    root=root.resolve()
    with idle_lock(root), backups.maintenance_lock(root):
        pending=journal(root)
        path=pending if pending.exists() else last(root)
        if not path.is_file(): fail("Tidak ada transaksi Git untuk rollback.")
        state=json.loads(path.read_text(encoding="utf-8"))
        clean(root);here=current(root)
        if here==state["old"] and path==pending:
            pending.unlink()
            if last(root).is_file() and json.loads(last(root).read_text(encoding="utf-8"))==state:
                last(root).unlink()
            print("Source lama sudah aktif; recovery selesai.");return
        if here!=state["target"]: fail("HEAD tidak cocok transaksi terakhir. Recovery manual diperlukan.")
        old=state["old"];oldtag=state["old_tag"]
        if read_release(root)["schema_epoch"]!=read_release(root,old)["schema_epoch"]:
            fail("Rollback lintas schema ditolak.")
        validate_collision(root,checked_paths(root,here),checked_paths(root,old))
        check_dependency(root,here,old)
        # Preserve DB as it exists now; never restore a stale snapshot over new projects.
        backup=snapshot(root,"rollback")
        if path!=pending: atomic_json(pending,state)
        switch(root,old)
        try: validate(root,oldtag,backup/"studio.sqlite3",smoke=smoke)
        except BaseException:
            switch(root,here);raise
        pending.unlink(missing_ok=True);last(root).unlink(missing_ok=True)
        try:backups.mark_completed(backup,"rollback",here)
        except Exception as exc:print(f"Backup marker ditunda: {exc}",file=sys.stderr)
        print(f"Rollback sukses ke {oldtag}. Database/project terbaru tidak diubah.")

def cli():
    p=argparse.ArgumentParser(description="AAS Git Update System")
    sub=p.add_subparsers(dest="command",required=True)
    u=sub.add_parser("update");u.add_argument("--tag")
    sub.add_parser("rollback")
    sub.add_parser("status")
    a=p.parse_args()
    try:
        if a.command=="update": update(ROOT,a.tag)
        elif a.command=="rollback": rollback(ROOT)
        else:
            print("Version:",read_release(ROOT)["tag"])
            print("Commit:",current(ROOT))
            print("Branch:",git(ROOT,"branch","--show-current").strip())
            print("Tracked status:",git(ROOT,"status","--porcelain","--untracked-files=no").strip() or "clean")
    except (Failure,backups.BackupError,OSError,ValueError,KeyError,subprocess.SubprocessError,sqlite3.Error) as exc:
        print(f"GAGAL: {exc}",file=sys.stderr);return 1
    return 0
if __name__=="__main__": sys.exit(cli())
