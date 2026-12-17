"""Authenticated editorial-only bytes in the existing Publisher manifest.

No PDF, data/API, arbitrary asset, or second write authority. Home pages are
never replaced: only their reviewed current-article link is updated.
"""
import base64
import hashlib
import io
import re
import stat
import zipfile
from html.parser import HTMLParser

PATH = re.compile(r"(?:index[.]html|en[.]html|news-feed[.]js|(?:zpravy|news)/[A-Za-z0-9_-]+[.]html)")
COMMIT = re.compile(r"[a-f0-9]{40}")
SHA = re.compile(r"[a-f0-9]{64}")
MAX_FILE=512*1024
MAX_TOTAL=2*1024*1024
HOME={"index.html":"zpravy","en.html":"news"}

def check(ok,message):
    if not ok: raise ValueError(message)

def digest(b):return hashlib.sha256(b).hexdigest()

class Nav(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.targets=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a" and "data-nav-current-article" in dict(attrs):
            self.targets.append(dict(attrs).get("href"))

def home_target(path,raw):
    parser=Nav();parser.feed(raw.decode("utf-8"))
    check(len(parser.targets)==1 and isinstance(parser.targets[0],str),"missing or ambiguous editorial home link")
    href=parser.targets[0].removeprefix("/ai-advocate-evidence-lab/").removeprefix("/")
    check(re.fullmatch(HOME[path]+r"/[A-Za-z0-9_-]+[.]html",href) and not href.endswith("/index.html"),"invalid editorial home target")
    return href

def validate(mapping):
    check(isinstance(mapping,dict) and len(mapping)<=80,"invalid editorial overlay inventory")
    total=0
    for path,e in mapping.items():
        check(isinstance(path,str) and PATH.fullmatch(path) and isinstance(e,dict)
              and COMMIT.fullmatch(e.get("source_sha","")) and SHA.fullmatch(e.get("artifact_sha256",""))
              and type(e.get("audit_run")) is int and e["audit_run"]>0,"invalid editorial entry identity")
        if path in HOME:
            check(set(e)=={"source_sha","audit_run","artifact_sha256","href"} and
                isinstance(e["href"],str) and re.fullmatch(HOME[path]+r"/[A-Za-z0-9_-]+[.]html",e["href"])
                and e["href"] in mapping and not e["href"].endswith("/index.html"),"editorial home target not in overlay")
        else:
            check(set(e)=={"source_sha","audit_run","artifact_sha256","sha256","size","base64"} and
                  type(e["size"]) is int and 0<e["size"]<=MAX_FILE and isinstance(e["base64"],str)
                  and len(e["base64"])<=((MAX_FILE+2)//3)*4,"invalid editorial body")
            b=base64.b64decode(e["base64"],validate=True)
            check(len(b)==e["size"] and digest(b)==e["sha256"] and not b.startswith(b"%PDF-"),"editorial body differs")
            b.decode("utf-8")
            total+=len(b)
    check(total<=MAX_TOTAL,"editorial overlay too large")
    return mapping

def apply(prior,web,raw_zip):
    """Selected members only. No extraction to disk and no archive replacement."""
    validate(prior)
    check(digest(raw_zip)==web["artifact_sha256"],"trusted editorial artifact digest")
    check(web["paths"] and len(web["paths"])==len(set(web["paths"])) and
          all(PATH.fullmatch(p) for p in web["paths"]),"unsupported editorial asset path")
    mapping=dict(prior)
    with zipfile.ZipFile(io.BytesIO(raw_zip)) as z:
        def read(path):
            found=[i for i in z.infolist() if i.filename==path]
            check(len(found)==1 and 0<found[0].file_size<=MAX_FILE and not found[0].is_dir()
                  and not stat.S_ISLNK(found[0].external_attr>>16),"missing, duplicate or unsafe editorial asset: "+path)
            return z.read(found[0])
        check(read(".source-commit").decode().strip()==web["source_sha"],"editorial source marker differs")
        for path in web["paths"]:
            b=read(path)
            e={k:web[k] for k in ("source_sha","audit_run","artifact_sha256")}
            if path in HOME:e["href"]=home_target(path,b)
            else:e.update(sha256=digest(b),size=len(b),base64=base64.b64encode(b).decode("ascii"))
            mapping[path]=e
    return validate(mapping)

def verify_delta(before,after,web):
    validate(before);validate(after)
    selected=set(web["paths"])
    check(set(after)==set(before)|selected and all(after[p]==e for p,e in before.items() if p not in selected),
          "unauthorized editorial overlay change")
    for p in selected:
        check(all(after[p][k]==web[k] for k in ("source_sha","audit_run","artifact_sha256")),"editorial authorization differs")
    return after
