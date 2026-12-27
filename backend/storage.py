"""Storage policy for the single-worker local Studio. All sizes are logical bytes."""
import os, re, time, json, shutil, stat, tempfile, hashlib, sys
from datetime import datetime, date
from pathlib import Path
from fastapi import HTTPException
from pydantic import BaseModel, Field
from backend.daily_logging import LOG

GiB=1024**3
MiB=1024**2
class Policy(BaseModel):
    enabled:bool=True
    completed_days:int=Field(7,ge=1,le=365)
    unfinished_days:int=Field(14,ge=1,le=365)
    log_days:int=Field(7,ge=1,le=365)
    cache_hours:int=Field(24,ge=1,le=720)
    limit_bytes:int=Field(0,ge=0,le=1024*GiB)

def safe(p):
    try:
        s=p.lstat()
        return not (stat.S_ISLNK(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400)
    except OSError:return False

def safe_path(p):
    p=Path(p).absolute()
    return all(safe(x) for x in (p,*p.parents))

def safe_tree(p):
    if not safe_path(p):return False
    if p.is_dir():
        try:return all(safe_tree(x) for x in p.iterdir())
        except OSError:return False
    return True

def size(p):
    if not safe(p):return 0
    try:
        if p.is_file():return p.stat().st_size
        if p.is_dir():return sum(size(x) for x in p.iterdir())
    except OSError:pass
    return 0

def epoch(s):
    try:return datetime.fromisoformat(s).timestamp()
    except (TypeError,ValueError,OverflowError,OSError):return time.time()

class Storage:
    def __init__(self, main):
        self.m=main
        self.leases={}
        self.requests={}
        self.output_views={}
        self.cached=None
        self.last_scan=0
        self.next_run=0
        self.reservations={}
    @property
    def path(self):return self.m.DATA/'storage_policy.json'
    def read(self):
        with self.m.LOCK:return self._read()
    def _read(self):
        if not safe_path(self.m.DATA):raise HTTPException(409,"Root storage tidak aman.")
        if self.path.exists() or self.path.is_symlink():
            if not safe_path(self.path):raise HTTPException(409,'Konfigurasi storage tidak aman.')
            try:
                d=json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(d['policy'],dict) or set(d['policy'])!=set(Policy.model_fields):raise ValueError('policy fields')
                d['policy']=Policy.model_validate(d['policy']).model_dump()
                if not isinstance(d['pins'],list) or any(not isinstance(x,str) or not re.fullmatch(r'[a-f0-9]{32}',x) for x in d['pins']):raise ValueError('pins')
                if not isinstance(d['grace_until'],(int,float)) or not 0<=d['grace_until']<1e11:raise ValueError('grace')
                if d['last_cleanup'] is not None and not isinstance(d['last_cleanup'],dict):raise ValueError('last_cleanup')
                return d
            except (OSError,ValueError,KeyError,TypeError,AttributeError):raise HTTPException(409,'Konfigurasi storage rusak; cleanup dihentikan.')
        d={'policy':Policy().model_dump(),'grace_until':time.time()+86400,'pins':[],'last_cleanup':None}
        self.write(d)
        return d
    def write(self,d, invalidate=True):
        if not safe_path(self.m.DATA) or ((self.path.exists() or self.path.is_symlink()) and not safe_path(self.path)):raise HTTPException(409,'Konfigurasi storage tidak aman.')
        fd,name=tempfile.mkstemp(dir=self.m.DATA,prefix='.storage-')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(d,f);f.flush();os.fsync(f.fileno())
            os.replace(name,self.path)
        finally:
            if os.path.exists(name):os.unlink(name)
        if invalidate:self.cached=None
    def rows(self):
        with self.m.connect() as con:return [json.loads(r[0]) for r in con.execute('SELECT body FROM projects')]
    def touch(self,pid):
        with self.m.LOCK:
            self.m.get(pid);self.leases[pid]=time.time()+900
    def begin(self,pid):
        with self.m.LOCK:
            self.requests[pid]=self.requests.get(pid,0)+1
    def end(self,pid):
        with self.m.LOCK:
            n=self.requests.get(pid,0)-1
            if n>0:self.requests[pid]=n
            else:self.requests.pop(pid,None)
    def output_view(self,pid,oid,viewer,active=True):
        """A short-lived, renewable preview lease; no persistent device data."""
        with self.m.LOCK:
            t=time.monotonic()
            self.output_views={k:v for k,v in self.output_views.items() if v>t}
            key=(pid,oid,viewer)
            if active:
                if key not in self.output_views and len(self.output_views)>=256:
                    raise HTTPException(409,"Terlalu banyak preview aktif.")
                self.output_views[key]=t+60
            else:
                self.output_views.pop(key,None)
    def viewing_output(self,pid,oid=None):
        with self.m.LOCK:
            t=time.monotonic()
            self.output_views={k:v for k,v in self.output_views.items() if v>t}
            return any(project==pid and (oid is None or output==oid) for project,output,_ in self.output_views)
    def meta(self,p,d,t,own_request=False):
        pid=p['id']; pinned=pid in d['pins']
        active=p['status'] in self.m.BUSY or self.leases.get(pid,0)>t or self.requests.get(pid,0)>(1 if own_request else 0) or self.viewing_output(pid)
        days=d['policy']['completed_days' if p['status']=='rendered' else 'unfinished_days']
        expires=max(epoch(p.get('updated_at')),d['grace_until']-days*86400)+days*86400
        state='pinned' if pinned else 'active' if active else 'expired' if expires<=t else 'soon' if expires<=t+86400 else 'normal'
        return {'pinned':pinned,'active':active,'expires_at':expires,'state':state}
    def inventory(self,force=False,allow_scan=True):
        with self.m.LOCK:
            t=time.time();d=self.read();rows=self.rows();policy=d['policy']
            self.leases={k:v for k,v in self.leases.items() if v>t}
            if not self.cached or (allow_scan and (force or t-self.last_scan>20 or getattr(self,"scan_root",None)!=(self.m.ROOT,self.m.DATA,self.m.MODELS))):
                self.scan_root=(self.m.ROOT,self.m.DATA,self.m.MODELS)
                m=self.m
                cat=dict.fromkeys(['projects','outputs','models','fonts','backups','application_backups','database','logs','cache','application'],0)
                roots={m.ROOT,m.DATA,m.MODELS}
                roots=sorted((p for p in roots if not any(q in p.parents for q in roots)),key=str)
                classes={m.PROJECTS:'projects',m.OUTPUT:'outputs',m.DATA/'logs':'logs',m.DATA/'cache':'cache',
                         m.DATA/'fonts':'fonts',m.ROOT/'engine'/'subtitle_fonts':'fonts',
                         m.ROOT/'patch_backups':'application_backups',m.DATA/'backups':'backups'}
                if m.MODELS not in (m.DATA,m.ROOT):classes[m.MODELS]='models'
                else:classes[m.DATA/'models']='models'
                for name in ('studio.sqlite3','studio.sqlite3-wal','studio.sqlite3-shm','storage_policy.json'):
                    classes[m.DATA/name]='database'
                for name in ('visual_templates.json','smart_templates.json','subtitle_studio_templates.json','caption_bank.json'):
                    classes[m.DATA/name]='fonts'
                project_sizes={};output_sizes={};seen_files=set()
                def walk(path,kind='application',project=None,output=None):
                    if not safe(path):return
                    try:
                        if path.is_dir():
                            kind=classes.get(path,kind)
                            if path.parent==m.PROJECTS:project=path.name
                            if path.parent==m.OUTPUT:output=path.name
                            for child in path.iterdir():walk(child,kind,project,output)
                        elif path.is_file():
                            st=path.stat();n=st.st_size
                            # Hard links consume disk space only once; per-project logical size
                            # still includes the media accessible through that project.
                            key=(st.st_dev,st.st_ino) if st.st_ino else None
                            if project:project_sizes[project]=project_sizes.get(project,0)+n
                            if output:output_sizes[output]=output_sizes.get(output,0)+n
                            if key is not None:
                                if key in seen_files:return
                                seen_files.add(key)
                            target=classes.get(path,kind)
                            if project and ((path.parent.name=='smart_thumbnail' and re.fullmatch(r'[a-f0-9]+\.(frame|mask)\.png',path.name)) or (path.parent.parent==m.PROJECTS and re.fullmatch(r'preview-(480|540)-[0-9]+-[0-9]+\.mp4',path.name))):target='cache'
                            cat[target]+=n
                    except OSError:pass
                for root in roots:
                    if safe_path(root):walk(root)
                for exe in (sys.executable,shutil.which(os.getenv('FFMPEG_PATH') or 'ffmpeg'),shutil.which(os.getenv('FFPROBE_PATH') or 'ffprobe'),os.getenv('AAS_TESSERACT') or shutil.which('tesseract')):
                    if exe:
                        path=Path(exe).resolve()
                        if not any(path==r or r in path.parents for r in roots) and safe_path(path):walk(path)
                sizes={}
                for p in rows:
                    outputs={o.get('folder') for o in p.get('outputs',[]) if isinstance(o.get('folder'),str)}
                    sizes[p['id']]=project_sizes.get(p['id'],0)+sum(output_sizes.get(n,0) for n in outputs)
                self.cached=(cat,sizes);self.last_scan=t
            cat,sizes=self.cached
            items={p['id']:{**self.meta(p,d,t),'bytes':sizes.get(p['id'],0)} for p in rows}
            disks=[shutil.disk_usage(x) for x in {self.m.ROOT,self.m.DATA,self.m.MODELS}]
            disk=shutil.disk_usage(self.m.DATA)
            total=sum(cat.values());limit=policy['limit_bytes'];free=min(x.free for x in disks)
            counts={s:sum(v['state']==s for v in items.values()) for s in ['pinned','soon','expired']}
            counts['all']=len(items)
            return {'policy':policy,'categories':cat,'total_bytes':total,'percent':round(total*100/limit,1) if limit else None,'disk_total':disk.total,'disk_free':disk.free,'minimum_free':free,'projects':items,'counts':counts,'last_cleanup':d['last_cleanup'],'next_cleanup':self.next_run,'grace_until':d['grace_until']}
    def protected_path(self,path):
        path=Path(path)
        return any(path==r or path in r.parents for r in (self.m.ROOT,self.m.DATA,self.m.MODELS,self.m.MUSIC))
    def cache_files(self,pid):
        if not re.fullmatch(r'[a-f0-9]{32}',pid):return []
        root=self.m.PROJECTS/pid/'smart_thumbnail'
        found=[]
        if safe_path(root):
            try:found.extend(p for p in root.iterdir() if re.fullmatch(r'[a-f0-9]+\.(frame|mask)\.png',p.name) and safe(p) and p.is_file())
            except OSError:pass
        project=root.parent
        if safe_path(project):
            try:found.extend(p for p in project.iterdir() if re.fullmatch(r'preview-(480|540)-[0-9]+-[0-9]+\.mp4',p.name) and safe(p) and p.is_file())
            except OSError:pass
        return found
    def candidates(self,d):
        t=time.time();result={'projects':[],'cache':[],'logs':[],'temp':[]}
        rows=self.rows();owners={}
        for p in rows:
            for o in p.get('outputs',[]):
                if isinstance(o.get('folder'),str):owners.setdefault(o['folder'].casefold(),set()).add(p['id'])
        for p in rows:
            pid=p['id'];meta=self.meta(p,d,t)
            if meta['state']=='expired' and self.deletable(p,owners):result['projects'].append(pid)
            if meta['active'] or meta['pinned']:continue
            if pid in result['projects']:continue # whole project cleanup instead
            for x in self.cache_files(pid):
                if x.stat().st_mtime<=t-d['policy']['cache_hours']*3600:result['cache'].append(x)
            root=self.m.PROJECTS/pid
            if re.fullmatch(r"[a-f0-9]{32}",pid) and safe_path(root):
                for x in [root/'prepared.tmp.mp4',root/'work',*[p for p in root.glob('preview-*.tmp.mp4') if re.fullmatch(r'preview-(480|540)-[0-9]+-[0-9]+\.tmp\.mp4',p.name)]]:
                    if not self.protected_path(x) and safe_tree(x) and x.stat().st_mtime<t-86400:result['temp'].append(x)
        logs=self.m.DATA/'logs'
        if safe_path(logs):
            for x in logs.glob('????-??-??.log'):
                try:
                    if safe_path(x) and x.is_file() and (date.today()-date.fromisoformat(x.stem)).days>=d['policy']['log_days']:result['logs'].append(x)
                except ValueError:pass
        return result
    def deletable(self,p,owners=None):
        m=self.m
        try:
            if not re.fullmatch(r'[a-f0-9]{32}',p['id']):return False
            paths=[m.deletion_path(m.PROJECTS,p['id'])]
            shared={n for n,ids in owners.items() if ids-{p['id']}} if owners is not None else {o.get('folder','').casefold() for q in self.rows() if q['id']!=p['id'] for o in q.get('outputs',[]) if isinstance(o.get('folder'),str)}
            for o in p.get('outputs',[]):
                name=o.get('folder')
                path=m.deletion_path(m.OUTPUT,name)
                if name.casefold() in shared:return False
                paths.append(path)
            return all(not x.exists() or safe_tree(x) for x in paths)
        except (HTTPException,OSError,TypeError,ValueError):return False
    def token(self,c):
        def signature(x):
            if isinstance(x,str):return (x,self.m.get(x).get('updated_at'))
            try:
                st=x.stat();return (str(x),st.st_mtime_ns,st.st_size,st.st_ino)
            except OSError:return (str(x),None)
        return hashlib.sha256(json.dumps({k:sorted(signature(x) for x in v) for k,v in c.items()},sort_keys=True).encode()).hexdigest()
    def preview(self):
        with self.m.LOCK:
            d=self.read();c=self.candidates(d);inv=self.inventory(True)
            result={k:{'count':len(v),'bytes':sum(inv['projects'].get(x,{}).get('bytes',0) if k=='projects' else size(x) for x in v)} for k,v in c.items()}
            result['_token']=self.token(c)
            return result
    def cleanup(self, kinds=None, automatic=False, token=None):
        m=self.m
        if not m.VISUAL_LOCK.acquire(False):return {'deleted':0,'bytes':0,'errors':['Preview sedang diproses.']}
        try:
            with m.LOCK:
                d=self.read()
                if automatic and not d['policy']['enabled']:return {'deleted':0,'bytes':0,'errors':[]}
                c=self.candidates(d)
                if not automatic and token!=self.token(c):raise HTTPException(409,'Daftar cleanup berubah. Refresh dan konfirmasi ulang.')
                before=self.inventory(True)['total_bytes'];deleted=0;errors=[]
                for k in (kinds if kinds is not None else c):
                    for x in c[k]:
                        try:
                            if k=='projects':
                                if self.meta(m.get(x),self.read(),time.time())['state']!='expired' or not self.deletable(m.get(x)):continue
                                res=m.delete_project(x,True)
                                if res['cleanup_pending']:errors.append('Folder belum terhapus: '+x)
                                self.leases.pop(x,None)
                            elif not self.protected_path(x) and safe_tree(x):
                                if x.is_dir():shutil.rmtree(x)
                                else:x.unlink()
                            else:continue
                            deleted+=1
                        except (OSError,HTTPException) as e:errors.append(str(e))
                self.cached=None
                freed=max(0,before-self.inventory(True)['total_bytes'])
                result={'deleted':deleted,'bytes':freed,'errors':errors,'at':time.time()}
                d['pins']=[pid for pid in d['pins'] if any(p['id']==pid for p in self.rows())]
                d['last_cleanup']=result;self.write(d)
                LOG.info('storage cleanup %s',result)
                return result
        finally:m.VISUAL_LOCK.release()
    def tick(self):
        self.next_run=time.time()+3600
        try:self.cleanup(automatic=True)
        except Exception:LOG.exception('storage cleanup failed')
    def pin(self,pid,value):
        with self.m.LOCK:
            self.m.get(pid)
            if not re.fullmatch(r'[a-f0-9]{32}',pid):raise HTTPException(409,'ID project tidak valid untuk pin.')
            d=self.read();pins=set(d['pins'])
            (pins.add if value else pins.discard)(pid);d['pins']=sorted(pins);self.write(d,invalidate=False)
            # Explicit unpin starts retention again instead of immediately deleting old media.
            if not value:self.m.put(self.m.get(pid))
            return {**self.meta(self.m.get(pid),d,time.time(),own_request=True),'bytes':self.cached[1].get(pid,0) if self.cached else 0}
    def available(self,pid=None,force=True):
        with self.m.LOCK:
            if not all(safe_path(x) for x in (self.m.DATA,self.m.PROJECTS,self.m.OUTPUT,self.m.MODELS)):raise HTTPException(409,'Root data tidak aman untuk operasi storage.')
            limit=self.read()["policy"]["limit_bytes"]
            d=self.inventory(force) if limit else {"minimum_free":min(shutil.disk_usage(x).free for x in {self.m.ROOT,self.m.DATA,self.m.MODELS}),"total_bytes":0}
            reserved=sum(v for k,v in self.reservations.items() if k!=pid)
            free=min(d['minimum_free'],shutil.disk_usage(tempfile.gettempdir()).free if pid and str(pid).startswith('request-') else d['minimum_free'])
            room=free-reserved-128*MiB
            if limit:room=min(room,limit-d['total_bytes']-reserved)
            return max(0,room)
    def check(self,extra=0,pid=None,force=True):
        if self.available(pid,force)<max(1,extra):
            raise HTTPException(507,'Storage tidak cukup. Buka Storage Management untuk cleanup atau ubah limit.')
    def admit(self,pid,extra):
        with self.m.LOCK:
            self.check(extra,pid);self.reservations[pid]=extra
    def release(self,pid):
        with self.m.LOCK:self.reservations.pop(pid,None);self.cached=None
