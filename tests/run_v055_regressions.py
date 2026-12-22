"""Selected pre-v0.5.5 regression tests, with real authenticated TestClient
sessions and disposable data. No production auth bypass, no real user data.
Run: python -m tests.run_v055_regressions
"""
import importlib
import os
from pathlib import Path
import tempfile
import unittest
from fastapi.testclient import TestClient

MODULES=("tests.test_v032","tests.test_v042","tests.test_v051","tests.test_v0511",
         "tests.test_v052","tests.test_v053","tests.test_v025","tests.test_v044")
PIN="591472"  # test-only, never used by the application setup

def main():
    with tempfile.TemporaryDirectory(prefix="aas-v055-regression-") as tmp:
        os.environ["AAS_DATA_DIR"]=str(Path(tmp)/"data")
        os.environ["AAS_MODELS_DIR"]=str(Path(tmp)/"models")
        from backend import secure_network as net, secure_auth as sa
        auth=sa.AuthStore(Path(tmp)/"auth.sqlite3");auth.set_pin(PIN)
        sa.configure_store(auth);net.configure(net.Access(8765))
        # TestClient historically reports 'testclient' as peer and 'localhost'
        # as server; emulate an actual loopback socket in this fixture only.
        def authenticated_client(app,*args,**kwargs):
            async def loopback(scope,receive,send):
                if scope["type"]=="http":
                    scope={**scope,"client":("127.0.0.1",54321),"server":("127.0.0.1",8765)}
                await app(scope,receive,send)
            kwargs["base_url"]="http://127.0.0.1:8765"
            c=TestClient(loopback,*args,**kwargs)
            r=c.post("/auth/login",data={"pin":PIN},headers={"origin":"http://127.0.0.1:8765"},follow_redirects=False)
            assert r.status_code==303,r.text
            return c
        suite=unittest.TestSuite()
        for name in MODULES:
            mod=importlib.import_module(name)
            if hasattr(mod,"TestClient"):mod.TestClient=authenticated_client
            suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
        # v0.5.2 reuses the v0.2.5 fixture, patched above prior to test execution.
        result=unittest.TextTestRunner(verbosity=1).run(suite)
        return 0 if result.wasSuccessful() else 1

if __name__=="__main__":raise SystemExit(main())
