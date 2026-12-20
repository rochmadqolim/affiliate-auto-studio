"""Smart Caption 2.0 and LAN launcher: variation, backwards compatibility, policy."""
from collections import Counter
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from engine.caption_bank import POV_BANK
from engine.smart_caption import candidates,ensure,regenerate,view,HISTORY_LIMIT
from backend.network import (configure_mode,detect_lan_ips,private_ipv4,ipconfig_addresses,
    launcher_hosts,launcher_origins,launcher_client_allowed,MODE_ENV,HOSTS_ENV)
from backend import launch

def project(product="DJE Shampoo",problem="wax dan hairspray",framework="PAS"):
    return {"settings":{"product":product,"problem":problem,"framework":framework},"outputs":[{}]}

class BankTests(unittest.TestCase):
    def test_bank_counts_and_context(self):
        self.assertEqual(len(POV_BANK),18)
        self.assertEqual(sum(map(len,POV_BANK.values())),252)
        self.assertTrue(all(len(set(items))==14 for items in POV_BANK.values()))
        options=candidates(project())
        self.assertEqual(len(options),252)
        self.assertEqual(Counter(x["pov"] for x in options),{pov:14 for pov in POV_BANK})
        self.assertEqual(len({x["text"] for x in options}),252)
        for option in options:
            caption,tags=option["text"].split("\n\n")
            self.assertTrue(caption)
            self.assertLessEqual(len(option["text"]),150)
            self.assertEqual(len(tags.split()),5)
            self.assertEqual(len(set(tags.lower().split())),5)
            self.assertIn("#ResiduStyling",tags)
            self.assertNotIn("#fyp",tags.lower())
    def test_every_pov_appears_and_varies(self):
        p=project()
        ensure(p);seen=set();counts=Counter()
        for _ in range(100):
            a,b=view(p)["suggestions"]
            self.assertNotEqual(a["pov"],b["pov"])
            self.assertNotEqual(a["text"],b["text"])
            self.assertNotIn(a["text"],seen);self.assertNotIn(b["text"],seen)
            for item in (a,b):
                seen.add(item["text"]);counts[item["pov"]]+=1
            regenerate(p)
        self.assertEqual(set(counts),set(POV_BANK))
        self.assertGreaterEqual(min(counts.values()),10)
        self.assertLessEqual(len(p["publishing"]["history"]),HISTORY_LIMIT)
    def test_legacy_suggestions_and_manual_drafts_preserved(self):
        p=project()
        p["publishing"]={"suggestions":[{"pov":"Curiosity","text":"caption lama #Manual","revision":4},
            {"pov":"Problem","text":"manual kedua","revision":7}],"history":["caption lama #Manual"]}
        before=copy.deepcopy(p)
        self.assertFalse(ensure(p));self.assertEqual(p,before)
        regenerate(p,0)
        self.assertEqual(view(p)["suggestions"][1],before["publishing"]["suggestions"][1])
        self.assertEqual(view(p)["suggestions"][0]["revision"],5)
        self.assertNotEqual(view(p)["suggestions"][0]["text"],"caption lama #Manual")
    def test_edge_budgets(self):
        for name,problem in [("X"*100,"Y"*500),("🌿",""),("Produk 😀",""),("Power Bank Charger","daya habis"),
            ("Sunscreen Azarine","paparan sinar matahari"),("Sepatu Sneaker Running","ukuran tidak pas")]:
            c=candidates(project(name,problem))
            self.assertGreater(len(c),100)
            self.assertGreaterEqual(len({x["pov"] for x in c}),17)
            for x in c:
                self.assertLessEqual(len(x["text"]),150)
                self.assertEqual(len(x["text"].split("\n\n")[1].split()),5)

