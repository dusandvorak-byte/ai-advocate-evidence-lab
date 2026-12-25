"""Optional no-credential R500 OUT01 browser acceptance; existing ubuntu-24.04 CI.

Only exact candidate assets on loopback; exact bounded public JSON GETs or local
previously captured bilateral bytes. Does not install software or submit data.
A missing browser/fixture is a HOLD (exit 2), never a synthetic PASS.
"""
import argparse, contextlib, hashlib, http.server, json, mimetypes, os
import pathlib, re, shutil, socket, subprocess, sys, tempfile, threading, time
import urllib.parse, urllib.request, urllib.error
PINS={
 '/api/registry':'96fc133d8752e0f274ce9c6f0e2675eedb9eecec29030202c7b2e32fb3188376',
 '/api/release':'2c121faaa49b90ae2ae4f38ecea4e4e0f129a458f2d67351564b7c0b41009b86',
 '/data/documents-2026.json':'9a8df4b150f632fcc9c6702bea652d500471074e2166eb2b25ffd4eee87533e1',
 '/data/justice-slalom.json':'e115b5d753451791765a2199e7610af655d48e5e5ce7a8a2df6d766296c70eb7',
 '/data/institutions.json':'1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55',
}
ASSETS={
 'explorer/app.mjs':'4dbf4ef815b828a140a3c835dc62e971b34281e30b93b6ab651fd46feed83080',
 'explorer/case-cards.mjs':'74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
 'explorer/curated-labels.mjs':'5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
 'explorer/document-evidence.mjs':'114b718720775432a0ab6f43b144759612873bc9a5bc99dd71b69caea1901d09',
 'explorer/index.html':'2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
 'explorer/registry.mjs':'685fbc66dca7b01fc7b8531d175483378ada504a8d8f583cafb5e20517e12f7a',
 'explorer/spisovna.css':'0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
 'explorer/thematic.mjs':'cd42a4b0eedef5d19f198ceb190eb4ab53b6a425be24e3d4e5e6b31553e81207',
}
EXTRA_BLOBS={'brand.css':'a7839ddfcdc8f0073aa7510cf95fcc5aadbf0cb0','language-menu.css':'3cd93dd87140b7314d512d80c2740ee1670bdc27','assets/votruba/heart-red-grayscale.png':'47e59e104d6d593332afaea0637958b4ef06ec7e','auto-translate.js':'d916850116e6b810db511539c09e9d035a5a10ff'}
HOSTS=('cannainsider.eu','www.cannainsider.eu')
VERSION='863ed5c7-e45f-4e59-86de-f045ab13b2b2'
PARENT='doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni'
IDS=[PARENT]+[PARENT+'-part-0'+str(i) for i in range(2,7)]
RANGES=['1–21','22–48','49–63','64–78','79–93','94–107']
LIMIT=2_000_000
# Keep the existing deny-all external hostname resolver; permit only the
# already used local HTTP fixture origin and localhost.
LOOPBACK='127.0.0.1'
RESOLVER='MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'
HEALTH_PATH='/__out01-health.html'
HEALTH=b'<!doctype html><meta charset="utf-8"><title>OUT01 loopback</title><p id="out01-health">ready</p>'
RPC_LIMIT=65536

class Hold(Exception):pass
def require(v,why):
 if not v:raise AssertionError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise Hold('Unexpected fixture redirect')
