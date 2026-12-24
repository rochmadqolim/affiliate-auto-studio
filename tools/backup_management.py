"""Conservative application-backup inventory and cleanup. Never remove Git refs.

Only completed, recognized snapshots are candidates. Unknown, transition, pinned,
pending and active rollback backups stay on disk. All mutations share a lock.
"""
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess

LEGACY = re.compile(r'(v\d+\.\d+\.\d+(?:\.\d+)?)-\d{8}-\d{6}-\d{6}')
GIT = re.compile(r'\d{8}T\d{12}Z-(update|rollback|migration)')
HEX = re.compile(r'[0-9a-f]{40,64}')
DIGEST = re.compile(r'[0-9a-f]{64}')
SNAPSHOTS = {'studio.sqlite3','auth.sqlite3','.env.aas','storage_policy.json',
             'visual_templates.json','smart_templates.json','subtitle_studio_templates.json'}
PIN = {'pinned', '.pinned'}
KEEP = 2

class BackupError(RuntimeError): pass

def exists(p):
    return os.path.lexists(p)

def safe(p):
    try:
        s=p.lstat()
        return not (stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400)
    except OSError:
        return False

def safe_path(p):
    p=Path(p).absolute()
    return all(safe(x) for x in (p,*p.parents))

def root_path(root):
    return Path(root).absolute()/'patch_backups'

def check_root(root, create=False):
    p=root_path(root)
    if not safe_path(p.parent):raise BackupError('Root aplikasi tidak aman.')
    if not exists(p) and create:p.mkdir(exist_ok=True)
    if exists(p) and (not safe_path(p) or not p.is_dir()):
        raise BackupError('Root backup tidak aman.')
    return p

@contextmanager
def maintenance_lock(root):
    p=check_root(root,True)/'.maintenance.lock'
    if exists(p) and (not safe_path(p) or not p.is_file() or p.stat().st_nlink!=1):
        raise BackupError('Lock backup tidak aman.')
    with p.open('a+b') as f:
        f.seek(0)
        if not f.read(1):f.write(b'0');f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:raise BackupError('Update atau cleanup backup sedang berlangsung.') from exc
        try:yield
        finally:
            f.seek(0)
            if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def fingerprint(folder):
    """Strict tree scan, rejecting links, junctions, hardlinks and special files."""
    if not safe_path(folder) or not folder.is_dir():raise BackupError('Folder backup tidak aman.')
    rows=[];total=0
    def visit(p):
        nonlocal total
        if not safe(p):raise BackupError('Link/reparse point di backup.')
        st=p.lstat();rel=p.relative_to(folder).as_posix()
        if stat.S_ISDIR(st.st_mode):
            rows.append((rel,st.st_dev,st.st_ino,st.st_mtime_ns,'dir'))
            for child in sorted(p.iterdir()):visit(child)
        elif stat.S_ISREG(st.st_mode) and st.st_nlink==1:
            total+=st.st_size;rows.append((rel,st.st_dev,st.st_ino,st.st_mtime_ns,st.st_size))
        else:raise BackupError('File khusus atau hardlink di backup.')
    visit(folder)
    return total,rows

def read_json(p):
    if not safe_path(p) or not p.is_file() or p.stat().st_size>8*1024*1024:
        raise BackupError('Metadata backup tidak aman.')
    obj=json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(obj,dict):raise BackupError('Metadata backup tidak valid.')
    return obj

def active(root):
    """Fail closed for pending or unreadable last-update state."""
    gitroot=check_root(root)/'git-updates'
    if not exists(gitroot):return False,set()
    if not safe_path(gitroot) or not gitroot.is_dir():return True,set()
    if exists(gitroot/'pending.json'):return True,set()
    last=gitroot/'last-update.json'
    if not exists(last):return False,set()
    try:
        state=read_json(last);p=Path(state['backup'])
        if (not p.is_absolute() or p.parent!=gitroot or not GIT.fullmatch(p.name)
            or not HEX.fullmatch(state['old']) or not HEX.fullmatch(state['target'])
            or not safe_path(p) or not p.is_dir()):return True,set()
        return False,{p.name}
    except (OSError,ValueError,KeyError,TypeError,BackupError):return True,set()

def pinned(p):
    return any(exists(p/name) for name in PIN)

def overlaps(p, protected):
    return any(p==q or p in q.parents for q in map(lambda x:Path(x).absolute(),protected))

