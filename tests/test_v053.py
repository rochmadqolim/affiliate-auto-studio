"""v0.5.3 isolated storage and HTTP regression. No real user media."""
import json, os, sqlite3, tempfile, time, unittest, uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend import main as m
from backend.storage import Storage, MiB
from engine.video import WRITE_BUDGET, run_ffmpeg

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.data=self.root/'data';self.data.mkdir()
        self.project=self.data/'projects';self.output=self.data/'output';self.models=self.data/'models';self.music=self.data/'music'
        for x in (self.project,self.output,self.models,self.music,self.data/'logs',self.data/'fonts',self.root/'patch_backups'):x.mkdir()
        self.patches=patch.multiple(m,ROOT=self.root,DATA=self.data,PROJECTS=self.project,OUTPUT=self.output,MODELS=self.models,MUSIC=self.music,DB=self.data/'studio.sqlite3')
        self.patches.start();self.addCleanup(self.patches.stop)
        self.store=Storage(m);self.p=patch.object(m,'STORAGE',self.store);self.p.start();self.addCleanup(self.p.stop)
        with m.connect() as con:con.execute('CREATE TABLE projects (id TEXT PRIMARY KEY,updated TEXT NOT NULL,body TEXT NOT NULL)')
        self.client=TestClient(m.app,base_url='http://localhost:8000')
        self.addCleanup(self.client.close)
        self.store.read()

    def policy(self,**kw):
        d=self.store.read();d['policy'].update(kw);self.store.write(d);return d

    def age(self,pid,days):
        stamp=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        with m.connect() as con:
            row=m.get(pid);row['updated_at']=stamp;con.execute('UPDATE projects SET updated=?,body=? WHERE id=?',(stamp,json.dumps(row),pid))

    def seed(self,status='rendered',days=10,output=True):
        pid=uuid.uuid4().hex;root=self.project/pid;root.mkdir();(root/'original.mp4').write_bytes(b'x'*256)
        if output:
            out=self.output/pid;out.mkdir();(out/'final.mp4').write_bytes(b'y'*512)
        m.put(dict(id=pid,created_at=m.now(),settings=m.Settings(product='Demo',problem='demo').model_dump(),status=status,outputs=[{'folder':pid,'id':'1'}] if output else [],cues=[],revision=0,approved_revision=None,original_file='original.mp4',duration=1,stage='done',progress=100,message='ok',error=None))
        self.age(pid,days);self.store.cached=None;return pid

    def grace_off(self):
        d=self.store.read();d['grace_until']=0;self.store.write(d)

    def preview(self):
        r=self.client.get('/api/storage/cleanup');self.assertEqual(r.status_code,200,r.text);return r.json()

    def clean(self,categories,token=None):
        return self.client.post('/api/storage/cleanup',json={'categories':categories,'confirm':True,'token':token or self.preview()['_token']})

    def test_grace_and_retention(self):
        p=self.seed();q=self.seed('needs_review',13);r=self.seed('needs_review',15)
        self.assertEqual(self.store.inventory()['projects'][p]['state'],'soon')
        self.grace_off();d=self.store.inventory()
        self.assertEqual(d['projects'][p]['state'],'expired')
        self.assertEqual(d['projects'][q]['state'],'soon')
        self.assertEqual(d['projects'][r]['state'],'expired')
        self.policy(completed_days=30);self.assertEqual(self.store.inventory()['projects'][p]['state'],'normal')

    def test_pin_persist_unpin_grace(self):
        self.grace_off();pid=self.seed()
        r=self.client.put(f'/api/projects/{pid}/pin',json={'pinned':True});self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(Storage(m).inventory()['projects'][pid]['pinned'])
        self.assertEqual(self.preview()['projects']['count'],0)
        self.assertEqual(self.client.delete(f'/api/projects/{pid}').status_code,409)
        self.assertEqual(self.client.put(f'/api/projects/{pid}/pin',json={'pinned':False}).status_code,200)
        self.assertEqual(self.store.inventory()['projects'][pid]['state'],'normal')

    def test_lease_busy_and_stream_guard(self):
        self.grace_off();pid=self.seed();busy=self.seed('rendering',90)
        self.assertEqual(self.client.post(f'/api/projects/{pid}/lease').status_code,200)
        self.assertEqual(self.preview()['projects']['count'],0)
        self.store.leases[pid]=time.time()-1
        self.store.begin(pid)
        self.assertEqual(self.preview()['projects']['count'],0)
        self.store.end(pid)
        self.assertEqual(self.preview()['projects']['count'],1)
        self.assertEqual(self.clean(['projects']).status_code,200)
        self.assertTrue((self.project/busy).exists())
        self.assertFalse((self.project/pid).exists())

    def test_cleanup_confirmation_revalidated(self):
        self.grace_off();p=self.seed();token=self.preview()['_token']
        self.store.touch(p)
        self.assertEqual(self.clean(['projects'],token).status_code,409)
        self.assertTrue((self.project/p).exists())
        self.store.leases.clear()
        self.assertEqual(self.client.post('/api/storage/cleanup',json={'categories':['projects'],'confirm':False,'token':self.preview()['_token']}).status_code,422)
        r=self.clean(['projects']);self.assertEqual(r.status_code,200,r.text)
        self.assertFalse((self.project/p).exists());self.assertFalse((self.output/p).exists())
        self.assertEqual(r.json()['deleted'],1)

    def test_disabled_scheduler_and_manual(self):
        self.grace_off();p=self.seed();self.policy(enabled=False)
        self.store.tick();self.assertTrue((self.project/p).exists());self.assertGreater(self.store.next_run,time.time())
        self.assertEqual(self.clean(['projects']).status_code,200)
        self.assertFalse((self.project/p).exists())

    def test_protected_assets_cache_logs_temp(self):
        self.grace_off();p=self.seed('needs_review',1)
        root=self.project/p;smart=root/'smart_thumbnail';smart.mkdir();work=root/'work';work.mkdir()
        old=[smart/('a'*32+'.frame.png'),smart/('b'*32+'.mask.png'),root/'prepared.tmp.mp4',work/'clip.mp4']
        for f in old:f.write_bytes(b'old');os.utime(f,(time.time()-172800,)*2)
        os.utime(work,(time.time()-172800,)*2)
        keep=[smart/('c'*32+'.asset.png'),smart/('d'*32+'.png'),self.models/'u2net.onnx',self.data/'fonts'/'my.ttf',self.root/'patch_backups'/'safe.zip',self.output/'orphan.mp4',smart/('e'*32+'.frame.png'),self.data/'logs'/'not-daily.log']
        for f in keep:f.write_bytes(b'keep')
        log=self.data/'logs'/((datetime.now()-timedelta(days=8)).date().isoformat()+'.log');log.write_bytes(b'old')
        r=self.preview();self.assertEqual(r['cache']['count'],2);self.assertEqual(r['temp']['count'],2);self.assertEqual(r['logs']['count'],1)
        self.assertEqual(self.clean(['cache','temp','logs']).status_code,200)
        self.assertTrue(all(f.exists() for f in keep));self.assertTrue(all(not f.exists() for f in old+[log]))

    def test_accounting_external_models_and_hardlinks(self):
        p=self.seed();root=self.project/p;cache=root/'smart_thumbnail';cache.mkdir()
        f=cache/('a'*32+'.frame.png');f.write_bytes(b'c'*123)
        (self.models/'model').write_bytes(b'm'*321)
        (self.data/'fonts'/'custom.ttf').write_bytes(b'f'*41)
        (self.root/'runtime.bin').write_bytes(b'r'*101)
        with patch('backend.storage.sys.executable',''),patch('backend.storage.shutil.which',return_value=None),patch.dict(os.environ,{'AAS_TESSERACT':''}):
            inv=self.store.inventory(True)
        self.assertEqual(inv['categories']['models'],321)
        self.assertEqual(inv['categories']['fonts'],41)
        self.assertEqual(inv['categories']['projects'],256)
        self.assertEqual(inv['categories']['outputs'],512)
        self.assertEqual(inv['categories']['cache'],123)
        self.assertEqual(inv['categories']['application'],101)
        self.assertEqual(inv['total_bytes'],sum(inv['categories'].values()))
        self.assertEqual(inv['projects'][p]['bytes'],891)
        try:os.link(self.models/'model',self.models/'model-link')
        except OSError:self.skipTest('hardlinks unavailable')
        self.assertEqual(self.store.inventory(True)['categories']['models'],321)

    def test_shared_output_and_symlink_safety(self):
        self.grace_off();p=self.seed();q=self.seed()
        row=m.get(q);row['outputs']=[{'folder':p,'id':'1'}];m.put(row);self.age(q,20)
        self.assertEqual(self.preview()['projects']['count'],0)
        row['outputs']=[];m.put(row)
        outside=self.root/'outside';outside.mkdir();(outside/'keep').write_bytes(b'data')
        try:(self.project/p/'linked').symlink_to(outside,target_is_directory=True)
        except OSError:self.skipTest('symlinks unavailable')
        self.assertEqual(self.preview()['projects']['count'],0)
        self.store.tick();self.assertTrue((outside/'keep').exists());self.assertTrue((self.output/p).exists())

    def test_configured_models_inside_project_are_protected(self):
        self.grace_off();p=self.seed()
        nested=self.project/p/'work'/'models';nested.mkdir(parents=True);(nested/'model.bin').write_bytes(b'keep')
        os.utime(nested.parent,(time.time()-172800,)*2)
        with patch.object(m,'MODELS',nested):
            self.assertEqual(self.preview()['projects']['count'],0)
            self.assertEqual(self.preview()['temp']['count'],0)
            self.store.tick()
            self.assertEqual(self.client.delete('/api/projects/'+p).status_code,409)
            self.assertEqual((nested/'model.bin').read_bytes(),b'keep')

    def test_invalid_policy_fail_closed(self):
        self.grace_off();p=self.seed()
        self.store.path.write_text('{"policy":{},"pins":"broken","grace_until":0,"last_cleanup":null}')
        self.assertEqual(self.client.get('/api/storage').status_code,409)
        self.store.tick();self.assertTrue((self.project/p).exists())
        r=self.client.post('/api/projects',data={'config':'{}'},files={'video':('x.mp4',b'abc')})
        self.assertEqual(r.status_code,409,r.text)

    def test_quota_and_upload_limit(self):
        total=self.store.inventory(True)['total_bytes']
        self.policy(limit_bytes=total+MiB)
        before=set(self.project.iterdir())
        r=self.client.post('/api/projects',data={'config':json.dumps({'product':'p','problem':'x'})},files={'video':('x.mp4',b'abc')})
        self.assertEqual(r.status_code,507,r.text);self.assertEqual(set(self.project.iterdir()),before)
        self.assertFalse(self.store.reservations)
        self.policy(limit_bytes=0)
        with patch.dict(os.environ,{'AAS_UPLOAD_MAX_BYTES':'2'}):
            r=self.client.post('/api/projects',data={'config':json.dumps({'product':'p','problem':'x'})},files={'video':('x.mp4',b'abc')})
        self.assertEqual(r.status_code,413,r.text);self.assertFalse(self.store.reservations)

    def test_atomic_admission_and_release(self):
        total=self.store.inventory(True)['total_bytes'];self.policy(limit_bytes=total+50*MiB)
        def admit(i):
            try:self.store.admit(str(i),30*MiB);return True
            except HTTPException as e:self.assertEqual(e.status_code,507);return False
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(admit,range(2)))
        self.assertEqual(sum(results),1)
        for rid in list(self.store.reservations):self.store.release(rid)
        self.assertFalse(self.store.reservations)

    def test_render_admission_and_policy_api(self):
        p=self.seed('approved',1);row=m.get(p);row.update(cues=[{'start':0,'end':1,'text':'x'}],revision=1,approved_revision=1);m.put(row)
        total=self.store.inventory(True)['total_bytes']
        policy=self.store.read()['policy'];policy['limit_bytes']=total+MiB
        self.assertEqual(self.client.put('/api/storage/policy',json=policy).status_code,200)
        r=self.client.post(f'/api/projects/{p}/render',json={'revision':1})
        self.assertEqual(r.status_code,507,r.text);self.assertEqual(m.get(p)['status'],'approved')

    def test_near_full_scheduler_and_summary(self):
        self.grace_off();p=self.seed();total=self.store.inventory(True)['total_bytes'];self.policy(limit_bytes=total)
        self.assertNotIn('reclaimable_bytes',self.client.get('/api/storage').json());self.assertGreaterEqual(self.preview()['projects']['bytes'],768)
        m.storage_admission_cleanup();self.assertFalse((self.project/p).exists())

    def test_pin_and_policy_do_not_rescan(self):
        self.grace_off();p=self.seed();initial=self.store.inventory(True)
        self.store.last_scan=0
        with patch.object(self.store,'inventory',wraps=self.store.inventory) as inv:
            r=self.client.put(f'/api/projects/{p}/pin',json={'pinned':True})
            self.assertEqual(r.status_code,200,r.text);self.assertTrue(r.json()['pinned']);self.assertEqual(r.json()['bytes'],initial['projects'][p]['bytes'])
            inv.assert_not_called()
            policy={**initial['policy'],'enabled':False}
            r=self.client.put('/api/storage/policy',json=policy)
            self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['policy']['enabled'])
            inv.assert_called_once_with(allow_scan=False)
            self.assertEqual(self.store.last_scan,0)
            r=self.client.put(f'/api/projects/{p}/pin',json={'pinned':False})
            self.assertEqual(r.status_code,200,r.text);self.assertFalse(r.json()['pinned'])
            self.assertGreater(r.json()['expires_at'],time.time())

    def test_ffmpeg_cap_rejects_incomplete(self):
        token=WRITE_BUDGET.set(lambda:8*MiB+100)
        try:
            with self.assertRaises((RuntimeError,ValueError)):
                run_ffmpeg(['-f','lavfi','-i','testsrc=size=128x128:rate=30','-t','2','-c:v','libx264','tiny.mp4'],self.data,2)
        finally:WRITE_BUDGET.reset(token)

if __name__=='__main__':unittest.main()
