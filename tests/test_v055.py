"""Network/authentication regression tests with isolated state; no real PIN/data."""
import asyncio
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from backend import secure_network as net
from backend import secure_auth as sa

PIN="591472"
class NetworkTests(unittest.TestCase):
    def test_default_private_without_tailscale(self):
        with patch.object(net,"tailscale_ip",return_value=None):
            a=net.choose_access(8765,"private","192.168.1.4")
        self.assertEqual(a.addresses,("127.0.0.1",))
    def test_private_network(self):
        with patch.object(net,"tailscale_ip",return_value="100.88.9.2"):
            a=net.choose_access(8765,"private","192.168.1.4")
        self.assertEqual(a.addresses,("127.0.0.1","100.88.9.2"))
        self.assertTrue(a.allows("100.90.9.3","100.88.9.2","100.88.9.2:8765"))
        self.assertFalse(a.allows("192.168.1.5","100.88.9.2","100.88.9.2:8765"))
        self.assertFalse(a.allows("100.90.9.3","127.0.0.1","localhost:8765"))
        self.assertFalse(a.allows("127.0.0.1","127.0.0.1","evil.example:8765"))
        self.assertFalse(a.allows("100.90.9.3","100.88.9.2","localhost:8765"))
    def test_tailscale_detection(self):
        from subprocess import CompletedProcess
        with patch.object(net.shutil,"which",return_value="tailscale"), patch.object(net.subprocess,"run",return_value=CompletedProcess([],0,'{"BackendState":"Running","Self":{"TailscaleIPs":["100.88.9.2","fd7a::1"]}}',"")):
            self.assertEqual(net.tailscale_ip(),"100.88.9.2")
        with patch.object(net.shutil,"which",return_value="tailscale"), patch.object(net.subprocess,"run",return_value=CompletedProcess([],0,'{"BackendState":"Stopped","TailscaleIPs":["100.88.9.2"]}',"")):
            self.assertIsNone(net.tailscale_ip())
    def test_lan_explicit_only(self):
        self.assertEqual(net.choose_access(8765,"lan","192.168.1.4").addresses,("127.0.0.1","192.168.1.4"))
        self.assertEqual(net.choose_access(8765,"local","192.168.1.4").addresses,("127.0.0.1",))
    def test_bind_no_wildcard(self):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
        socks=net.bind_sockets(net.Access(port))
        try:
            self.assertEqual([s.getsockname() for s in socks],[("127.0.0.1",port)])
            with self.assertRaises(OSError):net.bind_sockets(net.Access(port))
        finally:
            for s in socks:s.close()
    def test_config_and_override(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ",{},clear=True):
            p=Path(d)/".env.aas"
            self.assertEqual(net.read_config(p),(8765,"private",""))
            p.write_text("AAS_PORT=9123\nAAS_ACCESS_MODE=local\n")
            self.assertEqual(net.read_config(p),(9123,"local",""))
            p.write_text("AAS_AUTH_ENABLED=false\n")
            with self.assertRaises(ValueError):net.read_config(p)

class SQLiteLifecycleTests(unittest.TestCase):
    def test_auth_closes_after_commit_and_rollback_without_gc(self):
        with tempfile.TemporaryDirectory() as temp:
            store=sa.AuthStore(Path(temp)/"auth.sqlite3")
            with store.db() as committed:
                committed.execute("INSERT INTO failures VALUES (?,?)", ("test", 1))
            # Retaining a Python reference must not retain the database handle.
            with self.assertRaises(sqlite3.ProgrammingError):
                committed.execute("SELECT 1")
            with self.assertRaisesRegex(ValueError, "rollback"):
                with store.db() as rejected:
                    rejected.execute("INSERT INTO failures VALUES (?,?)", ("test", 2))
                    raise ValueError("rollback")
            with self.assertRaises(sqlite3.ProgrammingError):
                rejected.execute("SELECT 1")
            with store.db() as result:
                self.assertEqual(result.execute("SELECT at FROM failures").fetchall(), [(1,)])
            with self.assertRaises(sqlite3.ProgrammingError):
                result.execute("SELECT 1")

class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.auth=sa.AuthStore(Path(self.temp.name)/"auth.sqlite3")
        self.auth.set_pin(PIN)
        self.prev_auth=sa.AUTH;self.prev_access=net.ACCESS
        sa.configure_store(self.auth);net.configure(net.Access(8765))
        self.app=FastAPI()
        @self.app.get("/")
        def home():return PlainTextResponse("studio")
        @self.app.get("/api/projects")
        def project():return {"private":"data"}
        @self.app.get("/assets/sample.mp4")
        def video():return PlainTextResponse("video")
        @self.app.post("/api/projects")
        def mutate():return {"ok":True}
        self.app.add_middleware(sa.SecureAccess)
        self.client=self.make_client()
    def make_client(self,ip="127.0.0.1",url="http://127.0.0.1:8765"):
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app,client=(ip,50000)),base_url=url)
    async def asyncTearDown(self):
        await self.client.aclose();sa.configure_store(self.prev_auth);net.configure(self.prev_access);self.temp.cleanup()
    async def login(self,c=None,pin=PIN,remember=True):
        c=c or self.client
        return await c.post("/auth/login",data={"pin":pin,**({"remember":"1"} if remember else {})},headers={"origin":str(c.base_url).rstrip("/")})
    async def test_gate_all_routes(self):
        self.assertIn("Passcode",(await self.client.get("/")).text)
        for path in ("/api/projects","/assets/sample.mp4","/docs","/openapi.json","/missing"):
            self.assertEqual((await self.client.get(path)).status_code,401,path)
        self.assertEqual((await self.client.post("/api/projects")).status_code,401)
    async def test_login_and_logout(self):
        r=await self.login();self.assertEqual(r.status_code,303)
        self.assertIn("HttpOnly",r.headers["set-cookie"]);self.assertIn("SameSite=strict",r.headers["set-cookie"])
        self.assertIn("Max-Age=1209600",r.headers["set-cookie"])
        r=await self.client.get("/api/projects");self.assertEqual(r.json(),{"private":"data"})
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual((await self.client.get("/assets/sample.mp4")).text,"video")
        self.assertEqual((await self.client.get("/auth/account")).status_code,200)
        self.assertEqual((await self.client.post("/auth/logout",headers={"origin":"http://127.0.0.1:8765"})).status_code,303)
        self.assertEqual((await self.client.get("/api/projects")).status_code,401)
    async def test_login_requires_setup(self):
        sa.configure_store(sa.AuthStore(Path(self.temp.name)/"new.sqlite3"))
        self.assertEqual((await self.client.get("/")).status_code,503)
        self.assertEqual((await self.login()).status_code,503)
    async def test_throttle_persists(self):
        for _ in range(sa.MAX_TRIES):
            self.assertEqual((await self.login(pin="222222")).status_code,401)
        self.assertEqual((await self.login()).status_code,429)
        sa.configure_store(sa.AuthStore(self.auth.path))
        self.assertEqual((await self.login()).status_code,429)
    async def test_logout_all(self):
        async with self.make_client() as other:
            await self.login();await self.login(other)
            self.assertEqual((await other.get("/api/projects")).status_code,200)
            self.assertEqual((await self.client.post("/auth/logout-all",headers={"origin":"http://127.0.0.1:8765"})).status_code,303)
            self.assertEqual((await other.get("/api/projects")).status_code,401)
    async def test_csrf_and_host(self):
        self.assertEqual((await self.client.post("/auth/login",data={"pin":PIN})).status_code,403)
        await self.login()
        self.assertEqual((await self.client.post("/api/projects",headers={"origin":"http://evil.invalid"})).status_code,403)
        self.assertEqual((await self.client.get("/api/projects",headers={"host":"evil.invalid"})).status_code,403)
        self.assertEqual((await self.client.post("/api/projects",headers={"origin":"http://127.0.0.1:8765","sec-fetch-site":"same-origin"})).status_code,200)
    async def test_expiry_and_reset(self):
        await self.login(remember=False)
        with self.auth.db() as db:db.execute("UPDATE sessions SET expires=0")
        self.assertEqual((await self.client.get("/api/projects")).status_code,401)
        await self.login();self.auth.set_pin("692157")
        self.assertEqual((await self.client.get("/api/projects")).status_code,401)
    async def test_client_gate_and_forwarded_headers(self):
        async with self.make_client("192.168.1.5") as remote:
            self.assertEqual((await remote.get("/",headers={"x-forwarded-for":"127.0.0.1"})).status_code,403)
    async def test_tailscale_and_lan(self):
        net.configure(net.Access(8765,"private","100.88.9.2"))
        async with self.make_client("100.88.9.3","http://100.88.9.2:8765") as remote:
            self.assertEqual((await self.login(remote)).status_code,303)
            self.assertEqual((await remote.get("/api/projects")).status_code,200)
        async with self.make_client("192.168.1.5","http://100.88.9.2:8765") as remote:
            self.assertEqual((await remote.get("/")).status_code,403)

if __name__=="__main__":unittest.main()
