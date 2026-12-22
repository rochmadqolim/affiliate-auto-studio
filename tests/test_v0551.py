"""v0.5.5.1: LAN discovery, selection, PIN lifecycle and Origin gate."""
import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from subprocess import CompletedProcess
import httpx
from fastapi import FastAPI
from backend import secure_network as net, secure_auth as sa
from backend import launch

class LANTests(unittest.TestCase):
    def test_filter_dedupe_sort(self):
        rows=[{"Name":"Wi-Fi","IP":"192.168.1.8"},{"Name":"Ethernet","IP":"10.0.0.7"},
              {"Name":"Duplicate","IP":"192.168.1.8"},{"Name":"Public","IP":"8.8.8.8"},
              {"Name":"Tailscale","IP":"100.88.2.1"},{"Name":"Link local","IP":"169.254.3.1"},
              {"Name":"Loopback","IP":"127.0.0.1"},{"Name":"IPv6","IP":"fd00::1"},
              {"Name":"bad","IP":"garbage"},None]
        self.assertEqual(net.parse_lan_candidates(json.dumps(rows)),
                         [net.LanCandidate("Ethernet","10.0.0.7"),net.LanCandidate("Wi-Fi","192.168.1.8")])
    def test_empty_invalid_json(self):
        self.assertEqual(net.parse_lan_candidates("[]"),[])
        with self.assertRaises(ValueError):net.parse_lan_candidates("{}")
    def test_windows_discovery_command(self):
        with patch.object(net.os,"name","nt"), patch.object(net,"Path") as PathMock, patch.object(net.subprocess,"run",return_value=CompletedProcess([],0,'[{"Name":"Wi-Fi","IP":"192.168.1.8"}]',"")) as run:
            self.assertEqual(net.detect_lan_candidates(),[net.LanCandidate("Wi-Fi","192.168.1.8")])
            cmd=run.call_args.args[0]
            self.assertIn("Get-NetAdapter -Physical",cmd[-1])
            self.assertIn("AddressState -eq 'Preferred'",cmd[-1])
            self.assertIn("-NonInteractive",cmd)
            self.assertEqual(run.call_args.kwargs["timeout"],15)
    def test_windows_failure_not_fallback(self):
        with patch.object(net.os,"name","nt"), patch.object(net,"Path"), patch.object(net.subprocess,"run",return_value=CompletedProcess([],1,"","denied")):
            with self.assertRaises(RuntimeError):net.detect_lan_candidates()
    def test_one_auto_no_prompt(self):
        with patch.object(net,"detect_lan_candidates",return_value=[net.LanCandidate("Wi-Fi","192.168.1.8")]):
            ask=Mock(side_effect=AssertionError)
            self.assertEqual(net.select_lan_ip(interactive=True,ask=ask).ip,"192.168.1.8")
            ask.assert_not_called()
    def test_multiple_selection_cancel_and_noninteractive(self):
        candidates=[net.LanCandidate("Wi-Fi","192.168.1.8"),net.LanCandidate("Ethernet","10.0.0.7")]
        with patch.object(net,"detect_lan_candidates",return_value=candidates):
            ask=Mock(side_effect=["oops","3","2"])
            chosen=net.select_lan_ip(interactive=True,ask=ask,show=Mock())
            self.assertEqual(chosen,candidates[1])
            with self.assertRaises(RuntimeError):net.select_lan_ip(interactive=True,ask=lambda _:"",show=Mock())
            with self.assertRaises(RuntimeError):net.select_lan_ip(interactive=False)
    def test_manual_skips_detection(self):
        with patch.object(net,"detect_lan_candidates",side_effect=AssertionError):
            self.assertEqual(net.select_lan_ip("192.168.1.8").ip,"192.168.1.8")
            for ip in ("0.0.0.0","8.8.8.8","100.88.2.1","127.0.0.1"):
                with self.assertRaises(ValueError):net.select_lan_ip(ip)
    def test_no_candidate_safe_failure(self):
        with patch.object(net,"detect_lan_candidates",return_value=[]):
            with self.assertRaises(RuntimeError):net.select_lan_ip()
    def test_local_private_all_scope(self):
        with patch.object(net,"tailscale_ip",return_value="100.88.2.1") as t:
            self.assertEqual(net.choose_access(8765,"local","192.168.1.8").addresses,("127.0.0.1",))
            t.assert_not_called()
            self.assertEqual(net.choose_access(8765,"private","192.168.1.8").addresses,("127.0.0.1","100.88.2.1"))
            self.assertEqual(net.choose_access(8765,"all","192.168.1.8").addresses,("127.0.0.1","100.88.2.1","192.168.1.8"))
            with self.assertRaises(ValueError):net.choose_access(8765,"lan")
        with patch.object(net,"tailscale_ip",return_value=None):
            self.assertEqual(net.choose_access(8765,"private","192.168.1.8").addresses,("127.0.0.1",))

