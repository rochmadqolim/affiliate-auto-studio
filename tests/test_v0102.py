"""Authenticated per-render deletion and safe preservation of media/metadata."""
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import main as m, production
from tests import test_v080 as fixtures


class RenderDeleteTests(unittest.TestCase):
    setUp=fixtures.ProductionIntegrationTests.setUp
    login=fixtures.ProductionIntegrationTests.login
    seed=fixtures.ProductionIntegrationTests.seed
    state=fixtures.ProductionIntegrationTests.state

    def prepare(self, mode="affiliate", n=2):
        p=fixtures.project(mode=mode,status="rendered",outputs=[fixtures.output(m.now(),sharing=mode=="sharing") for _ in range(n)])
        pid=self.seed(p)
        f=m.folder(pid)
        (f/"prepared.mp4").write_bytes(b"prepared")
        (f/"reviewed.srt").write_text("fixture",encoding="utf-8")
        p=m.get(pid)
        p["visual_revision"]=7
        p["framing_revision"]=2
        for o in p["outputs"]:
            o["folder"]="output-"+o["id"]
            d=m.OUTPUT/o["folder"];d.mkdir()
            (d/"final.mp4").write_bytes(b"final")
            (d/"cover.jpg").write_bytes(b"thumbnail")
            (d/"render_settings.json").write_text("{}")
        m.put(p,record_production=True)
        return m.get(pid)

    def path(self,p,o):
        return "/api/projects/"+p["id"]+"/outputs/"+o["id"]

    def test_single_then_last_preserves_project_publication_and_approval(self):
        for mode in ("affiliate","sharing"):
            p=self.prepare(mode);pid=p["id"];first,second=p["outputs"]
            with m.connect() as con:production.set_publication(con,p,first,True,0)
            route=self.path(p,first)
            if mode=="affiliate":
                self.assertEqual(self.client.delete(route,headers=self.origin).status_code,401)
                self.login()
            before=self.state()
            r=self.client.delete(route,headers=self.origin)
            self.assertEqual(r.status_code,200,r.text)
            self.assertTrue(r.json()["deleted"])
            self.assertEqual(r.json()["cleanup_pending"],[])
            self.assertFalse((m.OUTPUT/first["folder"]).exists())
            self.assertTrue((m.OUTPUT/second["folder"]/"final.mp4").is_file())
            self.assertEqual(m.get(pid)["outputs"],[second])
            self.assertEqual(m.get(pid)["status"],"rendered")
            self.assertEqual(self.client.get(route+"/download").status_code,404)
            self.assertEqual(self.client.delete(route,headers=self.origin).status_code,404)
            r=self.client.delete(self.path(p,second),headers=self.origin)
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["project"]["status"],"approved")
            remaining=m.get(pid)
            self.assertEqual(remaining["outputs"],[])
            for key in ("settings","revision","approved_revision","cues","visual_revision","framing_revision","created_at"):
                self.assertEqual(remaining[key],p[key])
            self.assertEqual((m.folder(pid)/"prepared.mp4").read_bytes(),b"prepared")
            self.assertEqual((m.folder(pid)/"original.mp4").read_bytes(),b"source fixture")
            self.assertEqual((m.folder(pid)/"reviewed.srt").read_text(),"fixture")
            after=self.state()
            for key in ("completed","renders","published","draft"):
                self.assertEqual(after[key],before[key])
            m.init()
            self.assertEqual(self.state()["published"],before["published"])

    def test_can_render_again_without_recounting_completed(self):
        p=self.prepare(mode="sharing",n=1);pid=p["id"]
        self.login()
        self.assertEqual(self.client.delete(self.path(p,p["outputs"][0]),headers=self.origin).status_code,200)
        self.assertEqual(m.get(pid)["approved_revision"],p["revision"])
        def success(prepared,out,*args,**kwargs):
            dest=out/"final.mp4";dest.write_bytes(b"new render fixture");return dest
        with patch.object(m.resources,"guard"),patch.object(m.STORAGE,"check"),patch.object(m.sharing,"render",side_effect=success),patch.object(m,"generate",return_value={}):
            m.render_job(pid)
        q=m.get(pid)
        self.assertEqual(q["status"],"rendered",q["error"])
        self.assertEqual(len(q["outputs"]),1)
        self.assertIsNone(m.public(q)["outputs"][0]["published_at"])
        x=self.state()
        self.assertEqual((x["completed"],x["renders"],x["published"]),(1,2,0))

    def test_lease_another_device_and_request_guard(self):
        p=self.prepare();pid=p["id"];first,second=p["outputs"]
        route=self.path(p,first)
        self.login()
        other=TestClient(m.app,base_url="http://127.0.0.1:8765",client=("127.0.0.1",23457),follow_redirects=False)
        self.addCleanup(other.close)
        self.assertEqual(other.post("/auth/login",data={"pin":"591472"},headers=self.origin).status_code,303)
        lease=route+"/output-view/"+"a"*32
        self.assertEqual(other.post(lease,headers=self.origin).status_code,200)
        self.assertEqual(self.client.delete(route,headers=self.origin).status_code,409)
        # Other output stays individually removable despite the preview.
        self.assertEqual(self.client.delete(self.path(p,second),headers=self.origin).status_code,200)
        self.assertTrue((m.OUTPUT/first["folder"]).exists())
        self.assertEqual(other.delete(lease,headers=self.origin).status_code,200)
        m.STORAGE.begin(pid)
        try:self.assertEqual(self.client.delete(route,headers=self.origin).status_code,409)
        finally:m.STORAGE.end(pid)
        self.assertEqual(other.post(lease,headers=self.origin).status_code,200)
        # Disconnected/suspended browsers cannot hold an output forever.
        for k in m.STORAGE.output_views:m.STORAGE.output_views[k]=0
        self.assertEqual(self.client.delete(route,headers=self.origin).status_code,200)
        self.assertEqual(other.post(lease,headers=self.origin).status_code,404)

    def test_pinned_busy_shared_unsafe_and_missing(self):
        p=self.prepare();pid=p["id"];first,second=p["outputs"];route=self.path(p,first)
        self.login()
        self.assertEqual(self.client.put("/api/projects/"+pid+"/pin",json={"pinned":True},headers=self.origin).status_code,200)
        self.assertEqual(self.client.delete(route,headers=self.origin).status_code,409)
        self.assertEqual(self.client.put("/api/projects/"+pid+"/pin",json={"pinned":False},headers=self.origin).status_code,200)
        m.update(pid,status="rendering")
        self.assertEqual(self.client.delete(route,headers=self.origin).status_code,409)
        m.update(pid,status="rendered")
        other=fixtures.project(status="rendered",outputs=[{**first,"id":"different"}])
        self.seed(other)
        self.assertEqual(self.client.delete(route,headers=self.origin).status_code,409)
        self.assertTrue((m.OUTPUT/first["folder"]).exists())
        q=m.get(pid);q["outputs"][1]["folder"]=first["folder"];m.put(q)
        self.assertEqual(self.client.delete(self.path(p,second),headers=self.origin).status_code,409)
        q=m.get(pid);q["outputs"][1]["folder"]="../projects";m.put(q)
        self.assertEqual(self.client.delete(self.path(p,second),headers=self.origin).status_code,409)
        q=m.get(pid);q["outputs"][1]["folder"]="missing-folder";m.put(q)
        self.assertEqual(self.client.delete(self.path(p,second),headers=self.origin).status_code,200)
        self.assertTrue((m.folder(pid)/"original.mp4").exists())

    def test_failed_commit_restores_folder_and_metadata(self):
        p=self.prepare(n=1);o=p["outputs"][0];route=self.path(p,o)
        self.login()
        with patch.object(production,"record_project",side_effect=sqlite3.OperationalError("fixture")):
            r=self.client.delete(route,headers=self.origin)
        self.assertEqual(r.status_code,409,r.text)
        self.assertEqual(m.get(p["id"]),p)
        self.assertEqual((m.OUTPUT/o["folder"]/"final.mp4").read_bytes(),b"final")
        self.assertEqual(list(m.OUTPUT.glob(".aas-delete-*")),[])
        self.assertEqual(self.state()["renders"],1)

    def test_cleanup_failure_reported_after_successful_commit(self):
        p=self.prepare(n=1);o=p["outputs"][0];route=self.path(p,o)
        self.login()
        with patch.object(m.shutil,"rmtree",side_effect=OSError("fixture")):
            r=self.client.delete(route,headers=self.origin)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(len(r.json()["cleanup_pending"]),1)
        self.assertEqual(len(m.get(p["id"])["outputs"]),0)
        self.assertFalse((m.OUTPUT/o["folder"]).exists())
        self.assertEqual(list(m.OUTPUT.glob(".aas-delete-*")),[Path(r.json()["cleanup_pending"][0])])
        self.assertEqual(self.state()["renders"],1)

if __name__=="__main__":unittest.main()