def load_fixture(directory=None):
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 fixtures={}
 for path,pin in PINS.items():
  values=[]
  for host in HOSTS:
   if directory:
    p=directory/(host+'-'+path.lstrip('/').replace('/','_'))
    if not p.is_file():raise Hold('Exact bilateral fixture missing: '+path)
    data=p.read_bytes()
   else:
    try:
     url='https://'+host+path
     # Same honest identification already used by the existing Publisher's
     # read_host_raw/read_public transport for these exact public readbacks.
     # No credentials, cookies, redirect, impersonation, or retry on denial.
     req=urllib.request.Request(url,method='GET',headers={'Cache-Control':'no-cache','User-Agent':'CannaInsider-public-sync-readback/1.0'})
     with opener.open(req,timeout=12) as res:
      if res.status!=200 or res.geturl()!=url or res.headers.get_content_type()!='application/json' or res.headers.get('x-cannainsider-version')!=VERSION:raise Hold('Current live fixture not exact prior version: '+path)
      data=res.read(LIMIT+1)
    except Hold:raise
    except urllib.error.HTTPError as e:
     # Report only status/allowlisted host+path and validated CF-Ray. Do not
     # read an error body (which may be access restriction), change identity,
     # try another origin, or automatically retry denied credentials.
     ray=(e.headers.get('CF-Ray','') if e.headers else '')
     ray=ray if re.fullmatch(r'[a-fA-F0-9]{12,24}-[A-Z]{3}',ray) else None
     status=int(e.code);e.close()
     raise Hold('Public fixture HTTP '+str(status)+' '+host+path+(' CF-Ray '+ray if ray else ''))
    except Exception as e:raise Hold('Public fixture unavailable: '+host+path+' '+type(e).__name__)
   if len(data)>LIMIT or digest(data)!=pin:raise Hold('Exact R500 fixture drift: '+path)
   json.loads(data);values.append(data)
  require(values[0]==values[1],'Bilateral source differs');fixtures[path]=values[0]
 c=json.loads(fixtures['/data/documents-2026.json'])['documents']
 require(len(c)==500 and len({d['id'] for d in c})==500 and set(IDS)<=set(d['id'] for d in c),'Canonical IDs differ')
 sl=json.loads(fixtures['/data/justice-slalom.json'])['rows']
 require([(r['document_id'],r['recipient_id']) for r in sl if r['document_id'] in IDS]==[(PARENT,'CZ-KS-BRN'),(PARENT,'CZ-NSZ')],'Exact Slalom roles differ')
 return fixtures
def load_assets(repo):
 files={}
 for path,pin in ASSETS.items():
  p=repo/'web'/path
  if not p.is_file() or digest(p.read_bytes())!=pin:raise Hold('Candidate asset pin differs: '+path)
  files['/'+path]=p.read_bytes()
 for path,pin in EXTRA_BLOBS.items():
  p=repo/'web'/path
  if not p.is_file() or blob(p.read_bytes())!=pin:raise Hold('Existing auxiliary asset pin differs: '+path)
  files['/'+path]=p.read_bytes()
 p=repo/'web/data/institutions.json'
 if not p.is_file():raise Hold('Institution dictionary missing')
 # Protected R500 dictionary matches retained editorial receipt.
 data=p.read_bytes()
 require(digest(data)==DICT_PIN,'Institution dictionary pin differs');files['/data/institutions.json']=data
 return files
DICT_PIN='1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55'
def choose_browser():
 driver=shutil.which('chromedriver')
 if not driver and os.getenv('CHROMEWEBDRIVER'):driver=str(pathlib.Path(os.environ['CHROMEWEBDRIVER'])/'chromedriver')
 chrome=shutil.which('google-chrome') or shutil.which('chromium')
 if not driver or not chrome:raise Hold('Preinstalled Chrome/ChromeDriver absent; no install')
 try:
  versions=[subprocess.check_output([p,'--version'],text=True,timeout=5).strip() for p in (chrome,driver)]
 except Exception:raise Hold('Preinstalled browser/driver cannot execute')
 major=[re.search(r'\b(\d+)\.\d+\.\d+',v) for v in versions]
 if not all(major) or major[0].group(1)!=major[1].group(1):raise Hold('Preinstalled browser/driver major versions disagree')
 return chrome,driver,versions
