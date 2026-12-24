"""Exercise real v0.6.1 updater, v0.6.2 updater, retention and rollback.
Only disposable clones/fixture release refs are modified. Run from a v0.6.2
commit whose parent is the migrated v0.6.1 baseline.
"""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BASE='2952821ba6d43706711ae015a73675b73e264d9c'

@unittest.skipUnless(json.loads((ROOT/'release.json').read_text())['tag']=='v0.6.2', 'Release-specific Git integration fixture')
class GitUpgrade(unittest.TestCase):
    def test_update_retention_and_rollback(self):
        with tempfile.TemporaryDirectory(prefix='aas-v062-git-') as d:
            r=Path(d);origin=r/'origin';client=r/'client'
            def run(cwd,*args,env=None):
                p=subprocess.run(args,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
                self.assertEqual(p.returncode,0,p.stdout)
                return p.stdout.strip()
            def git(cwd,*args):return run(cwd,'git','-c','commit.gpgsign=false',*args)
            git(r,'clone','--no-local',str(ROOT),str(origin))
            release=git(origin,'rev-parse','HEAD')
            self.assertEqual(git(origin,'rev-parse','HEAD^'),BASE)
            git(origin,'tag','-f','v0.6.2',release)
            git(origin,'tag','-f','v0.6.1',BASE)
            git(r,'clone','--no-local',str(origin),str(client))
            git(client,'switch','-C','main',BASE)
            env={**os.environ,'AAS_DATA_DIR':str(client),'AAS_MODELS_DIR':str(client/'models'),'AAS_PORT':'19762'}
            run(client,sys.executable,'-c','from backend.main import health;assert health()["version"]=="0.6.1"',env=env)
            db=client/'studio.sqlite3'
            with sqlite3.connect(db) as con:
                con.execute('CREATE TABLE sentinel(x TEXT)');con.execute("INSERT INTO sentinel VALUES ('unchanged')")
            project=client/'projects'/'sentinel.bin';project.write_bytes(b'personal fixture')
            gitroot=client/'patch_backups/git-updates';gitroot.mkdir(parents=True)
            migration=gitroot/'20261224T010101000000Z-migration';migration.mkdir()
            # First upgrade uses the already-running old updater.
            run(client,sys.executable,'tools/git_update.py','update',env=env)
            self.assertEqual(git(client,'rev-parse','HEAD'),release)
            first=json.loads((gitroot/'last-update.json').read_text())['backup']
            self.assertTrue(Path(first).is_dir())
            run(client,sys.executable,'tools/git_update.py','rollback',env=env)
            self.assertEqual(git(client,'rev-parse','HEAD'),BASE)
            run(client,sys.executable,'tools/git_update.py','update',env=env)
            # Add a pinned older backup and several completed old Git backup refs.
            old=[]
            for i in range(4):
                p=gitroot/f'20261224T020202{i:06d}Z-update';p.mkdir()
                (p/'studio.sqlite3').write_bytes(b'old fixture')
                git(client,'update-ref','refs/aas/backups/'+p.name,BASE)
                old.append(p)
            (old[0]/'.pinned').touch()
            # A fixture-only subsequent compatible release; no real v0.6.3 published.
            for rel in ('backend/main.py','backend/launch.py','frontend/package.json','frontend/package-lock.json','release.json'):
                f=origin/rel;f.write_text(f.read_text().replace('0.6.2','0.6.3'))
            git(origin,'add','backend/main.py','backend/launch.py','frontend/package.json','frontend/package-lock.json','release.json')
            git(origin,'-c','user.name=Fixture','-c','user.email=fixture@local.invalid','commit','-m','fixture v0.6.3')
            git(origin,'tag','v0.6.3')
            update=run(client,sys.executable,'tools/git_update.py','update',env=env)
            self.assertIn('Git backup cleanup:',update)
            self.assertTrue(old[0].exists() and migration.exists())
            self.assertTrue(all(not p.exists() for p in old[1:]))
            for p in old: self.assertEqual(git(client,'rev-parse','refs/aas/backups/'+p.name),BASE)
            state=json.loads((gitroot/'last-update.json').read_text())
            self.assertTrue(Path(state['backup']).is_dir())
            self.assertFalse((gitroot/'pending.json').exists())
            run(client,sys.executable,'tools/git_update.py','rollback',env=env)
            self.assertEqual(git(client,'rev-parse','HEAD'),release)
            with sqlite3.connect(db) as con:self.assertEqual(con.execute('SELECT x FROM sentinel').fetchone()[0],'unchanged')
            self.assertEqual(project.read_bytes(),b'personal fixture')

if __name__=='__main__':unittest.main()
