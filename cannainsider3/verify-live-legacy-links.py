"""Verify live HTML presentation, without changing frozen bytes."""
import sys,json,pathlib,concurrent.futures,urllib.request,urllib.parse,time
from html.parser import HTMLParser
ROOT=pathlib.Path(sys.argv[1])
origin='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev'
version='50099796-28ed-42b7-9641-a6174b21bb2f'
legacy='dusandvorak-byte.github.io'
prefix='/ai-advocate-evidence-lab'
class Links(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.old=[];self.local=[]
 def handle_starttag(self,tag,attrs):
  for key,val in attrs:
   if key not in ('href','src','action','poster') or not val:continue
   try:u=urllib.parse.urlsplit(val)
   except ValueError:continue
   if u.scheme in ('http','https') and u.netloc==legacy and (u.path==prefix or u.path.startswith(prefix+'/')):self.old.append(val)
   if not u.netloc and (u.path==prefix or u.path.startswith(prefix+'/')):self.local.append(val)
def get(path):
 u=origin+'/'+urllib.parse.quote(path,safe='/')
 req=urllib.request.Request(u,headers={'Cache-Control':'no-cache','User-Agent':'EvidenceLabMigrationCheck/1'})
 with urllib.request.urlopen(req,timeout=25) as r:
  assert r.status==200 and r.geturl()==u
  assert r.headers.get('X-CannaInsider-Version')==version,'version mismatch'
  return r.read().decode('utf-8')
def inspect(name):
 before=Links();before.feed((ROOT/name).read_text('utf-8'))
 after=Links();after.feed(get(name))
 assert not after.old,'old origin remains'
 # Every historical absolute local URL must appear after transformation.
 expected={urllib.parse.urlunsplit(('', '', u.path,u.query,u.fragment)) for u in map(urllib.parse.urlsplit,before.old)}
 missing=expected-set(after.local)
 assert not missing,'rewritten targets absent: '+str(len(missing))
 return len(before.old)
paths=sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*.html'))
start=time.monotonic();passed=0;rewrites=0;failures=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
 for name,f in zip(paths,[pool.submit(inspect,p) for p in paths]):
  try:rewrites+=f.result();passed+=1
  except Exception as e:failures.append({'path':name,'error':str(e)[:180]})
print(json.dumps({'html_passed':passed,'html_total':len(paths),'rewritten_links':rewrites,'failed':len(failures),'errors':failures[:20],'elapsed_ms':round((time.monotonic()-start)*1000)},ensure_ascii=False))
sys.exit(bool(failures))
