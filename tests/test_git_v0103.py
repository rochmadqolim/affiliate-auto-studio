"""Real incremental update, rollback, re-upgrade: unchanged project/auth data."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

@unittest.skipUnless(json.loads((ROOT/"release.json").read_text())["tag"]=="v0.10.3","Release-specific fixture")
class GitUpgrade(unittest.TestCase):
    def test_bundle_roundtrip_preserves_project_and_device_policy(self):
        bundle=os.environ.get("AAS_RELEASE_BUNDLE")
        if not bundle:self.skipTest("Set AAS_RELEASE_BUNDLE to the verified v0.10.3 bundle.")
        bundle=str(Path(bundle).resolve())
        with tempfile.TemporaryDirectory(prefix="aas-v0103-git-") as temp:
            root=Path(temp);client=root/"client"
            def run(cwd,*args,env=None):
                r=subprocess.run(args,cwd=cwd,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=120)
                self.assertEqual(r.returncode,0,r.stdout);return r.stdout.strip()
            def git(cwd,*args):return run(cwd,"git",*args)
            git(root,"clone","--no-local","--single-branch","--branch","v0.10.2",str(ROOT),str(client))
            git(client,"switch","-c","main");base=git(client,"rev-parse","HEAD")
            git(client,"bundle","verify",bundle)
            env={**os.environ,"AAS_DATA_DIR":str(client),"AAS_MODELS_DIR":str(client/"models"),"AAS_PORT":"19764"}
            seed="""
from pathlib import Path
from backend import main as m, secure_auth as sa, processing_recovery as rec
assert m.health()["version"]=="0.10.2"
auth=sa.AuthStore(Path("secure_access/auth.sqlite3"));auth.set_pin("591472")
status,t=auth.login("591472","127.0.0.1",True);assert status=="ok"
auth.set_limit(t,4);Path("secure_access/test-fixture.txt").write_text(t)
p=dict(id="a"*32,created_at=m.now(),settings=m.SharingSettings(sharing_title="Fixture").model_dump(),
       original_name="source.mp4",original_file="original.mp4",status="rendered",stage="done",progress=100,
       message="old",error=None,duration=45.,cues=[dict(start=.5,end=2.,text="Terima kasih sudah menonton",words=[])],
       revision=3,approved_revision=3,subtitle_source="whisper",outputs=[dict(id="rendered",folder="fixture",created_at=m.now())])
f=m.folder(p["id"]);f.mkdir()
(f/"original.mp4").write_bytes(b"fixture media");(f/"prepared.mp4").write_bytes(b"prepared fixture")
p["settings"]["video_cover"]=dict(enabled=True,type="motion",duration=1.5,transition="fade")
p["thumbnail_revision"]=5
m.put(p,record_production=True);m.save_review_files(p,original=True);rec.record_transcript(p,f,p["cues"],"")
d=m.OUTPUT/"fixture";d.mkdir();(d/"final.mp4").write_bytes(b"fixture render");(d/"cover.jpg").write_bytes(b"fixture thumbnail")
m.output_publication(p["id"],"rendered",m.PublicationRequest(published=True,publication_revision=0))
import copy
q=copy.deepcopy(p);q["id"]="b"*32;q["settings"]=m.Settings(product="Old affiliate",problem="Test").model_dump();q["outputs"]=[];q["status"]="approved"
g=m.folder(q["id"]);g.mkdir();(g/"prepared.mp4").write_bytes(b"second fixture")
m.put(q)
m.save_framing(q["id"],m.FramingRequest(revision=3,framing_revision=0,framing=dict(scale=130,x=15,y=-5)))
"""
            run(client,sys.executable,"-c",seed,env=env)
            config=client/".env.aas";config.write_bytes((client/".env.example").read_bytes());before=config.read_bytes()
            old_origin=git(client,"remote","get-url","origin")
            def update():
                try:
                    git(client,"remote","set-url","origin",bundle)
                    result=run(client,sys.executable,"tools/git_update.py","update","--tag","v0.10.3",env=env)
                    self.assertIn("Update sukses: v0.10.2 -> v0.10.3",result)
                finally:git(client,"remote","set-url","origin",old_origin)
                self.assertEqual(git(client,"rev-parse","HEAD"),git(ROOT,"rev-parse","v0.10.3"))
            check="""
from pathlib import Path
from backend import main as m, secure_auth as sa, processing_recovery as rec, production
from engine.subtitles import srt_text
assert m.health()["version"]==VERSION
p=m.get("a"*32);f=m.folder(p["id"])
assert p["revision"]==p["approved_revision"]==3 and p["status"] in ("rendered","approved")
assert p["cues"][0]["text"]=="Terima kasih sudah menonton"
assert (f/"reviewed.srt").read_text(encoding="utf-8")==srt_text(p["cues"])
assert (f/"original.mp4").read_bytes()==b"fixture media"
assert (f/"prepared.mp4").read_bytes()==b"prepared fixture"
assert rec.load_transcript(p,f,45.,"")== (None if VERSION=="0.10.3" else p["cues"])
assert p["thumbnail_revision"]==5 and p["settings"]["video_cover"]==dict(enabled=True,type="motion",duration=1.5,transition="fade")
auth=sa.AuthStore(Path("secure_access/auth.sqlite3"));t=Path("secure_access/test-fixture.txt").read_text()
assert auth.check(t) and auth.devices(t)["limit"]==4 and auth.devices(t)["used"]==1
with m.connect() as con:
    x=production.overview(con,"month","all")
    assert (x["completed"],x["renders"],x["published"])==(1,1,1)
"""
            def verify(new):
                run(client,sys.executable,"-c",f"VERSION={'0.10.3' if new else '0.10.2'!r}\n"+check,env=env)
            verify(False);update();verify(True)
            run(client,sys.executable,"-c",'''from backend import main as m
from engine import subtitle_studio as studio
assert m.public(m.get("a"*32))["outputs"][0]["published_at"]
assert (m.OUTPUT/"fixture"/"final.mp4").is_file()
q=m.get("b"*32)
assert q["approved_revision"]==3 and q["revision"]==3
studio.save_config(q["settings"],{**studio.default_style(),"chunk":2});m.put(q)
r=m.resegment_review(q["id"],m.Approval(revision=3))
assert r["revision"]==4 and r["approved_revision"] is None
assert [len(c["text"].split()) for c in r["cues"]]==[2,2]
assert all(w["estimated"] for c in r["cues"] for w in c["words"])
assert len(r["transcript_backups"])==1
''',env=env)
            run(client,sys.executable,"tools/git_update.py","rollback",env=env)
            self.assertEqual(git(client,"rev-parse","HEAD"),base);verify(False)
            run(client,sys.executable,"-c",'''from backend import main as m
q=m.get("b"*32)
assert q["revision"]==4 and q["approved_revision"] is None
assert [len(c["text"].split()) for c in q["cues"]]==[2,2]
assert all(w["estimated"] for c in q["cues"] for w in c["words"])
assert m.get_framing("b"*32)==dict(framing=dict(scale=130,x=15,y=-5),framing_revision=1)
assert (m.OUTPUT/"fixture"/"final.mp4").is_file()
''',env=env)
            update();verify(True)
            run(client,sys.executable,"-c",'''from backend import main as m
p=m.get("b"*32)
assert m.resegment_review(p["id"],m.Approval(revision=4))["revision"]==4
assert m.public(m.get("a"*32))["outputs"][0]["published_at"]
assert (m.OUTPUT/"fixture"/"final.mp4").is_file()
''',env=env)
            self.assertEqual(config.read_bytes(),before)

if __name__=="__main__":unittest.main()
