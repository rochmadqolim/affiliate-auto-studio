"""Production ledger, calendar boundaries, compatibility and real cleanup."""
import json
import shutil
import sqlite3
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from backend import production
from backend import main as m, secure_auth as sa, secure_network as net
from backend.storage import Storage
from fastapi.testclient import TestClient


def stamp(day, hour=12):
    return datetime.combine(day, datetime.min.time()).replace(hour=hour).astimezone().isoformat()


def output(when, *, sharing=False, oid=None):
    return dict(id=oid or uuid.uuid4().hex, created_at=when,
                **({"sharing_profile": "cinematic_editorial"} if sharing else {}))


def project(pid=None, mode="affiliate", framework="AIDA", outputs=None, status="approved"):
    if mode == "sharing":
        settings = m.SharingSettings(sharing_title="Fixture",product="Fixture",cut_mode="off").model_dump()
    else:
        settings = m.Settings(product="Fixture",problem="Fixture",framework=framework).model_dump()
    return dict(id=pid or uuid.uuid4().hex, created_at=m.now(), settings=settings,
                original_name="source.mp4",original_file="original.mp4",status=status,stage="review",
                progress=100,message="ok",error=None,duration=2.,cues=[{"start":0.1,"end":1.,"text":"Fixture"}],
                revision=1,approved_revision=1,subtitle_source="manual",outputs=outputs or [])


class LedgerPeriodTests(unittest.TestCase):
    def setUp(self):
        self.con=sqlite3.connect(":memory:");self.addCleanup(self.con.close)
        self.con.execute("CREATE TABLE projects(id TEXT PRIMARY KEY, updated TEXT, body TEXT)")
        production.init(self.con)
        self.today=date(2026,12,26)
        self.old=project(outputs=[output(stamp(date(2026,11,30))),output(stamp(date(2026,12,22)))])
        self.a=project(framework="PAS",outputs=[output(stamp(date(2026,12,21))),output(stamp(date(2026,12,21)),oid="second"),output(stamp(self.today,9))])
        self.s=project(mode="sharing",outputs=[output(stamp(date(2026,12,25)),sharing=True)])
        self.draft=project(mode="sharing")
        self.legacy=project(outputs=[{"id":"missing-date"}],status="rendered")
        for p in (self.old,self.a,self.s,self.draft,self.legacy):
            self.con.execute("INSERT INTO projects VALUES(?,?,?)",(p["id"],m.now(),json.dumps(p)))
            production.record_project(self.con,p)
            production.record_project(self.con,p)  # idempotent on restart/backfill
        self.con.commit()

    def overview(self,period="month",mode="all",anchor=None):
        return production.overview(self.con,period,mode,anchor,self.today)

    def test_first_render_is_global_and_rerender_is_periodic(self):
        x=self.overview()
        self.assertEqual((x["draft"],x["completed"],x["renders"],x["rerenders"]),(1,2,5,3))
        self.assertEqual(x["distribution"],{"affiliate":1,"sharing":1})
        self.assertEqual(x["frameworks"],{"AIDA":0,"PAS":1,"BAB":0})
        self.assertEqual(sum(b["affiliate"]+b["sharing"] for b in x["buckets"]),2)
        self.assertEqual(sum(b["renders"] for b in x["buckets"]),5)
        self.assertEqual(x["days"],26)
        self.assertIsNone(x["next"])
        self.assertEqual(x["previous"],"2026-11-30")
        before=self.overview(anchor=date(2026,11,30))
        self.assertEqual((before["completed"],before["renders"],before["days"]),(1,1,30))
        self.assertEqual(before["next"],"2026-12-01")

    def test_mode_filters_and_live_draft(self):
        a=self.overview(mode="affiliate")
        self.assertEqual((a["draft"],a["completed"],a["renders"]),(0,1,4))
        s=self.overview(mode="sharing")
        self.assertEqual((s["draft"],s["completed"],s["renders"]),(1,1,1))
        # Draft remains a live total even when the production date is in the past.
        self.assertEqual(self.overview("month","sharing",date(2026,1,1))["draft"],1)
        self.con.execute("DELETE FROM projects WHERE id=?",(self.draft["id"],))
        self.assertEqual(self.overview()["draft"],0)
        self.con.execute("DELETE FROM projects WHERE id=?",(self.a["id"],))
        self.assertEqual(self.overview()["completed"],2)
        self.assertEqual(self.overview()["renders"],5)

    def test_day_week_year_and_leap_month(self):
        day=self.overview("day")
        self.assertEqual((day["completed"],day["renders"],day["rerenders"]),(0,1,1))
        self.assertEqual(day["buckets"][3]["renders"],1)  # 09:00–11:59
        week=self.overview("week")
        self.assertEqual((week["start"],week["end"]),("2026-12-21","2026-12-27"))
        self.assertEqual((week["completed"],week["renders"],week["days"]),(2,5,6))
        year=self.overview("year")
        self.assertEqual((year["completed"],year["renders"],len(year["buckets"])),(3,6,12))
        leap=self.overview(anchor=date(2024,2,29))
        self.assertEqual((leap["end"],leap["days"],leap["completed"]),("2024-02-29",29,0))
        self.assertEqual(leap["buckets"][-1]["label"],"29")
        with self.assertRaises(ValueError):self.overview(anchor=date(2026,12,27))
        with self.assertRaises(ValueError):self.overview("invalid")


class ProductionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        for name in ("projects","output","models","music","logs"):
            (root/name).mkdir()
        self.patch=patch.multiple(m,ROOT=root,DATA=root,DB=root/"studio.sqlite3",PROJECTS=root/"projects",
                                  OUTPUT=root/"output",MODELS=root/"models",MUSIC=root/"music")
        self.patch.start();self.addCleanup(self.patch.stop)
        self.storage=Storage(m);self.sp=patch.object(m,"STORAGE",self.storage);self.sp.start();self.addCleanup(self.sp.stop)
        m.init()
        auth=sa.AuthStore(root/"auth.sqlite3");auth.set_pin("591472")
        oldauth,oldnet=sa.AUTH,net.ACCESS
        sa.configure_store(auth);net.configure(net.Access(8765))
        self.addCleanup(sa.configure_store,oldauth);self.addCleanup(net.configure,oldnet)
        self.client=TestClient(m.app,base_url="http://127.0.0.1:8765",client=("127.0.0.1",23456),follow_redirects=False)
        self.addCleanup(self.client.close)
        self.origin={"origin":"http://127.0.0.1:8765"}

    def login(self):
        self.assertEqual(self.client.post("/auth/login",data={"pin":"591472"},headers=self.origin).status_code,303)

    def seed(self,p):
        folder=m.folder(p["id"]);folder.mkdir()
        (folder/"original.mp4").write_bytes(b"source fixture")
        m.put(p)
        return p["id"]

    def state(self):
        with m.connect() as con:
            return production.overview(con,"month","all")

    def test_backfill_auth_and_manual_delete(self):
        p=project(status="rendered",outputs=[output(m.now()),output(m.now())])
        pid=self.seed(p)
        # Real old project records (without ledger) are imported at startup.
        m.init();m.init()
        r=self.client.get("/api/content-overview")
        self.assertEqual(r.status_code,401)
        self.login()
        r=self.client.get("/api/content-overview")
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual((r.json()["completed"],r.json()["renders"]),(1,2))
        self.assertEqual(self.client.get("/api/content-overview?period=bad").status_code,422)
        self.assertEqual(self.client.get("/api/content-overview?anchor=2099-01-01").status_code,422)
        self.assertEqual(self.client.put("/api/projects/"+pid+"/pin",json={"pinned":True},headers=self.origin).status_code,200)
        self.assertEqual(self.client.delete("/api/projects/"+pid,headers=self.origin).status_code,409)
        self.assertEqual(self.client.put("/api/projects/"+pid+"/pin",json={"pinned":False},headers=self.origin).status_code,200)
        res=self.client.delete("/api/projects/"+pid,headers=self.origin)
        self.assertEqual(res.status_code,200,res.text)
        self.assertFalse(m.folder(pid).exists())
        self.assertEqual(self.client.get("/api/projects/"+pid).status_code,404)
        self.assertEqual((self.state()["completed"],self.state()["renders"]),(1,2))

    def test_automatic_cleanup_and_pinned_protection(self):
        old=date.today()-timedelta(days=20)
        p=project(status="rendered",outputs=[output(stamp(old))])
        pid=self.seed(p)
        out=m.OUTPUT/pid;out.mkdir();(out/"final.mp4").write_bytes(b"render fixture")
        p=m.get(pid);p["outputs"][0]["folder"]=pid;m.put(p,record_production=True)
        pinned=self.seed(project(status="rendered",outputs=[output(stamp(old))]))
        draft=self.seed(project(status="approved"))
        with m.connect() as con:
            for id_ in (pid,pinned,draft):
                q=m.get(id_);q["updated_at"]=stamp(old);con.execute("UPDATE projects SET body=?,updated=? WHERE id=?",(json.dumps(q),q["updated_at"],id_))
        d=self.storage.read();d["grace_until"]=0;d["pins"]=[pinned];self.storage.write(d)
        res=self.storage.cleanup(automatic=True)
        self.assertEqual(res["errors"],[],res)
        self.assertFalse(m.folder(pid).exists());self.assertFalse(out.exists())
        self.assertFalse(m.folder(draft).exists());self.assertTrue(m.folder(pinned).exists())
        # The deleted render remains recorded even when older than current month.
        with m.connect() as con:
            x=production.overview(con,"month","all",old)
            self.assertEqual(x["completed"],1)
            self.assertEqual(x["renders"],1)
        self.assertEqual(self.state()["draft"],0)

    def test_render_commit_and_failed_render(self):
        pid=self.seed(project(mode="sharing"))
        f=m.folder(pid);(f/"prepared.mp4").write_bytes(b"prepared")
        def success(prepared,out,*args,**kwargs):
            dest=out/"final.mp4";dest.write_bytes(b"technically mocked video file");return dest
        with patch.object(m.resources,"guard"),patch.object(m.STORAGE,"check"),patch.object(m.sharing,"render",side_effect=success),patch.object(m,"generate",return_value={}):
            m.render_job(pid);m.render_job(pid)
        p=m.get(pid)
        self.assertEqual(p["status"],"rendered",p["error"])
        self.assertEqual(len(p["outputs"]),2)
        x=self.state();self.assertEqual((x["draft"],x["completed"],x["renders"],x["rerenders"]),(0,1,2,1))
        with patch.object(m.resources,"guard"),patch.object(m.STORAGE,"check"),patch.object(m.sharing,"render",side_effect=RuntimeError("simulated render failure")),patch.object(m,"generate",return_value={}):
            m.render_job(pid)
        self.assertEqual(m.get(pid)["status"],"error")
        self.assertEqual((self.state()["completed"],self.state()["renders"]),(1,2))
        with patch.object(m.resources,"guard"),patch.object(m.STORAGE,"check"),patch.object(m.sharing,"render",side_effect=success),patch.object(m,"generate",return_value={}),patch.object(production,"record_project",side_effect=sqlite3.OperationalError("simulated write failure")):
            m.render_job(pid)
        self.assertEqual(len(m.get(pid)["outputs"]),2)
        self.assertEqual((self.state()["completed"],self.state()["renders"]),(1,2))

if __name__=="__main__":unittest.main()