def file_digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def legacy_record(p):
    m=LEGACY.fullmatch(p.name)
    if not m or m.group(1)=='v0.6.0' or pinned(p):return False
    r=read_json(p/'records.json')
    if str(r.get('version','')).lstrip('v')!=m.group(1)[1:] or r.get('status') not in ('installed','rolled_back'):return False
    files=r.get('files')
    if not isinstance(files,dict) or not files:return False
    expected=set()
    for rel,row in files.items():
        path=PurePosixPath(rel)
        if (path.is_absolute() or not path.parts or '..' in path.parts or '\\' in rel or ':' in rel
            or any(part.casefold() in {'projects','output','models','music','secure_access','patch_backups','.git','.venv','venv','node_modules','logs','cache','backups'} or part.casefold().startswith('.env') for part in path.parts)
            or not isinstance(row,dict) or not isinstance(row.get('after'),str)
            or not DIGEST.fullmatch(row['after'])):return False
        before=row.get('before')
        if before is not None:
            if not isinstance(before,str) or not DIGEST.fullmatch(before):return False
            expected.add('source/'+rel)
            stored=p/'source'/rel
            if not safe_path(stored) or not stored.is_file() or file_digest(stored)!=before:return False
    actual={x.relative_to(p).as_posix() for x in p.rglob('*') if x.is_file()}
    if not expected<=actual or actual-expected-{'records.json'}-SNAPSHOTS:return False
    checks=r.get('data_snapshot_checksums',{})
    if not isinstance(checks,dict):return False
    for name,digest in checks.items():
        if name not in SNAPSHOTS or not isinstance(digest,str) or not DIGEST.fullmatch(digest) or name not in actual or file_digest(p/name)!=digest:return False
    return True

def legacy_plan(root, protected=()):
    base=check_root(root);blocked,_=active(root);candidates=[]
    if blocked or not exists(base):return candidates,blocked
    for p in sorted(base.iterdir()):
        if not LEGACY.fullmatch(p.name) or overlaps(p,protected):continue
        try:
            size,rows=fingerprint(p)
            if legacy_record(p):
                candidates.append((p,size,rows))
        except (BackupError,OSError,ValueError,TypeError,KeyError):continue
    return candidates,False

def token(candidates):
    return hashlib.sha256(json.dumps([(p.name,n,rows) for p,n,rows in candidates],sort_keys=True).encode()).hexdigest()

def legacy_preview(root, protected=()):
    candidates,blocked=legacy_plan(root,protected)
    return {'count':len(candidates),'bytes':sum(n for _,n,_ in candidates),'token':token(candidates),'blocked':blocked}

def legacy_cleanup(root, expected, protected=()):
    with maintenance_lock(root):
        candidates,blocked=legacy_plan(root,protected)
        if blocked:raise BackupError('Update pending atau metadata rollback tidak aman; cleanup diblokir.')
        if token(candidates)!=expected:raise BackupError('Daftar backup berubah. Refresh dan konfirmasi ulang.')
        deleted=total=0;errors=[]
        for p,n,rows in candidates:
            try:
                if active(root)[0] or overlaps(p,protected) or fingerprint(p)!=(n,rows) or not legacy_record(p):
                    raise BackupError('Backup berubah atau terlindungi.')
                shutil.rmtree(p);deleted+=1;total+=n
            except (BackupError,OSError,ValueError,KeyError,TypeError) as exc:errors.append(f'{p.name}: {exc}')
        return {'deleted':deleted,'bytes':total,'errors':errors}

def git_plan(root, protected=()):
    base=check_root(root)/'git-updates';blocked,active_names=active(root)
    if blocked or not exists(base):return []
    candidates=[]
    for p in sorted(base.iterdir(),reverse=True):
        m=GIT.fullmatch(p.name)
        if not m or m.group(1)=='migration' or overlaps(p,protected):continue
        try:
            size,rows=fingerprint(p)
            if any(x[0] not in {'.', 'completed.json', *SNAPSHOTS, *PIN} for x in rows):continue
            if exists(p/'completed.json'):
                meta=read_json(p/'completed.json')
                if meta.get('kind')!=m.group(1) or meta.get('backup')!=p.name or not isinstance(meta.get('commit'),str) or not HEX.fullmatch(meta['commit']):continue
            if m.group(1)=='update' and not exists(p/'completed.json'):
                # v0.6.1 creates a named source ref before switching. Protect active
                # journal backups independently; leave unrecognized snapshots alone.
                ref=subprocess.run(['git','rev-parse','--verify','--quiet','refs/aas/backups/'+p.name+'^{commit}'],
                    cwd=root,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
                if ref.returncode or not HEX.fullmatch(ref.stdout.strip()):continue
            elif not exists(p/'completed.json'):continue
            candidates.append((p,size,rows))
        except (BackupError,OSError,ValueError,TypeError,KeyError):continue
    return [(p,n,rows) for p,n,rows in candidates[KEEP:] if p.name not in active_names and not pinned(p)]

def git_cleanup_locked(root, protected=()):
    """Caller owns both updater idle lock and maintenance lock after validation."""
    deleted=total=0;errors=[]
    for p,n,rows in git_plan(root,protected):
        try:
            if not any(q==p and qn==n and qr==rows for q,qn,qr in git_plan(root,protected)):
                raise BackupError('Backup berubah atau terlindungi.')
            shutil.rmtree(p);deleted+=1;total+=n
        except (OSError,BackupError) as exc:errors.append(f'{p.name}: {exc}')
    return {'deleted':deleted,'bytes':total,'errors':errors}

def mark_completed(folder,kind,commit):
    # Folder is newly created by updater; marker is never required for rollback.
    p=folder/'completed.json'
    if not safe_path(folder) or exists(p):raise BackupError('Marker backup tidak aman.')
    with p.open('x',encoding='utf-8') as f:
        json.dump({'kind':kind,'backup':folder.name,'commit':commit},f)
