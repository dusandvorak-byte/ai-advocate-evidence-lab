"""Prepare the Cloudflare archive-repair overlay from an already LIVE GitHub release.

Read-only network access to the existing public repository and GitHub Pages.
No intake, original archive access, write credentials, upload, or deployment.
Output is a new local directory. Stage only exact public copies via the
existing R2 mirror procedure; verify all objects before activating a manifest.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request

REPO="dusandvorak-byte/ai-advocate-evidence-lab"
SITE="https://dusandvorak-byte.github.io/ai-advocate-evidence-lab/"
SHA=re.compile(r"[a-f0-9]{64}")
COMMIT=re.compile(r"[a-f0-9]{40}")
PATH=re.compile(r"documents/(?:[A-Za-z0-9_-]+/)+[A-Za-z0-9_.-]+\.pdf")
PUBLIC_FIELDS=("pdf","sha256","source_original_sha256","source_public_size_bytes",
 "source_public_page_count","verification_status","public_copy_note","approval_receipt","repair_history")
def require(value,message):
    if not value:raise ValueError(message)
def digest(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(Path(p).read_bytes())
def api(path,raw=False):
    args=["gh","api","--method","GET","repos/"+REPO+"/"+path]
    if raw:args.extend(["-H","Accept: application/vnd.github.raw+json"])
    data=subprocess.check_output(args,timeout=120)
    return data if raw else json.loads(data)
def branch():
    return api("git/ref/heads/gh-pages")["object"]["sha"]
def live(rel):
    url=SITE+urllib.parse.quote(rel,safe="/")
    req=urllib.request.Request(url,headers={"User-Agent":"CannaInsider-public-sync-readback/1.0","Cache-Control":"no-cache"})
    with urllib.request.urlopen(req,timeout=45) as r:
        require(r.status==200 and r.geturl()==url,"live GitHub Pages identity mismatch")
        b=r.read(64*1024*1024+1)
        require(len(b)<=64*1024*1024,"public copy too large")
        return b
def public_blob(rel,commit,tree):
    e=tree.get(rel)
    require(e and e["type"]=="blob" and e["mode"]=="100644","missing exact public Git blob")
    b=api("contents/"+urllib.parse.quote(rel,safe="/")+"?ref="+commit,raw=True)
    require(len(b)==e["size"] and hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()==e["sha"],"Git blob differs")
    require(live(rel)==b,"live GitHub Pages differs from pinned branch")
    return b
def select(published,baseline,old_manifest,commit,files,read_pdf):
    """Pure selection from verified published metadata and exact physical bytes."""
    original={r["id"]:r for r in baseline["documents"]}
    current={r["id"]:r for r in published["documents"]}
    require(len(original)==len(baseline["documents"]) and len(current)==len(published["documents"]),"duplicate canonical ID")
    retained={r["id"]:r for r in old_manifest["repairs"]}
    require(len(retained)==len(old_manifest["repairs"]),"duplicate retained repair")
    out=[];payloads={}
    for key,d in current.items():
        p=d.get("public") or {};history=p.get("repair_history")
        if not history:continue
        rel=p.get("pdf","");h=p.get("sha256","");src=p.get("source_original_sha256","")
        a=original.get(key);require(a is not None,"repair of nonfrozen document requires another reviewed route")
        old=a.get("sha256")
        require(PATH.fullmatch(rel) and SHA.fullmatch(h) and SHA.fullmatch(src) and
                isinstance(old,str) and SHA.fullmatch(old) and a.get("pdf")=="/"+rel and
                a.get("registry_sha256")==old and a.get("integrity")=="registry_hash_match" and h!=old,"archive target mismatch")
        require(files.get(rel)==old and files.get("web/"+rel)==old,"frozen root/mirror mismatch")
        require(all(k in p for k in PUBLIC_FIELDS),"incomplete published repair metadata")
        require(isinstance(history,list) and history and all(isinstance(r,dict) for r in history),"repair history shape")
        prev=None
        for r in history:
            require(r.get("id")==key and r.get("path")==rel and r.get("source_original_sha256")==src and
                    SHA.fullmatch(str(r.get("old_sha256",""))) and SHA.fullmatch(str(r.get("new_sha256",""))) and
                    (prev is None or prev==r["old_sha256"]) and r["old_sha256"]!=r["new_sha256"],"repair history identity")
            prev=r["new_sha256"]
        require(prev==h,"published repair chain mismatch")
        m={"id":key,"path":"/"+rel,"archive_sha256":old,"source_gh_pages_commit":commit,
           "size":p["source_public_size_bytes"],"public":{k:p[k] for k in PUBLIC_FIELDS},
           "object_key":"legacy-public-mirror/"+h+".pdf"}
        prior=retained.pop(key,None)
        if prior:
            require(prior["path"]==m["path"] and prior["archive_sha256"]==old and
                    history[:len(prior["public"]["repair_history"])]==prior["public"]["repair_history"],"repair history rollback")
            if prior["public"]==m["public"]:m=prior
        data=read_pdf(rel)
        require(digest(data)==h and len(data)==m["size"] and data.startswith(b"%PDF-"),"published replacement byte mismatch")
        require(read_pdf("web/"+rel)==data,"published mirror differs")
        require(h not in payloads,"duplicate repaired PDF digest")
        out.append(m);payloads[h]=data
    require(not retained,"published repair disappeared")
    return {"schema_version":1,"repairs":sorted(out,key=lambda x:x["id"])},payloads
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-gh-pages",required=True)
    parser.add_argument("--output",required=True)
    args=parser.parse_args();commit=args.expected_gh_pages
    require(COMMIT.fullmatch(commit) and branch()==commit,"gh-pages moved")
    output=Path(args.output).resolve();require(not output.exists(),"output already exists")
    here=Path(__file__).resolve().parent
    baseline=load(here/"archive-registry-baseline.json")
    frozen=load(here/"archive-baseline-69a15a5.json")
    files={f["path"]:f["sha256"] for f in frozen["files"]}
    old=load(here/"archive-repairs.json")
    raw=api("git/trees/"+commit+"?recursive=1")
    require(not raw["truncated"],"public tree truncated")
    tree={e["path"]:e for e in raw["tree"] if e["type"]=="blob"}
    marker=public_blob(".source-commit",commit,tree).decode().strip()
    require(COMMIT.fullmatch(marker) and public_blob("web/.source-commit",commit,tree).decode().strip()==marker,"source commit mismatch")
    b=public_blob("data/documents-2026.json",commit,tree)
    require(public_blob("web/data/documents-2026.json",commit,tree)==b,"published registry mirrors differ")
    manifest,payloads=select(json.loads(b),baseline,old,commit,files,lambda rel:public_blob(rel,commit,tree))
    require(branch()==commit,"gh-pages changed during preparation")
    output.mkdir()
    (output/"archive-repairs.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    for h,data in payloads.items():
        (output/(h+".pdf")).write_bytes(data)
    print(json.dumps({"gh_pages":commit,"source_commit":marker,"repairs":len(manifest["repairs"]),"public_bytes":sum(map(len,payloads.values())),"deployment_authorized":False}))
if __name__=="__main__":main()
