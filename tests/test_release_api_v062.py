import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class ReleaseAPI(unittest.TestCase):
    def test_auth_and_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            env={**os.environ,'AAS_DATA_DIR':str(Path(tmp)/'data'),'AAS_MODELS_DIR':str(Path(tmp)/'models'),'TEST_BACKUP_ROOT':tmp}
            code=r'''
import hashlib,json,os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend import secure_auth as sa, secure_network as net
from backend import main
root=Path(os.environ['TEST_BACKUP_ROOT']);net.configure(net.Access(8765))
auth=sa.AuthStore(root/'auth.sqlite3');auth.set_pin('591472');sa.configure_store(auth)
async def loopback(scope,receive,send):
    if scope['type']=='http':scope={**scope,'client':('127.0.0.1',54321),'server':('127.0.0.1',8765)}
    await main.app(scope,receive,send)
client=TestClient(loopback,base_url='http://127.0.0.1:8765')
assert client.get('/api/releases').status_code==401
assert client.get('/api/storage/legacy-backups').status_code==401
assert client.post('/api/storage/legacy-backups',json={'confirm':True,'token':'a'*64}).status_code==401
assert client.post('/auth/login',data={'pin':'591472'},headers={'origin':'http://127.0.0.1:8765'},follow_redirects=False).status_code==303
current=json.loads((Path.cwd()/'release.json').read_text())['tag']
h=client.get('/api/releases');assert h.status_code==200 and h.json()['releases'][0]['version']==current,h.text
assert client.get('/api/health').json()['version']==current[1:]
p=root/'patch_backups/v0.5.5-20261224-010101-111111';(p/'source').mkdir(parents=True)
payload=b'old';(p/'source/README.md').write_bytes(payload);sha=hashlib.sha256(payload).hexdigest()
(p/'records.json').write_text(json.dumps({'version':'0.5.5','status':'installed','files':{'README.md':{'before':sha,'after':sha}}}))
assert p.exists()
old=root/'patch_backups/v0.2.0-20261224-010101-111112';(old/'source/backend').mkdir(parents=True)
(old/'source/backend/main.py').write_text('fixture')
(old/'records.json').write_text(json.dumps({'backend/main.py':True,'engine/creative.py':False}))
transition=root/'patch_backups/v0.6.0-20261224-010101-111113';transition.mkdir()
with patch.object(main,'ROOT',root):
    preview=client.get('/api/storage/legacy-backups').json();assert preview['count']==2 and preview['boolean_count']==1,preview
    assert preview['skipped'][0]['name']==transition.name,preview
    assert client.post('/api/storage/legacy-backups',json={'confirm':False,'token':preview['token']}).status_code==422
    assert client.post('/api/storage/legacy-backups',json={'confirm':True,'token':'b'*64}).status_code==409
    assert client.post('/api/storage/legacy-backups',json={'confirm':True,'token':preview['token']},headers={'origin':'http://example.com'}).status_code==403
    assert p.exists()
    response=client.post('/api/storage/legacy-backups',json={'confirm':True,'token':preview['token']})
    assert response.status_code==200 and response.json()['deleted']==2,response.text
    assert not p.exists() and not old.exists() and transition.exists()
'''
            subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=env,check=True,timeout=90)
if __name__=='__main__':unittest.main()