class RotateTests(unittest.TestCase):
    def test_rotate_changes_pin_revokes_and_keeps_failures(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"auth.sqlite3"; a=sa.AuthStore(f)
            a.set_pin("591472")
            _,t1=a.login("591472","peer1",True)
            _,t2=a.login("591472","peer2",False)
            self.assertTrue(a.check(t1));self.assertTrue(a.check(t2))
            self.assertEqual(a.login("999999","peer3",False)[0],"wrong")
            # Collision and trivial PIN must be skipped; leading zero retained.
            with patch.object(sa.secrets,"randbelow",side_effect=[591472,111111,42691]):
                new=a.rotate_pin()
            self.assertEqual(new,"042691")
            self.assertFalse(a.check(t1));self.assertFalse(a.check(t2))
            with a.db() as db:
                self.assertEqual(db.execute("SELECT count(*) FROM failures WHERE client='peer3'").fetchone()[0],1)
                salt,digest=db.execute("SELECT salt,digest FROM secret").fetchone()
                self.assertEqual(digest,sa.hash_pin(new,salt))
                self.assertEqual(len(digest),32)
            self.assertEqual(a.login("591472","old",False)[0],"wrong")
            self.assertEqual(a.login(new,"new",True)[0],"ok")
            # New process reading DB retains rate limit.
            for _ in range(sa.MAX_TRIES):a.login("999999","blocked",False)
            a2=sa.AuthStore(f);a2.rotate_pin()
            self.assertEqual(a2.login(new,"blocked",False)[0],"limited")
    def test_first_start_and_sqlite_handles_close(self):
        with tempfile.TemporaryDirectory() as d:
            a=sa.AuthStore(Path(d)/"auth.sqlite3")
            self.assertFalse(a.ready())
            pin=a.rotate_pin()
            self.assertTrue(sa.valid_pin(pin))
            self.assertTrue(a.ready())
            self.assertEqual(a.login(pin,"peer",False)[0],"ok")
            with a.db() as db:db.execute("SELECT 1")
            with self.assertRaises(sqlite3.ProgrammingError):db.execute("SELECT 1")

class OriginTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.previous=(sa.AUTH,net.ACCESS)
        self.tmp=tempfile.TemporaryDirectory()
        self.auth=sa.AuthStore(Path(self.tmp.name)/"auth.sqlite3")
        self.pin=self.auth.rotate_pin()
        sa.configure_store(self.auth);net.configure(net.Access(8765))
        app=FastAPI()
        @app.get("/")
        def home():return {"ok":True}
        @app.get("/api/health")
        def health():return {"version":"0.5.5.1"}
        app.add_middleware(sa.SecureAccess)
        self.client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app,client=("127.0.0.1",54321)),base_url="http://127.0.0.1:8765")
    async def asyncTearDown(self):
        await self.client.aclose();sa.configure_store(self.previous[0]);net.configure(self.previous[1]);self.tmp.cleanup()
    async def test_origin_fix_and_unsafe_requests(self):
        r=await self.client.get("/")
        self.assertEqual(r.headers["referrer-policy"],"same-origin")
        self.assertIn("hingga server restart",r.text)
        self.assertNotIn(self.pin,r.text)
        for origin in ("null","http://evil.example","http://127.0.0.1:8766"):
            self.assertEqual((await self.client.post("/auth/login",data={"pin":self.pin},headers={"origin":origin})).status_code,403)
        good={"origin":"http://127.0.0.1:8765","sec-fetch-site":"same-origin"}
        self.assertEqual((await self.client.post("/auth/login",data={"pin":self.pin,"remember":"1"},headers=good)).status_code,303)
        self.assertEqual((await self.client.get("/api/health")).status_code,200)
        self.assertEqual((await self.client.post("/auth/logout",headers={"origin":"null"})).status_code,403)
        self.assertEqual((await self.client.post("/auth/logout",headers=good)).status_code,303)
        self.assertEqual((await self.client.get("/api/health")).status_code,401)
    async def test_restarted_sessions_and_raw_uvicorn_closed(self):
        good={"origin":"http://127.0.0.1:8765"}
        self.assertEqual((await self.client.post("/auth/login",data={"pin":self.pin,"remember":"1"},headers=good)).status_code,303)
        new=self.auth.rotate_pin()
        self.assertEqual((await self.client.get("/api/health")).status_code,401)
        self.assertEqual((await self.client.post("/auth/login",data={"pin":self.pin},headers=good)).status_code,401)
        self.assertEqual((await self.client.post("/auth/login",data={"pin":new},headers=good)).status_code,303)
        sa.configure_store(None)
        self.assertEqual((await self.client.get("/")).status_code,503)
        self.assertEqual((await self.client.get("/api/health")).status_code,503)

if __name__=="__main__":unittest.main()
