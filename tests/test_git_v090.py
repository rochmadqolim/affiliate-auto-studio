"""Verify real incremental bundle with v0.8.0 updater and old auth store."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(json.loads((ROOT/"release.json").read_text())["tag"]=="v0.9.0","Release-specific fixture")
class GitUpgrade(unittest.TestCase):
    def test_upgrade_rollback_reupgrade_preserves_auth_schema_and_data(self):
        bundle=os.environ.get("AAS_RELEASE_BUNDLE")
        if not bundle:self.skipTest("Set AAS_RELEASE_BUNDLE to the verified v0.9.0 bundle.")
        bundle=str(Path(bundle).resolve())
        with tempfile.TemporaryDirectory(prefix="aas-v090-") as tmp:
            root=Path(tmp);client=root/"client"
            def run(cwd,*args,env=None):
                r=subprocess.run(args,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
                self.assertEqual(r.returncode,0,r.stdout);return r.stdout.strip()
            def git(cwd,*args):return run(cwd,"git",*args)
            git(root,"clone","--no-local","--single-branch","--branch","v0.8.0",str(ROOT),str(client))
            base=git(client,"rev-parse","HEAD")
            git(client,"switch","-c","main")
            git(client,"bundle","verify",bundle)
            env={**os.environ,"AAS_DATA_DIR":str(client),"AAS_MODELS_DIR":str(client/"models"),"AAS_PORT":"19763"}
            # Dummy test tokens only, in the disposable clone's ignored folder.
            seed="""from pathlib import Path
import json
from backend import main as m, secure_auth as sa
assert m.health()["version"]=="0.8.0"
auth=sa.AuthStore(Path("secure_access/auth.sqlite3"));auth.set_pin("591472")
a=auth.login("591472","127.0.0.1",True)[1];b=auth.login("591472","127.0.0.1",True)[1]
Path("secure_access/test-fixture.json").write_text(json.dumps([a,b]))
p=dict(id="a"*32,created_at=m.now(),settings=m.SharingSettings(sharing_title="Fixture",product="Fixture").model_dump(),original_name="source.mp4",original_file="original.mp4",status="rendered",stage="done",progress=100,message="old",error=None,duration=45.,cues=[],revision=0,approved_revision=None,subtitle_source=None,outputs=[dict(id="rendered",folder="fixture",created_at=m.now())])
m.folder(p["id"]).mkdir();(m.folder(p["id"])/"original.mp4").write_bytes(b"fixture media");m.put(p,record_production=True)
"""
            run(client,sys.executable,"-c",seed,env=env)
            config=client/".env.aas";config.write_bytes((client/".env.example").read_bytes());before=config.read_bytes()
            old_origin=git(client,"remote","get-url","origin")
            def update():
                try:
                    git(client,"remote","set-url","origin",bundle)
                    result=run(client,sys.executable,"tools/git_update.py","update","--tag","v0.9.0",env=env)
                    self.assertIn("Update sukses: v0.8.0 -> v0.9.0",result)
                finally:git(client,"remote","set-url","origin",old_origin)
                self.assertEqual(git(client,"rev-parse","HEAD"),git(ROOT,"rev-parse","v0.9.0"))
            update()
            check="""from pathlib import Path
import json
from backend import main as m, secure_auth as sa, production
assert m.health()["version"]=="0.9.0"
auth=sa.AuthStore(Path("secure_access/auth.sqlite3"))
tokens=json.loads(Path("secure_access/test-fixture.json").read_text())
assert all(auth.check(t) for t in tokens)
x=auth.devices(tokens[0],True);assert (x["used"],x["limit"])==(2,3) and len(x["devices"])==2
auth.set_limit(tokens[0],4)
_,c=auth.login("591472","127.0.0.1",True)
Path("secure_access/test-fixture.json").write_text(json.dumps(tokens+[c]))
with m.connect() as con:
    assert production.overview(con,"month","all")["renders"]==1
assert (m.folder("a"*32)/"original.mp4").read_bytes()==b"fixture media"
"""
            run(client,sys.executable,"-c",check,env=env)
            run(client,sys.executable,"tools/git_update.py","rollback",env=env)
            self.assertEqual(git(client,"rev-parse","HEAD"),base)
            # Old implementation still accepts its original four-column insert.
            old="""from pathlib import Path
import json
from backend import main as m,secure_auth as sa
assert m.health()["version"]=="0.8.0"
p=Path("secure_access/test-fixture.json")
tokens=json.loads(p.read_text());auth=sa.AuthStore(Path("secure_access/auth.sqlite3"))
assert all(auth.check(t) for t in tokens)
status,d=auth.login("591472","127.0.0.1",True);assert status=="ok"
p.write_text(json.dumps(tokens+[d]))
"""
            run(client,sys.executable,"-c",old,env=env)
            with sqlite3.connect(client/"secure_access/auth.sqlite3") as con:
                self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(sessions)")],["token","expires","seen","idle"])
                self.assertEqual(con.execute("SELECT max_sessions FROM device_policy").fetchone()[0],4)
            update()
            recheck="""from pathlib import Path
import json
from backend import main as m,secure_auth as sa,production
tokens=json.loads(Path("secure_access/test-fixture.json").read_text())
auth=sa.AuthStore(Path("secure_access/auth.sqlite3"))
assert all(auth.check(t) for t in tokens)
x=auth.devices(tokens[0],True)
assert (x["used"],x["limit"])==(4,4) and len(x["devices"])==4
assert auth.login("591472","127.0.0.1",True)[0]=="full"
new=auth.rotate_pin()
assert not any(auth.check(t) for t in tokens)
status,t=auth.login(new,"127.0.0.1",True)
assert status=="ok" and auth.devices(t)["limit"]==4
with m.connect() as con:assert production.overview(con,"month","all")["renders"]==1
assert (m.folder("a"*32)/"original.mp4").read_bytes()==b"fixture media"
"""
            run(client,sys.executable,"-c",recheck,env=env)
            self.assertEqual(config.read_bytes(),before)

if __name__=="__main__":unittest.main()
