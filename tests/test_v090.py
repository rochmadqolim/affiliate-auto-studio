"""Device admission, metadata, revocation and compatibility through real ASGI."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx
from backend import main as m, secure_auth as sa, secure_network as net

PIN="591472"
WIN="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36"
IPHONE="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 CriOS/130.0 Mobile/15E148 Safari/604.1"
IPAD="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15"


class DeviceStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"auth.sqlite3"
        self.store=sa.AuthStore(self.path);self.store.set_pin(PIN)

    def test_concurrency_separate_connections_and_reuse(self):
        stores=[sa.AuthStore(self.path) for _ in range(5)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            results=list(pool.map(lambda a:a.login(PIN,"192.168.1.2",True),stores))
        self.assertEqual([r[0] for r in results].count("ok"),3,results)
        self.assertEqual([r[0] for r in results].count("full"),2,results)
        tokens=[t for status,t in results if status=="ok"]
        self.assertTrue(all(self.store.check(t) for t in tokens))
        self.assertEqual(self.store.devices(tokens[0])["used"],3)
        result,token=self.store.login(PIN,"192.168.1.2",True,tokens[0])
        self.assertEqual((result,token),("ok",tokens[0]))
        self.assertEqual(self.store.devices(tokens[1])["used"],3)

    def test_idle_status_expiry_and_policy_persistence(self):
        _,a=self.store.login(PIN,"192.168.1.2",True,user_agent=WIN)
        _,b=self.store.login(PIN,"192.168.1.3",False,user_agent=IPHONE)
        _,c=self.store.login(PIN,"192.168.1.4",True,user_agent=IPAD)
        with self.store.db() as db:
            db.execute("UPDATE sessions SET seen=? WHERE token=?",(int(time.time())-180,sa.token_hash(b)))
        state=self.store.devices(a,True)
        self.assertEqual(state["used"],3);self.assertFalse(next(x for x in state["devices"] if x["device"]=="iPhone")["active"])
        self.assertEqual(self.store.login(PIN,"192.168.1.5",True)[0],"full")
        with self.assertRaises(sa.SessionError) as cm:self.store.set_limit(a,2)
        self.assertEqual(cm.exception.status,409)
        with self.store.db() as db:
            db.execute("UPDATE sessions SET seen=? WHERE token=?",(int(time.time())-3700,sa.token_hash(b)))
        state=self.store.devices(a,True)
        self.assertEqual(state["used"],2);self.assertFalse(self.store.check(b))
        self.store.set_limit(a,4)
        self.assertEqual(sa.AuthStore(self.path).devices(a)["limit"],4)
        self.assertEqual(self.store.login(PIN,"192.168.1.5",True)[0],"ok")
        self.store.rotate_pin()
        self.assertFalse(self.store.check(a));self.assertFalse(self.store.check(c))
        with self.store.db() as db:
            self.assertEqual(db.execute("SELECT max_sessions FROM device_policy").fetchone()[0],4)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM session_devices").fetchone()[0],0)

    def test_legacy_session_schema_unchanged(self):
        legacy=Path(self.tmp.name)/"legacy.sqlite3"
        token="legacy-token-fixture"
        with sqlite3.connect(legacy) as con:
            con.executescript("""CREATE TABLE secret(id INTEGER PRIMARY KEY CHECK(id=1),salt BLOB NOT NULL,digest BLOB NOT NULL);
            CREATE TABLE sessions(token TEXT PRIMARY KEY,expires INTEGER NOT NULL,seen INTEGER NOT NULL,idle INTEGER NOT NULL);
            CREATE TABLE failures(client TEXT NOT NULL,at INTEGER NOT NULL);""")
            now=int(time.time());con.execute("INSERT INTO sessions VALUES(?,?,?,?)",(sa.token_hash(token),now+600,now,600))
        new=sa.AuthStore(legacy)
        self.assertTrue(new.check(token,"127.0.0.1",WIN))
        state=new.devices(token,True)
        self.assertEqual((state["used"],state["limit"]),(1,3))
        self.assertEqual(state["devices"][0]["device"],"Windows")
        with new.db() as con:
            self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(sessions)")],["token","expires","seen","idle"])
            # v0.8.0 can continue to use its original positional INSERT.
            con.execute("INSERT INTO sessions VALUES(?,?,?,?)",(sa.token_hash("rollback-fixture"),now+600,now,600))
        reinstalled=sa.AuthStore(legacy)
        self.assertEqual(reinstalled.devices(token)["used"],2)
        self.assertEqual(len(reinstalled.devices(token,True)["devices"]),2)


class DeviceApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.auth=sa.AuthStore(Path(self.tmp.name)/"auth.sqlite3");self.auth.set_pin(PIN)
        self.old=(sa.AUTH,net.ACCESS)
        sa.configure_store(self.auth);net.configure(net.Access(8765,"lan",None,"192.168.1.10"))
        self.clients=[]
        self.host="http://192.168.1.10:8765"
        self.origin={"origin":self.host}
    async def asyncTearDown(self):
        for c in self.clients:await c.aclose()
        sa.configure_store(self.old[0]);net.configure(self.old[1]);self.tmp.cleanup()

    def client(self,ip="192.168.1.20",ua=WIN):
        c=httpx.AsyncClient(transport=httpx.ASGITransport(app=m.app,client=(ip,43000+len(self.clients))),
                            base_url=self.host,headers={"user-agent":ua},follow_redirects=False)
        self.clients.append(c)
        return c

    async def login(self,c,pin=PIN):
        return await c.post("/auth/login",data={"pin":pin,"remember":"1"},headers=self.origin)

    async def state(self,c,details=True,headers=None):
        r=await c.get("/api/devices",params={"details":details},headers=headers)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.headers["cache-control"],"no-store")
        return r.json()

    async def test_limit_existing_sessions_and_disconnect(self):
        a,b,c,d=[self.client() for _ in range(4)]
        self.assertEqual((await a.get("/api/devices?details=true")).status_code,401)
        results=await asyncio.gather(*(self.login(x) for x in (a,b,c,d)))
        admitted=[client for client,r in zip((a,b,c,d),results) if r.status_code==303]
        refused=[client for client,r in zip((a,b,c,d),results) if r.status_code==409]
        self.assertEqual(len(admitted),3,[r.status_code for r in results]);self.assertEqual(len(refused),1)
        a,b,c=admitted;d=refused[0]
        for client in admitted:self.assertEqual((await client.get("/api/health")).status_code,200)
        self.assertEqual((await d.get("/api/health")).status_code,401)
        self.assertIn("Sesi sebelumnya tetap aktif",next(r.text for r in results if r.status_code==409))
        self.assertEqual((await self.login(d,pin="222222")).status_code,401)
        first=a.cookies.get(sa.COOKIE)
        self.assertEqual((await self.login(a)).status_code,303)
        self.assertEqual(a.cookies.get(sa.COOKIE),first)
        detail=await self.state(a)
        self.assertEqual((detail["used"],detail["limit"]),(3,3))
        for client in admitted:
            self.assertNotIn(client.cookies.get(sa.COOKIE),json.dumps(detail))
            self.assertNotIn(sa.token_hash(client.cookies.get(sa.COOKIE)),json.dumps(detail))
        self.assertNotIn("devices",await self.state(a,False))
        current=next(x["id"] for x in detail["devices"] if x["current"])
        bid=next(x["id"] for x in (await self.state(b))["devices"] if x["current"])
        self.assertNotEqual(current,bid)
        self.assertEqual((await a.delete("/api/devices/"+current,headers=self.origin)).status_code,409)
        self.assertEqual((await a.put("/api/devices/limit",json={"limit":2},headers=self.origin)).status_code,409)
        self.assertEqual((await a.delete("/api/devices/"+bid,headers=self.origin)).status_code,200)
        self.assertEqual((await b.get("/api/health")).status_code,401)
        self.assertEqual((await c.get("/api/health")).status_code,200)
        self.assertEqual((await self.login(d)).status_code,303)
        self.assertEqual((await self.state(a))["used"],3)
        self.assertEqual((await a.put("/api/devices/limit",json={"limit":4},headers=self.origin)).status_code,200)
        self.assertEqual((await self.login(b)).status_code,303)
        self.assertEqual((await self.state(a))["used"],4)
        self.assertEqual((await d.post("/auth/logout",headers=self.origin)).status_code,303)
        self.assertEqual((await self.state(a))["used"],3)
        self.assertEqual((await a.put("/api/devices/limit",json={"limit":3},headers=self.origin)).status_code,200)

    async def test_identification_and_security_gates(self):
        a=self.client("192.168.1.20",WIN)
        b=self.client("192.168.1.21",IPHONE)
        c=self.client("192.168.1.22",IPAD)
        for client in (a,b,c):self.assertEqual((await self.login(client)).status_code,303)
        await self.state(c,headers={"X-AAS-Device":"ipad"})
        # Regular requests lacking the optional hint must not overwrite iPad.
        await c.get("/api/health")
        detail=await self.state(a,headers={"x-forwarded-for":"127.0.0.1"})
        self.assertEqual({(x["device"],x["browser"]) for x in detail["devices"]},{("Windows","Chrome"),("iPhone","Chrome"),("iPad","Safari")})
        self.assertEqual({x["ip"] for x in detail["devices"]},{"192.168.1.20","192.168.1.21","192.168.1.22"})
        target=next(x["id"] for x in detail["devices"] if x["device"]=="iPhone")
        for headers in ({},{"origin":"http://evil.invalid"},{"origin":self.host,"sec-fetch-site":"cross-site"}):
            self.assertEqual((await a.put("/api/devices/limit",json={"limit":4},headers=headers)).status_code,403)
            self.assertEqual((await a.delete("/api/devices/"+target,headers=headers)).status_code,403)
        self.assertEqual((await a.get("/api/devices",headers={"host":"evil.invalid"})).status_code,403)
        for limit in (0,6,True,2.5,"4"):
            self.assertEqual((await a.put("/api/devices/limit",json={"limit":limit},headers=self.origin)).status_code,422)
        self.assertEqual((await a.delete("/api/devices/"+sa.token_hash(b.cookies.get(sa.COOKIE)),headers=self.origin)).status_code,404)
        self.assertEqual((await a.get("/auth/account")).status_code,200)
        self.assertEqual((await a.post("/auth/logout-all",headers=self.origin)).status_code,303)
        for client in (a,b,c):self.assertEqual((await client.get("/api/health")).status_code,401)


if __name__=="__main__":unittest.main()
