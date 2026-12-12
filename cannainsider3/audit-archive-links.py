"""Static local-link parity for the frozen public archive. No network or mutations."""
import json, pathlib, sys
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,unquote
from collections import Counter
ROOT=pathlib.Path(sys.argv[1])
HOST='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev'
LEGACY='dusandvorak-byte.github.io'
PREFIX='/ai-advocate-evidence-lab'
files={p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file()}
class Links(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.links=[];self.base=None
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='base' and a.get('href'): self.base=a['href']
  for attr in ('href','src','action','poster'):
   if a.get(attr):self.links.append((tag,attr,a[attr]))
def map_path(path):
 p=unquote(path)
 if p==PREFIX:p='/'
 elif p.startswith(PREFIX+'/'):p=p[len(PREFIX):]
 if p.endswith('/'):p+='index.html'
 if p.lstrip('/') in files:return True
 return (p.rstrip('/')+'/index.html').lstrip('/') in files
counts=Counter(); misses=Counter(); refs={}
for name in sorted(files):
 if not name.endswith('.html'):continue
 h=Links()
 try:h.feed((ROOT/name).read_text('utf-8'))
 except (UnicodeError,ValueError):counts['parse_error']+=1;continue
 counts['html']+=1
 base=urljoin(HOST+'/'+name,h.base or '')
 for tag,attr,link in h.links:
  if link.startswith(('#','data:','javascript:','mailto:','tel:')):continue
  try:u=urlsplit(urljoin(base,link))
  except ValueError:counts['invalid_url']+=1;continue
  if u.scheme not in ('http','https'):continue
  if u.netloc==LEGACY and (u.path==PREFIX or u.path.startswith(PREFIX+'/')):counts['absolute_legacy']+=1
  elif u.netloc in ('cannainsider.eu','www.cannainsider.eu'):counts['absolute_production']+=1
  elif u.netloc==urlsplit(HOST).netloc:counts['local']+=1
  else:counts['external']+=1;continue
  if map_path(u.path):counts['local_resolved']+=1
  else:
   counts['local_missing']+=1;misses[u.path]+=1;refs.setdefault(u.path,name)
print(json.dumps({'files':len(files),'counts':dict(counts),'missing_unique':len(misses),'top_missing':[{'path':p,'uses':n,'first_ref':refs[p]} for p,n in misses.most_common(25)]},ensure_ascii=False))
