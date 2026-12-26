"""Verify the actual incremental Git bundle, v0.7.1 updater and rollback."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(json.loads((ROOT/"release.json").read_text())["tag"]=="v0.7.2","Release-specific fixture")
class GitUpgrade(unittest.TestCase):
    def test_bundle_update_and_rollback(self):
        bundle=os.environ.get("AAS_RELEASE_BUNDLE")
        if not bundle:self.skipTest("Set AAS_RELEASE_BUNDLE to the verified v0.7.2 bundle.")
        bundle=str(Path(bundle).resolve())
        with tempfile.TemporaryDirectory(prefix="aas-v072-") as tmp:
            root=Path(tmp);client=root/"client"
            def run(cwd,*args,env=None):
                r=subprocess.run(args,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
                self.assertEqual(r.returncode,0,r.stdout);return r.stdout.strip()
            def git(cwd,*args):return run(cwd,"git",*args)
            git(root,"clone","--no-local","--single-branch","--branch","v0.7.1",str(ROOT),str(client))
            base=git(client,"rev-parse","HEAD")
            git(client,"switch","-c","main")
            git(client,"bundle","verify",bundle)
            env={**os.environ,"AAS_DATA_DIR":str(client),"AAS_MODELS_DIR":str(client/"models"),"AAS_PORT":"19763"}
            legacy='from backend import main as m; assert m.health()["version"]=="0.7.1"; p=dict(id="a"*32,created_at=m.now(),settings=m.SharingSettings(sharing_title="Legacy",product="Legacy").model_dump(),original_name="source.mp4",original_file="original.mp4",status="error",stage="transcribe",progress=55,message="old",error="old",duration=61.,cues=[],revision=0,approved_revision=None,subtitle_source=None,outputs=[]); m.folder(p["id"]).mkdir(); (m.folder(p["id"])/"original.mp4").write_bytes(b"legacy media"); m.put(p)'
            run(client,sys.executable,"-c",legacy,env=env)
            with sqlite3.connect(client/"studio.sqlite3") as con:
                con.execute("CREATE TABLE sentinel(x TEXT)");con.execute("INSERT INTO sentinel VALUES ('unchanged')")
            config=client/".env.aas";config.write_bytes((client/".env.example").read_bytes());before=config.read_bytes()
            old_origin=git(client,"remote","get-url","origin")
            try:
                git(client,"remote","set-url","origin",bundle)
                result=run(client,sys.executable,"tools/git_update.py","update","--tag","v0.7.2",env=env)
                self.assertIn("Update sukses: v0.7.1 -> v0.7.2",result)
            finally:git(client,"remote","set-url","origin",old_origin)
            self.assertEqual(git(client,"rev-parse","HEAD"),git(ROOT,"rev-parse","v0.7.2"))
            check='from backend import main as m; p=m.get("a"*32); assert p["duration"]==61 and p["status"]=="error"; assert (m.folder(p["id"])/"original.mp4").read_bytes()==b"legacy media"; assert m.health()["version"]=="'
            run(client,sys.executable,"-c",check+'0.7.2"',env=env)
            run(client,sys.executable,"tools/git_update.py","rollback",env=env)
            self.assertEqual(git(client,"rev-parse","HEAD"),base)
            run(client,sys.executable,"-c",check+'0.7.1"',env=env)
            self.assertEqual(config.read_bytes(),before)
            with sqlite3.connect(client/"studio.sqlite3") as con:self.assertEqual(con.execute("SELECT x FROM sentinel").fetchone()[0],"unchanged")

if __name__=="__main__":unittest.main()
