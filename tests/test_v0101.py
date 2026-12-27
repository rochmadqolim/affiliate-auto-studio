"""Per-output publication, multi-device API, retained statistics and rollback-safe schema."""
import json
import unittest
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient
from backend import main as m, production
from tests import test_v080 as fixtures


class PublishingTests(unittest.TestCase):
    setUp = fixtures.ProductionIntegrationTests.setUp
    login = fixtures.ProductionIntegrationTests.login
    seed = fixtures.ProductionIntegrationTests.seed
    state = fixtures.ProductionIntegrationTests.state

    def test_two_devices_per_output_undo_and_independent_editing(self):
        p = fixtures.project(status="rendered",outputs=[fixtures.output(m.now()),fixtures.output(m.now())])
        pid = self.seed(p)
        m.init()
        before = m.get(pid)
        key = "/api/projects/"+pid+"/outputs/"
        first,second = [o["id"] for o in p["outputs"]]
        path = key+first+"/publication"
        data = dict(published=True,publication_revision=0)
        self.assertEqual(self.client.put(path,json=data,headers=self.origin).status_code,401)
        self.login()
        other=TestClient(m.app,base_url="http://127.0.0.1:8765",client=("127.0.0.1",23457),follow_redirects=False)
        self.addCleanup(other.close)
        self.assertEqual(other.post("/auth/login",data={"pin":"591472"},headers=self.origin).status_code,303)
        self.assertEqual(self.client.put(path,json=data,headers={"origin":"https://not-allowed.invalid"}).status_code,403)
        self.assertEqual(self.client.put(path,json=dict(published="true",publication_revision=0),headers=self.origin).status_code,422)
        self.assertEqual(self.client.put(key+"missing/publication",json=data,headers=self.origin).status_code,404)
        self.assertEqual(self.state()["published"],0)
        res=self.client.put(path,json=data,headers=self.origin)
        self.assertEqual(res.status_code,200,res.text)
        state=res.json()
        self.assertTrue(state["published_at"])
        self.assertEqual(state["publication_revision"],1)
        view=other.get("/api/projects").json()[0]["outputs"]
        self.assertEqual(view[0]["published_at"],state["published_at"])
        self.assertIsNone(view[1]["published_at"])
        self.assertEqual(m.get(pid),before)
        self.assertEqual(other.put(path,json=dict(published=True,publication_revision=1),headers=self.origin).json(),state)
        self.assertEqual(other.put(path,json=dict(published=False,publication_revision=0),headers=self.origin).status_code,409)
        self.assertEqual(other.put(key+second+"/publication",json=data,headers=self.origin).status_code,200)
        self.assertEqual((self.state()["completed"],self.state()["renders"],self.state()["published"]),(1,2,2))
        # A new render preserves prior statuses, and starts unmarked.
        q=m.get(pid);q["outputs"].append(fixtures.output(m.now()));m.put(q,record_production=True)
        view=other.get("/api/projects").json()[0]["outputs"]
        self.assertEqual([bool(o["published_at"]) for o in view],[True,True,False])
        self.assertEqual(other.put(path,json=dict(published=False,publication_revision=1),headers=self.origin).json(),
                         dict(published_at=None,publication_revision=2))
        self.assertEqual(self.state()["published"],1)
        m.init()
        self.assertEqual(self.client.get("/api/projects").json()[0]["outputs"][0]["publication_revision"],2)
        res=self.client.delete("/api/projects/"+pid,headers=self.origin)
        self.assertEqual(res.status_code,200,res.text)
        self.assertEqual(self.state()["published"],1)

    def test_publication_time_mode_history_and_legacy_date(self):
        today=date.today()
        earlier=today.replace(day=1)-timedelta(days=1)
        a=fixtures.project(status="rendered",outputs=[fixtures.output(fixtures.stamp(earlier)),{"id":"legacy"}])
        s=fixtures.project(mode="sharing",status="rendered",outputs=[fixtures.output(fixtures.stamp(today),sharing=True)])
        for p in (a,s):
            self.seed(p)
            m.put(p,record_production=True)
        now=datetime.combine(today,datetime.min.time()).replace(hour=9).timestamp()
        with m.connect() as con:
            for p in (a,s):
                for o in p["outputs"]:
                    production.set_publication(con,p,o,True,0,now)
            month=production.overview(con,"month","all",today)
            self.assertEqual((month["completed"],month["renders"],month["published"]),(1,1,3))
            self.assertEqual(production.overview(con,"month","all",earlier)["published"],0)
            self.assertEqual(production.overview(con,"day","all",today)["buckets"][3]["published"],3)
            self.assertEqual(production.overview(con,"week","all",today)["published"],3)
            self.assertEqual(production.overview(con,"year","affiliate",today)["published"],2)
            self.assertEqual(production.overview(con,"month","sharing",today)["published"],1)
            self.assertEqual(sum(b["published"] for b in month["buckets"]),3)
            production.init(con)
            self.assertEqual(production.overview(con,"day","all",today)["published"],3)

    def test_expired_media_cleanup_does_not_erase_publication(self):
        old=date.today()-timedelta(days=20)
        p=fixtures.project(status="rendered",outputs=[fixtures.output(fixtures.stamp(old))])
        pid=self.seed(p)
        out=m.OUTPUT/pid;out.mkdir();(out/"final.mp4").write_bytes(b"render")
        p=m.get(pid);p["outputs"][0]["folder"]=pid;m.put(p,record_production=True)
        with m.connect() as con:
            production.set_publication(con,p,p["outputs"][0],True,0)
            p=m.get(pid);p["updated_at"]=fixtures.stamp(old)
            con.execute("UPDATE projects SET updated=?,body=? WHERE id=?",(p["updated_at"],json.dumps(p),pid))
        d=self.storage.read();d["grace_until"]=0;self.storage.write(d)
        result=self.storage.cleanup(automatic=True)
        self.assertEqual(result["errors"],[],result)
        self.assertFalse(out.exists())
        self.assertFalse(m.folder(pid).exists())
        self.assertEqual(self.state()["published"],1)

if __name__=="__main__":unittest.main()
