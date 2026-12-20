"""Browser contract for the minimal Sharing setup and separate modes."""
from pathlib import Path
import os, json, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory() as temp:
 env=dict(os.environ,AAS_DATA_DIR=temp,AAS_MODELS_DIR=temp)
 server=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8765'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(100):
   try:
    with urllib.request.urlopen('http://127.0.0.1:8765/api/health',timeout=.3) as r:
     if r.status==200:break
   except Exception:time.sleep(.15)
  else:raise RuntimeError("server unavailable")
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_BIN','/usr/bin/chromium'),args=['--no-sandbox','--disable-dev-shm-usage'])
   for w,h in ((1366,768),(1280,600),(768,1024),(390,844),(320,568)):
    page=browser.new_page(viewport={'width':w,'height':h},is_mobile=w<650,has_touch=w<650)
    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
    page.route('**/api/health',lambda r:r.fulfill(json={'ffmpeg':True,'models':['base'],'music':[],'output_dir':'test','version':'0.5.0'}))
    page.goto('http://127.0.0.1:8765');page.wait_for_selector('.create-canvas')
    page.get_by_label('Nama produk').fill("Affiliate test")
    page.get_by_role('button',name='Sharing',exact=True).click()
    assert not page.get_by_label('Nama produk').is_visible()
    assert not page.get_by_text('Content framework',exact=True).is_visible()
    assert not page.get_by_text('Naskah referensi',exact=False).is_visible()
    assert page.get_by_label('Judul video (opsional)').is_visible()
    assert page.get_by_role('button',name='Cinematic Editorial',exact=False).get_attribute('aria-pressed')=='true'
    assert page.get_by_role('radio',name='Natural',exact=True).is_checked()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    if w>=961:assert page.locator('.canvas-scroll').evaluate('(el)=>el.scrollHeight<=el.clientHeight+3'),f'sharing scroll {w}'
    page.screenshot(path=str(Path(os.environ.get('AAS_SCREENSHOT_DIR',temp))/f'sharing-{w}.png'))
    page.get_by_role('button',name='Dynamic Pop',exact=False).click()
    page.locator('input[type=file]').set_input_files({'name':'Latihan.mp4','mimeType':'video/mp4','buffer':b'test'})
    assert page.get_by_role('button',name='Mulai processing').is_enabled()
    page.get_by_role('button',name='Affiliate',exact=True).click()
    assert page.get_by_label('Nama produk').input_value()=="Affiliate test"
    assert page.get_by_role('button',name='Mulai processing').is_disabled()
    page.get_by_role('button',name='Sharing',exact=True).click()
    assert page.get_by_role('button',name='Dynamic Pop',exact=False).get_attribute('aria-pressed')=='true'
    captured=[]
    def intercept(route):
     if route.request.method=='POST':
      raw=route.request.post_data_buffer.decode('utf-8',errors='ignore')
      captured.append(json.loads(raw.split('name="config"\r\n\r\n',1)[1].split('\r\n--',1)[0]))
      route.fulfill(status=422,json={'detail':'Test payload'})
     else:route.continue_()
    page.route('**/api/projects',intercept)
    page.get_by_role('button',name='Mulai processing').click()
    page.wait_for_timeout(200)
    assert captured and captured[0]["content_mode"]=="sharing"
    assert captured[0]["framework"]=="Sharing" and captured[0]["product"]==""
    assert captured[0]["sharing_profile"]=="dynamic_pop"
    assert captured[0]["cut_mode"]=="natural"
    assert not errors,errors
    print("Sharing UI",w,h,"PASS",flush=True)
    page.close()
   browser.close()
 finally:
  server.terminate();server.wait(timeout=10)