class NetworkTests(unittest.TestCase):
    def test_detect_private_ips_and_ipconfig(self):
        for ip in ("192.168.100.95","10.0.0.1","172.31.0.1"):
            self.assertTrue(private_ipv4(ip))
        for ip in ("8.8.8.8","127.0.0.1","172.32.0.1","169.254.1.2","::1","bad"):
            self.assertFalse(private_ipv4(ip))
        self.assertEqual(ipconfig_addresses("   IPv4 Address . . : 192.168.100.95(Preferred)\n Default Gateway . : 192.168.100.1\n Alamat IPv4 . : 10.10.3.7\n IPv4 . : 8.8.8.8"),{"192.168.100.95","10.10.3.7"})
        with patch("backend.network.socket.gethostname",return_value="computer"),patch("backend.network.socket.getfqdn",return_value="computer"),patch("backend.network.socket.getaddrinfo",return_value=[
            (None,None,None,None,("192.168.100.95",0)),(None,None,None,None,("10.1.2.3",0)),
            (None,None,None,None,("8.8.8.8",0)),(None,None,None,None,("192.168.100.95",0))]):
            self.assertEqual(detect_lan_ips()[:2],["192.168.100.95","10.1.2.3"])
    def test_mode_policy(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(launcher_hosts(["mycustom"]),["mycustom"])
            self.assertEqual(launcher_origins({"http://mycustom"}),{"http://mycustom"})
            self.assertTrue(launcher_client_allowed("remote"))
            configure_mode("network",["192.168.100.95","8.8.8.8","*"])
            self.assertIn("192.168.100.95",launcher_hosts(["*"]))
            self.assertNotIn("*",launcher_hosts(["*"]))
            self.assertIn("http://192.168.100.95:8000",launcher_origins({"*"}))
            self.assertNotIn("http://evil.example:8000",launcher_origins({"*"}))
            self.assertTrue(launcher_client_allowed("192.168.100.23"))
            self.assertTrue(launcher_client_allowed("127.0.0.1"))
            self.assertFalse(launcher_client_allowed("8.8.8.8"))
            configure_mode("local",["192.168.100.95"])
            self.assertNotIn("192.168.100.95",launcher_hosts(["*"]))
            self.assertFalse(launcher_client_allowed("192.168.100.23"))
            self.assertTrue(launcher_client_allowed("::1"))
    def test_launcher_modes(self):
        with patch.dict(os.environ,{},clear=True),patch("backend.launch.detect_lan_ips",return_value=["192.168.100.95"]),patch("backend.launch.socket.socket"),patch("backend.launch.uvicorn.run") as serve:
            launch.run("network",False)
            self.assertEqual(os.environ[MODE_ENV],"network")
            self.assertEqual(os.environ[HOSTS_ENV],"192.168.100.95")
            serve.assert_called_once_with("backend.main:app",host="0.0.0.0",port=8000,workers=1,proxy_headers=False)
            serve.reset_mock()
            launch.run("local",False)
            self.assertEqual(os.environ[MODE_ENV],"local")
            serve.assert_called_once_with("backend.main:app",host="127.0.0.1",port=8000,workers=1,proxy_headers=False)
        with patch.dict(os.environ,{},clear=True),patch("backend.launch.detect_lan_ips",return_value=[]),patch("backend.launch.socket.socket"),patch("backend.launch.uvicorn.run") as serve:
            launch.run("network",False)
            self.assertEqual(os.environ[MODE_ENV],"local")
            serve.assert_called_once_with("backend.main:app",host="127.0.0.1",port=8000,workers=1,proxy_headers=False)
    def test_menu_modes(self):
        with patch("sys.stdin.isatty",return_value=True),patch("builtins.input",return_value=""):
            self.assertEqual(launch.choose_mode(),"network")
        with patch("sys.stdin.isatty",return_value=True),patch("builtins.input",return_value="1"):
            self.assertEqual(launch.choose_mode(),"local")
        with patch("sys.stdin.isatty",return_value=False):
            self.assertEqual(launch.choose_mode(),"local")
    def test_real_middleware_in_isolated_processes(self):
        code=r"""
import os
from backend.main import app
from fastapi.testclient import TestClient
def call(host,client,method='GET',origin=None):
    c=TestClient(app,base_url='http://'+host,client=(client,1234))
    url='/api/health' if method=='GET' else '/api/projects/missing/publishing/ensure'
    return c.request(method,url,headers={'Origin':origin} if origin else {}).status_code
assert call('localhost:8000','127.0.0.1')==200
if os.environ['AAS_LAUNCH_MODE']=='network':
    assert call('192.168.100.95:8000','192.168.100.23')==200
    assert call('192.168.100.95:8000','192.168.100.23','POST','http://192.168.100.95:8000')==404
    assert call('192.168.100.95:8000','192.168.100.23','POST','http://evil.example:8000')==403
    assert call('192.168.100.95:8000','8.8.8.8')==403
    assert call('evil.example:8000','192.168.100.23')==400
else:
    assert call('192.168.100.95:8000','192.168.100.23') in (400,403)
    assert call('localhost:8000','127.0.0.1','POST','http://localhost:8000')==404
    assert call('localhost:8000','192.168.100.23')==403
"""
        with tempfile.TemporaryDirectory() as temp:
            for mode in ("local","network"):
                env={**os.environ,"AAS_DATA_DIR":temp,"AAS_MODELS_DIR":str(Path(temp)/"models"),
                     MODE_ENV:mode,HOSTS_ENV:"192.168.100.95"}
                r=subprocess.run([sys.executable,"-c",code],env=env,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stdout+r.stderr)

if __name__=="__main__":unittest.main()
