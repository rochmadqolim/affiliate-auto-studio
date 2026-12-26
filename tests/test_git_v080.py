"""Test the actual incremental bundle against v0.7.2 and source-only rollback."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(json.loads((ROOT/"release.json").read_text())["tag"]=="v0.8.0","Release-specific fixture")
class GitUpgrade(unittest.TestCase):
    def test_upgrade_backfill_rollback_and_reupgrade(self):
        bundle=os.environ.get("AAS_RELEASE_BUNDLE")
        if not bundle:self.skipTest("Set AAS_RELEASE_BUNDLE to the tested v0.8.0 bundle.")
        bundle=str(Path(bundle).resolve())
        with tempfile.TemporaryDirectory(prefix="aas-v080-") as tmp:
            root=Path(tmp);client=root/"client"
            def run(cwd,*args,env=None):
                r=subprocess.run(args,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
                self.assertEqual(r.returncode,0,r.stdout);return r.stdout.strip()
            def git(cwd,*args):return run(cwd,"git",*args)
            git(root,"clone","--no-local","--single-branch","--branch","v0.7.2",str(ROOT),str(client))
            base=git(client,"rev-parse","HEAD")
            git(client,"switch","-c","main")
            git(client,"bundle","verify",bundle)
            env={**os.environ,"AAS_DATA_DIR":str(client),"AAS_MODELS_DIR":str(client/"models"),"AAS_PORT":"19763"}
            seed="""from backend import main as m
assert m.health()["version"]=="0.7.2"
for pid,done in (("a"*32,True),("b"*32,False)):
    records=[dict(id="legacy-output",folder=pid,created_at=m.now())] if done else []
    p=dict(id=pid,created_at=m.now(),settings=m.SharingSettings(sharing_title="Legacy",product="Legacy").model_dump(),original_name="source.mp4",original_file="original.mp4",status="rendered" if done else "approved",stage="done" if done else "review",progress=100,message="old",error=None,duration=45.,cues=[],revision=0,approved_revision=None,subtitle_source=None,outputs=records)
    m.folder(pid).mkdir();(m.folder(pid)/"original.mp4").write_bytes(b"legacy media");m.put(p)
    if done:
        o=m.OUTPUT/pid;o.mkdir();(o/"final.mp4").write_bytes(b"legacy output")
"""
            run(client,sys.executable,"-c",seed,env=env)
            with sqlite3.connect(client/"studio.sqlite3") as con:
                con.execute("CREATE TABLE sentinel(x TEXT)");con.execute("INSERT INTO sentinel VALUES ('unchanged')")
            config=client/".env.aas";config.write_bytes((client/".env.example").read_bytes());before=config.read_bytes()
            old_origin=git(client,"remote","get-url","origin")
            def update():
                try:
                    git(client,"remote","set-url","origin",bundle)
                    result=run(client,sys.executable,"tools/git_update.py","update","--tag","v0.8.0",env=env)
                    self.assertIn("Update sukses: v0.7.2 -> v0.8.0",result)
                finally:git(client,"remote","set-url","origin",old_origin)
                self.assertEqual(git(client,"rev-parse","HEAD"),git(ROOT,"rev-parse","v0.8.0"))
            update()
            check="""from backend import main as m,production
assert m.health()["version"]=="0.8.0"
with m.connect() as con:
    x=production.overview(con,"month","all")
assert (x["draft"],x["completed"],x["renders"])==(1,1,1),x
assert (m.folder("a"*32)/"original.mp4").read_bytes()==b"legacy media"
assert (m.OUTPUT/("a"*32)/"final.mp4").read_bytes()==b"legacy output"
"""
            run(client,sys.executable,"-c",check,env=env)
            # New records are written, then the historical project is deleted.
            modify="""from backend import main as m,production
p=m.get("b"*32)
p["outputs"]=[dict(id="new-output",created_at=m.now(),folder="fixture-new"),dict(id="rerender",created_at=m.now(),folder="fixture-rerender")]
p["status"]="rendered";m.put(p,record_production=True)
m.delete_project("a"*32,True)
with m.connect() as con:
    x=production.overview(con,"month","all")
assert (x["draft"],x["completed"],x["renders"],x["rerenders"])==(0,2,3,1),x
"""
            run(client,sys.executable,"-c",modify,env=env)
            run(client,sys.executable,"tools/git_update.py","rollback",env=env)
            self.assertEqual(git(client,"rev-parse","HEAD"),base)
            run(client,sys.executable,"-c",'from backend import main as m; assert m.health()["version"]=="0.7.2"; assert len(m.get("b"*32)["outputs"])==2',env=env)
            self.assertEqual(config.read_bytes(),before)
            with sqlite3.connect(client/"studio.sqlite3") as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM production_renders").fetchone()[0],3)
                self.assertEqual(con.execute("SELECT x FROM sentinel").fetchone()[0],"unchanged")
            update()
            run(client,sys.executable,"-c",'''from backend import main as m,production
with m.connect() as con:
    x=production.overview(con,"month","all")
assert (x["draft"],x["completed"],x["renders"],x["rerenders"])==(0,2,3,1),x
assert (m.folder("b"*32)/"original.mp4").read_bytes()==b"legacy media"
assert not m.folder("a"*32).exists()
''',env=env)
            self.assertEqual(config.read_bytes(),before)

if __name__=="__main__":unittest.main()
