"""Run from committed v0.7.1: real v0.7.0 updater and rollback on disposable clone."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BASE='1f42b90a40647d8d4db5c485102b2760aa741b66'

@unittest.skipUnless(json.loads((ROOT/'release.json').read_text())['tag']=='v0.7.1', 'Release-specific Git integration fixture')
class GitUpgrade(unittest.TestCase):
    def test_update_and_rollback(self):
        with tempfile.TemporaryDirectory(prefix='aas-v071-') as td:
            r=Path(td);origin=r/'origin';client=r/'client'
            def run(cwd,*args,env=None):
                p=subprocess.run(args,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
                self.assertEqual(p.returncode,0,p.stdout);return p.stdout.strip()
            def git(cwd,*args):return run(cwd,'git',*args)
            git(r,'clone','--no-local',str(ROOT),str(origin))
            head=git(origin,'rev-parse','HEAD')
            self.assertEqual(git(origin,'rev-parse','HEAD^'),BASE)
            git(origin,'tag','-f','v0.7.1',head)
            git(r,'clone','--no-local',str(origin),str(client));git(client,'switch','-C','main',BASE)
            env={**os.environ,'AAS_DATA_DIR':str(client),'AAS_MODELS_DIR':str(client/'models'),'AAS_PORT':'19763'}
            run(client,sys.executable,'-c','from backend.main import health;assert health()["version"]=="0.7.0"',env=env)
            with sqlite3.connect(client/'studio.sqlite3') as con:
                con.execute('CREATE TABLE sentinel(x TEXT)');con.execute("INSERT INTO sentinel VALUES ('unchanged')")
            project=client/'projects'/'sentinel.bin';project.write_bytes(b'fixture project')
            config=client/'.env.aas';config.write_bytes((client/'.env.example').read_bytes())
            config_before=config.read_bytes()
            backup=client/'patch_backups/v0.2.0-20261219-120000-000001';(backup/'source/backend').mkdir(parents=True)
            (backup/'source/backend/main.py').write_bytes(b'fixture')
            (backup/'records.json').write_text(json.dumps({'backend/main.py':True}))
            with sqlite3.connect(backup/'studio.sqlite3') as con:
                con.execute('CREATE TABLE fixture(x TEXT)')
            (backup/'visual_templates.json').write_text('{}')
            transition=client/'patch_backups/v0.6.0-20261224-120000-000001';transition.mkdir()
            legacy_code='from backend import main; p=dict(id="a"*32,created_at=main.now(),settings=main.SharingSettings(sharing_title="Legacy",product="Legacy").model_dump(),original_name="source.mp4",original_file="original.mp4",status="error",stage="transcribe",progress=55,message="old",error="RAM tersedia 1195 MB; small-id memerlukan ruang kerja awal sekitar 1250 MB. Tutup aplikasi yang tidak diperlukan, lalu coba lagi. Project tetap disimpan.",duration=None,cues=[],revision=0,approved_revision=None,subtitle_source=None,outputs=[]); main.folder(p["id"]).mkdir(); (main.folder(p["id"])/"original.mp4").write_bytes(b"legacy media"); main.put(p)'
            run(client,sys.executable,'-c',legacy_code,env=env)
            result=run(client,sys.executable,'tools/git_update.py','update',env=env)
            self.assertIn('Update sukses: v0.7.0 -> v0.7.1',result)
            self.assertEqual(git(client,'rev-parse','HEAD'),head)
            check='from backend import main; p=main.get("a"*32); assert main.public(p,1600*1024**2)["status"]=="ready_to_retry"; assert p["status"]=="error" and "1195" in p["error"]'
            run(client,sys.executable,'-c',check,env=env)
            self.assertTrue(backup.exists()) # Never auto-delete legacy on update.
            code='from pathlib import Path; from tools import backup_management as b; r=Path.cwd(); p=b.legacy_preview(r); assert p["count"]==1,p; assert b.legacy_cleanup(r,p["token"])["deleted"]==1'
            run(client,sys.executable,'-c',code,env=env)
            self.assertFalse(backup.exists());self.assertTrue(transition.exists())
            state=json.loads((client/'patch_backups/git-updates/last-update.json').read_text())
            self.assertTrue(Path(state['backup']).is_dir())
            run(client,sys.executable,'tools/git_update.py','rollback',env=env)
            self.assertEqual(git(client,'rev-parse','HEAD'),BASE)
            self.assertEqual(project.read_bytes(),b'fixture project')
            run(client,sys.executable,'-c','from backend import main; p=main.get("a"*32); assert p["status"]=="error" and "1195" in p["error"]',env=env)
            self.assertEqual(config.read_bytes(),config_before)
            with sqlite3.connect(client/'studio.sqlite3') as con:self.assertEqual(con.execute('SELECT x FROM sentinel').fetchone()[0],'unchanged')

if __name__=='__main__':unittest.main()
