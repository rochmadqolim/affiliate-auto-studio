"""Authenticated release/backup UI checks; no real project files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
URL="http://127.0.0.1:18762"
PIN="591472"
CURRENT=json.loads((ROOT/"release.json").read_text())
def main():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        # Copy source and dist into isolated app root; never use production backup path.
        import shutil
        app=root/'app';shutil.copytree(ROOT,app,ignore=shutil.ignore_patterns('.git','node_modules','__pycache__','patch_backups','projects','output','logs','secure_access'))
        data=root/'data'
        env={**os.environ,'AAS_DATA_DIR':str(data),'AAS_MODELS_DIR':str(root/'models'),'AAS_PORT':'18762'}
        code=r'''
import hashlib,json
from pathlib import Path
from backend import secure_auth as sa,secure_network as net
import uvicorn
root=Path.cwd();net.configure(net.Access(18762))
auth=sa.AuthStore(root/'secure_access/auth.sqlite3');auth.set_pin('591472');sa.configure_store(auth)
from backend.main import app, STORAGE, put
d=STORAGE.read();d['policy']['enabled']=False;STORAGE.write(d)
p=root/'patch_backups/v0.5.5-20261224-010101-123456';(p/'source').mkdir(parents=True)
payload=b'old source';(p/'source/README.md').write_bytes(payload)
sha=hashlib.sha256(payload).hexdigest()
(p/'records.json').write_text(json.dumps({'version':'0.5.5','status':'installed','files':{'README.md':{'before':sha,'after':sha}}}))
from fastapi.testclient import TestClient
# No bypass in the server: create a minimal disposable project via authenticated API state.
from backend.main import folder, get, Settings
from datetime import datetime,timezone
stamp=datetime.now(timezone.utc).isoformat();pid='a'*32
folder(pid).mkdir(parents=True,exist_ok=True)
put({'id':pid,'created_at':stamp,'updated_at':stamp,'settings':Settings(product='Demo test',problem='Demo').model_dump(),'original_name':'demo.mp4','status':'approved','stage':'review','progress':100,'message':'OK','error':None,'duration':2,'cues':[{'start':0,'end':1,'text':'Demo'}],'revision':1,'approved_revision':1,'subtitle_source':'reviewed','outputs':[]})
uvicorn.run(app,host='127.0.0.1',port=18762,log_level='warning')
'''
        server=subprocess.Popen([sys.executable,'-c',code],cwd=app,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                if server.poll() is not None:raise RuntimeError(server.stdout.read().decode())
                try:
                    with urllib.request.urlopen(URL,timeout=.5):break
                except Exception:time.sleep(.15)
            else:raise RuntimeError('server not ready')
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_BIN','/usr/bin/chromium'),args=['--no-sandbox'])
                for w,h,mobile in [(1366,768,False),(1024,768,True),(390,844,True),(320,568,True),(844,390,True)]:
                    page=browser.new_page(viewport={'width':w,'height':h},is_mobile=mobile,has_touch=mobile)
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    assert page.request.get(URL+'/api/releases').status==401
                    assert page.request.get(URL+'/api/storage/legacy-backups').status==401
                    page.goto(URL);page.locator('#pin').fill(PIN);page.get_by_role('button',name='Buka Studio').click()
                    trigger=page.locator('.release-trigger');trigger.wait_for()
                    page.locator('.release-dot').wait_for()
                    assert trigger.evaluate('(e)=>e.previousElementSibling.classList.contains("studio-health")')
                    trigger.click();page.get_by_role('dialog',name='Release History').wait_for()
                    page.locator('.release-detail-body:visible').get_by_text(CURRENT['name'],exact=True).last.wait_for()
                    assert not page.locator('.release-dot').is_visible()
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
                    page.get_by_role('button',name='Tutup Release History').click()
                    assert trigger.evaluate("(e)=>e===document.activeElement")
                    page.reload();trigger.wait_for();page.wait_for_function("v=>!!document.querySelector('.studio-health summary')?.textContent?.includes(v)",arg=CURRENT['tag'][1:])
                    assert page.locator('.release-dot').count()==0
                    trigger.click()
                    older=page.locator('.release-versions:visible button, .release-accordion:visible section>button').filter(has_text='v0.6.1').first
                    older.click();page.locator('.release-detail-body:visible').get_by_text('Open Source Git-based Update System',exact=True).last.wait_for()
                    page.keyboard.press('Escape')
                    page.get_by_role('button',name='Storage Management').click()
                    page.get_by_role('button',name='System Data',exact=False).click()
                    page.get_by_text('Application Backup',exact=True).wait_for()
                    page.get_by_role('tab',name='Cleanup').click()
                    button=page.get_by_role('button',name='Clean legacy');button.wait_for()
                    page.wait_for_function("!Array.from(document.querySelectorAll('button')).find(b=>b.textContent.includes('Clean legacy'))?.disabled")
                    button.click();page.get_by_role('button',name='Batal',exact=True).click()
                    assert (app/'patch_backups/v0.5.5-20261224-010101-123456').exists()
                    page.get_by_role('button',name='Done',exact=True).click()
                    page.get_by_role('button',name='Project History',exact=True).click()
                    page.get_by_role('button',name='Demo test · AIDA').click()
                    if w<=650 or (w<=950 and h<=600 and mobile):
                        page.locator('.mobile-focus').wait_for();assert not trigger.is_visible()
                    else:assert trigger.is_visible()
                    assert not errors,errors
                    page.close();print('PASS UI',w,h,flush=True)
                browser.close()
        finally:
            server.terminate();server.wait(timeout=10)
if __name__=='__main__':main()