class Handler(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  path=urllib.parse.urlsplit(self.path).path.removeprefix('/ai-advocate-evidence-lab')
  if path.endswith('/'):path+='index.html'
  data=self.server.files.get(path)
  if data is None:self.send_error(404);return
  typ='application/json' if path.startswith('/api/') else 'text/javascript' if path.endswith(('.mjs','.js')) else mimetypes.guess_type(path)[0] or 'application/octet-stream'
  self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Content-Length',str(len(data)));self.send_header('x-cannainsider-version',VERSION);self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
 def log_message(self,*a):pass
@contextlib.contextmanager
def serve(files):
 require(HEALTH_PATH not in files,'Health route collision')
 srv=http.server.ThreadingHTTPServer((LOOPBACK,0),Handler);srv.files={**files,HEALTH_PATH:HEALTH}
 t=threading.Thread(target=srv.serve_forever,daemon=True);t.start()
 try:yield f'http://{LOOPBACK}:{srv.server_port}'
 finally:srv.shutdown();srv.server_close();t.join(timeout=3)
def free_port():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def rpc_error(status,value):
 # ChromeDriver is local; report only bounded W3C error and network code.
 # Never print raw driver body, stacktrace, session ID, content or URL.
 v=value if isinstance(value,dict) else {}
 code=v.get('error')
 code=code if isinstance(code,str) and re.fullmatch(r'[a-z ]{1,40}',code) else 'unknown driver error'
 message=v.get('message')
 message=message if isinstance(message,str) else ''
 net=re.search(r'\bnet::ERR_[A-Z0-9_]{1,60}\b',message)
 kind=next((x for x in ('timed out receiving message','chrome not reachable','disconnected','tab crashed') if x in message.lower()),None)
 return Hold('Local ChromeDriver HTTP '+str(status)+' '+code+(' '+net.group(0) if net else ' '+kind if kind else ''))
def rpc(base,method,path,body=None):
 u=urllib.parse.urlsplit(base)
 require(u.scheme=='http' and u.hostname==LOOPBACK and u.port and not u.username and not u.password and not u.path and not u.query and not u.fragment,'Driver RPC outside loopback')
 data=None if body is None else json.dumps(body).encode()
 req=urllib.request.Request(base+path,data=data,method=method,headers={'Content-Type':'application/json'})
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 try:
  with opener.open(req,timeout=15) as res:
   raw=res.read(RPC_LIMIT+1)
   if len(raw)>RPC_LIMIT:raise Hold('Local ChromeDriver response exceeds limit')
   result=json.loads(raw)
 except urllib.error.HTTPError as e:
  try:
   raw=e.read(RPC_LIMIT+1)
   result=json.loads(raw) if len(raw)<=RPC_LIMIT else {}
  except (ValueError,OSError):result={}
  finally:e.close()
  raise rpc_error(e.code,result.get('value') if isinstance(result,dict) else None)
 val=result.get('value')
 if isinstance(val,dict) and val.get('error'):raise rpc_error(200,val)
 return val
def wait(fn,why):
 until=time.monotonic()+12
 while time.monotonic()<until:
  if fn():return
  time.sleep(.15)
 raise AssertionError(why)
@contextlib.contextmanager
def session(chrome,driver,width,height):
 port=free_port();base=f'http://127.0.0.1:{port}';p=subprocess.Popen([driver,'--port='+str(port),'--allowed-ips=127.0.0.1'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 sid=None
 try:
  def ready():
   if p.poll() is not None:raise Hold('ChromeDriver exited')
   try:return rpc(base,'GET','/status').get('ready')
   except Exception:return False
  wait(ready,'ChromeDriver not ready')
  args=['--headless=new','--disable-dev-shm-usage','--disable-background-networking','--no-proxy-server','--host-resolver-rules='+RESOLVER,'--window-size='+str(width)+','+str(height)]
  value=rpc(base,'POST','/session',{'capabilities':{'alwaysMatch':{'browserName':'chrome','goog:chromeOptions':{'binary':chrome,'args':args}}}})
  sid=value['sessionId'];endpoint='/session/'+sid
  def call(method,path,body=None):return rpc(base,method,endpoint+path,body)
  def cdp(cmd,params):return call('POST','/goog/cdp/execute',{'cmd':cmd,'params':params})
  cdp('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':1,'mobile':width<500})
  cdp('Page.addScriptToEvaluateOnNewDocument',{'source':'window.__ciErrors=[];addEventListener("error",e=>{if(e.error)window.__ciErrors.push(String(e.error))});addEventListener("unhandledrejection",e=>window.__ciErrors.push(String(e.reason)));'})
  yield call
 finally:
  if sid:
   try:rpc(base,'DELETE','/session/'+sid)
   except Exception:pass
  p.terminate()
  try:p.wait(timeout=4)
  except subprocess.TimeoutExpired:p.kill();p.wait()
def accept(call,origin,lang,width):
 def js(script,*args):return call('POST','/execute/sync',{'script':script,'args':args})
 def go(path):call('POST','/url',{'url':origin+path})
 def click(selector):
  el=call('POST','/element',{'using':'css selector','value':selector})
  call('POST','/element/'+el['element-6066-11e4-a52e-4f735466cecf']+'/click',{})
 def same_width():return js('return document.documentElement.scrollWidth<=innerWidth && innerWidth===arguments[0]',width)
 def loaded():return js('return document.getElementById("liveStatus")?.innerText.includes("500")')
 def drawer(id):return js('return document.querySelector("#drawer.open")?.dataset.doc===arguments[0]',id)
 # Prove actual Chrome local transport before testing any Explorer UI.
 go(HEALTH_PATH)
 require(js('return location.origin===arguments[0]&&document.title==="OUT01 loopback"&&document.querySelector("#out01-health")?.textContent==="ready"',origin),'Browser loopback health page differs')
 root='/explorer/?lang='+lang
 go(root+'&view=all&q='+urllib.parse.quote('29 A 93/2026'));wait(loaded,'Exact registry did not load')
 sel='#results tr details[data-technical-parts]'
 require(js('return document.querySelectorAll(arguments[0]).length',sel)==1,'Expected one logical search result group')
 click(sel+' summary')
 rows=js('return [...document.querySelectorAll(arguments[0]+" li")].map(x=>[x.querySelector("button").dataset.doc,x.querySelector("a").getAttribute("href"),x.innerText])',sel)
 require(len(rows)==6 and [r[0] for r in rows]==IDS,'Six direct record IDs differ')
 for i,r in enumerate(rows):require(r[1].endswith('part-0'+str(i+1)+'.pdf') and RANGES[i] in r[2],'Part path or range differs')
 click(sel+' button[data-doc="'+IDS[-1]+'"]');wait(lambda:drawer(IDS[-1]),'Child drawer did not open')
 require(js('return !!document.querySelector("#drawer button[data-doc=\\""+arguments[0]+"\\"]")',PARENT),'Parent role navigation absent')
 for i,id in enumerate(IDS):
  go(root+'&view=all#'+id);wait(lambda:drawer(id),'Direct record URL did not open')
  require(js('return !!document.querySelector("#drawer a[href$=\\"part-0"+arguments[0]+".pdf\\"]")',str(i+1)),'Direct record PDF link differs')
  require(same_width(),'Drawer viewport overflow')
 go(root+'&view=graph&doc='+PARENT+'&context=1')
 wait(lambda:js('return !!document.querySelector("#graphNetwork [data-technical-parts]")'),'Graph composition missing')
 require(js('return document.querySelectorAll("#graphNetwork [data-technical-parts] button[data-doc]").length')==6,'Graph group does not expose all six')
 require(js('return [...document.querySelectorAll("#graphNetwork .spoke [data-doc]")].every(x=>!arguments[0].includes(x.dataset.doc))',IDS),'Technical composition counted as process spoke')
 require(same_width() and js('return window.__ciErrors.length')==0,'Graph overflow or JS error')
 return {'lang':lang,'width':width,'direct_drawers':6,'graph_composition':6,'PASS':True}
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--repo',type=pathlib.Path,default=pathlib.Path('.'));ap.add_argument('--fixture-dir',type=pathlib.Path);ap.add_argument('--verify-inputs-only',action='store_true');args=ap.parse_args()
 try:
  fixtures=load_fixture(args.fixture_dir);assets=load_assets(args.repo)
  if args.verify_inputs_only:
   print(json.dumps({'status':'INPUTS_VALID_ONLY','source_snapshot':'R500','records':500,'public_paths':len(fixtures),'assets':len(assets)}));return 0
  chrome,driver,versions=choose_browser()
  with serve({**fixtures,**assets}) as origin:
   results=[]
   for lang,width in [('cs',320),('en',390),('cs',1440),('en',1440)]:
    with session(chrome,driver,width,900) as call:results.append(accept(call,origin,lang,width))
  print(json.dumps({'status':'PASS','scope':'actual browser against exact R500 input and candidate Explorer assets; not production Worker deployment','versions':versions,'results':results},ensure_ascii=False));return 0
 except Hold as e:print(json.dumps({'status':'HOLD','reason':str(e)}));return 2
if __name__=='__main__':sys.exit(main())
