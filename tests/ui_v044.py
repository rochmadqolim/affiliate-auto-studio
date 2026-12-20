import re
from playwright.sync_api import sync_playwright
from pathlib import Path
import os, json, subprocess, sys, tempfile, time, urllib.request
root=Path(__file__).resolve().parent.parent
if (root/'reconstructed').is_dir():root=root/'reconstructed'
env=dict(os.environ,AAS_DATA_DIR=tempfile.mkdtemp(prefix="aas-ui-"),AAS_MODELS_DIR=tempfile.mkdtemp(prefix="aas-model-"))
server=subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8765'],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=open('/tmp/aas_ui_error.log','w'))
try:
 for _ in range(100):
  try:
   with urllib.request.urlopen('http://127.0.0.1:8765/api/health',timeout=.3) as r: 
    if r.status==200:break
  except Exception:time.sleep(.1)
 else:raise RuntimeError("server unavailable")
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_BIN','/usr/bin/chromium'),args=['--no-sandbox','--disable-dev-shm-usage'])
  for width,height in [(1366,768),(1280,600),(1024,768),(768,1024),(390,844),(320,568)]:
   page=browser.new_page(viewport={'width':width,'height':height},is_mobile=width<=650,has_touch=width<=650)
   errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.route('**/api/health',lambda route:route.fulfill(json={'ffmpeg':True,'models':['base','small','small-id'],'music':['music.mp3'],'output_dir':'test','version':'0.4.4'}))
   page.goto('http://127.0.0.1:8765');page.wait_for_selector('.create-canvas')
   page.screenshot(path=str(Path(os.environ.get('AAS_SCREENSHOT_DIR',tempfile.gettempdir()))/f'canvas-{width}.png'))
   assert page.locator('.create-canvas>.panel').count()==2
   assert not page.get_by_text('Editing profile',exact=True).is_visible()
   assert not page.get_by_text('Hook thumbnail',exact=False).is_visible()
   assert not page.get_by_label('Whisper model').is_visible()
   assert not page.get_by_label('Naskah referensi (opsional)').is_visible()
   assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),f'overflow {width}'
   submit=page.get_by_role('button',name='Mulai processing')
   assert submit.is_disabled()
   if width>=961:
    assert page.locator('.canvas-scroll').evaluate('(el)=>el.scrollHeight<=el.clientHeight+3'),f'default scroll {width}'
   if width<=650:
    assert not page.locator('.sidebar').is_visible()
    page.get_by_role('button',name='Buka sidebar').click()
    assert page.locator('.sidebar').is_visible()
    assert page.get_by_role('button',name='Project baru').is_visible()
    page.get_by_role('button',name='Tutup sidebar').click()
    assert not page.locator('.sidebar').is_visible()
   else:
    old=page.locator('.workspace-shell').get_attribute('class')
    page.locator('.sidebar-toggle').click()
    assert page.locator('.workspace-shell').get_attribute('class')!=old
    page.locator('.sidebar-toggle').click()
   page.get_by_label('Nama produk').fill('Shampoo')
   page.get_by_label('Permasalahan produk').fill('Rambut lepek')
   page.get_by_role('button',name='PAS',exact=True).click()
   page.get_by_role('radio',name='Dynamic',exact=True).check()
   page.get_by_role('button',name='Naskah referensi').click()
   page.get_by_label('Naskah referensi (opsional)').fill('Hook: Rambut lepek?')
   page.get_by_role('button',name='Naskah referensi').click()
   page.get_by_role('button',name='Pengaturan processing').click()
   page.get_by_role('combobox',name='Whisper model').click();page.get_by_role('option',name=re.compile('(?i)small.*id')).click()
   page.get_by_role('switch',name='Unmirror').click()
   page.get_by_role('switch',name='Audio normalization').click()
   page.get_by_label('Kosakata khusus (opsional)').fill('Brand test')
   page.get_by_role('button',name='Pengaturan processing').click()
   page.locator('input[type=file]').set_input_files({'name':'sample.mp4','mimeType':'video/mp4','buffer':b'test'})
   assert submit.is_enabled()
   if width==1366:
    page.get_by_role('button',name='Switch to light mode').click()
    assert page.locator('html').get_attribute('data-theme')=='light'
    page.get_by_role('button',name='Accent color').click()
    page.get_by_role('button',name='Sky',exact=True).click()
    assert page.get_by_role('button',name='Sky',exact=True).get_attribute('aria-pressed')=='true'
    page.keyboard.press('Escape')
    page.screenshot(path=str(Path(os.environ.get('AAS_SCREENSHOT_DIR',tempfile.gettempdir()))/'canvas-light.png'))
    page.get_by_role('button',name='Switch to dark mode').click()
    captured=[]
    def intercept(route):
     raw=route.request.post_data_buffer
     captured.append(raw)
     route.fulfill(status=422,json={'detail':'Test payload capture'})
    page.route('**/api/projects',lambda route:intercept(route) if route.request.method=='POST' else route.continue_())
    submit.click()
    page.wait_for_timeout(300)
    assert captured
    raw=captured[0].decode('utf-8',errors='ignore')
    payload=json.loads(raw.split('name="config"\r\n\r\n',1)[1].split('\r\n--',1)[0])
    assert payload['cut_mode']=='dynamic' and payload['remove_silence']
    assert payload['style']=='Cinematic Editorial' and payload['color_treatment']=='natural'
    assert payload['framework']=='PAS' and not payload['unmirror'] and not payload['normalize_audio']
    assert payload['model']=='small-id' and payload['vocabulary']=='Brand test' and payload['reference_script']=='Hook: Rambut lepek?' and not payload['hook_text']
    print('POST config validated',payload)
   assert not errors,errors
   page.close()
   print(f'Canvas UI {width}x{height} OK')
  browser.close()
finally:
 server.terminate();server.wait(timeout=10)
