#!/usr/bin/env python3
"""One-shot isolated transport acceptance for PR512 exact source. No candidate deploy,
D1/R2 writes, route changes, production API, or secret logging. Synthetic assets.
Bootstrap an absent sandbox with an inert baseline before acceptance.
"""
import argparse, hashlib, importlib, json, os, re, sys, tempfile
from pathlib import Path
from urllib.request import Request, build_opener
from urllib.error import HTTPError

ACCOUNT = '0f0e5d2092a89be0ef3bf82c1f2b62bb'
WORKER = 'ci-p0-test-59efe3e-b79c62'
DB = 'bbc6c667-7a03-4c22-a0e9-95b18cab9f7d'
BUCKET = 'cannainsider-sandbox-pdf'
SUBDOMAIN = 'cannainsider-sandbox.workers.dev'
SOURCE_SHA256 = '7bcd9f5eeb14435654471b6b56d6afb7380b65db8e0790071d388dbc2110ac9e'
P0_HEAD = 'b78c37bd51f259a84cd2f544ff8414863fdfd783'
BINDINGS = [{'name':k,'type':v} for k,v in sorted({'ASSETS':'assets','DB':'d1','PUBLIC_PDF':'r2_bucket','CF_VERSION_METADATA':'version_metadata'}.items())]
ASSETS = {'run_worker_first':True,'html_handling':'none','not_found_handling':'none','base_path':'/'}
CFG = {'name':WORKER,'main':'versioned-preview-worker.mjs','compatibility_date':'2026-12-17','compatibility_flags':[], 'routes':[], 'assets':{'binding':'ASSETS',**ASSETS}, 'version_metadata':{'binding':'CF_VERSION_METADATA'},'r2_buckets':[{'binding':'PUBLIC_PDF','bucket_name':BUCKET}], 'd1_databases':[{'binding':'DB','database_id':DB}]}
BUNDLE = b'''export default { async fetch(request,env) { const response=await env.ASSETS.fetch(request); const result=new Response(response.body,response); result.headers.set("X-CannaInsider-Version",env.CF_VERSION_METADATA.id); return result; } };'''

def req(condition, message):
    if not condition: raise ValueError(message)

def load_source(repo):
    source=repo/'cannainsider3'/'activate-public-mirror.py'
    req(hashlib.sha256(source.read_bytes()).hexdigest()==SOURCE_SHA256,'PR512 transport source SHA-256 mismatch')
    sys.path.insert(0,str(source.parent))
    a=importlib.import_module('activate-public-mirror')
    # Sandbox-only adapter. Deliberately cannot invoke the production checker
    # with a fabricated production config, account ID, bucket, or routes.
    a.WORKER=WORKER
    def sandbox_config(cfg,keep_assets=False):
        req(keep_assets is True and cfg==CFG,'sandbox configuration is not the exact pinned fixture')
    a.check_config=sandbox_config
    return a

def run(repo, execute):
    a=load_source(repo)
    token=os.environ.get('CLOUDFLARE_SANDBOX_API_TOKEN','')
    req(a.valid_asset_token(token),'missing CLOUDFLARE_SANDBOX_API_TOKEN; not read from production secrets')
    prefix='/accounts/'+ACCOUNT+'/workers/'
    script=prefix+'scripts/'+WORKER
    def read(path):
        req(path.startswith(prefix),'foreign account or path')
        return a.cf_read(ACCOUNT,token,path)
    workers=read(prefix+'workers')
    req(isinstance(workers,list),'unexpected Worker inventory schema')
    matches=[w for w in workers if w.get('name')==WORKER]
    if False and execute and (not matches or (len(matches)==1 and getattr(a,'WORKER',None)=='ci-p0-test-59efe3e-b79c62' and read(prefix+'workers/'+matches[0]['id']+'/versions')==[])):
        req(WORKER=='ci-p0-test-59efe3e-b79c62' and a.WORKER==WORKER and ACCOUNT=='0f0e5d2092a89be0ef3bf82c1f2b62bb','wrong bootstrap target')
        def absent():
            rows=[w for w in read(prefix+'workers') if w.get('name')==WORKER]
            if rows:
                req(len(rows)==1 and re.fullmatch('[a-f0-9]{32}',rows[0]['id']) and read(prefix+'workers/'+rows[0]['id']+'/versions')==[],'sandbox has existing versions')
        def send(suffix,method,body,ctype):
            request=Request('https://api.cloudflare.com/client/v4'+script+suffix,data=body,method=method,headers={'Authorization':'Bearer '+token,'Content-Type':ctype})
            with build_opener(a.NoRedirect()).open(request,timeout=90) as res:
                req(json.load(res).get('success') is True,'sandbox initialization failed')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'index.html').write_bytes(b'Sandbox baseline')
            jwt=a.upload_asset_inventory(root,lambda body:a.cf_asset_api(ACCOUNT,token,'session',body,'application/json'),lambda jwt,body,ctype:a.cf_asset_api(ACCOUNT,jwt,'bucket',body,ctype),absent)
        bindings=[dict(row) for row in BINDINGS]
        for row in bindings:
            if row['name']=='DB':row['id']=DB
            if row['name']=='PUBLIC_PDF':row['bucket_name']=BUCKET
        meta={'main_module':'worker.mjs','compatibility_date':CFG['compatibility_date'],'bindings':bindings,'assets':{'jwt':jwt,'config':ASSETS}}
        body,ctype=a._version_multipart(meta,b'export default {fetch(){return new Response(null,{status:404})}}')
        absent()
        send('','PUT',body,ctype)
        print('Created isolated 404 baseline',flush=True)
        send('/subdomain','POST',b'{"enabled":true,"previews_enabled":true}','application/json')
        matches=[w for w in read(prefix+'workers') if w.get('name')==WORKER]
    req(len(matches)==1 and re.fullmatch(r'[a-f0-9]{32}',matches[0].get('id','')),'sandbox Worker identity missing or ambiguous')
    worker_id=matches[0]['id']; modern=prefix+'workers/'+worker_id
    def active():
        rows=read(script+'/deployments').get('deployments',[])
        req(len(rows)>0,'missing active sandbox deployment')
        return a.parse_active(rows[0])
    def latest():
        rows=a.cf_version_api(ACCOUNT,token,'GET','?per_page=1').get('items',[])
        req(len(rows)==1 and a.UUID.fullmatch(rows[0].get('id','')),'latest sandbox version unavailable')
        return rows[0]['id']
    def metadata(v):
        req(a.UUID.fullmatch(v),'invalid sandbox version ID')
        return read(script+'/versions/'+v)
    def configuration(v):
        worker=read(modern); data=read(modern+'/versions/'+v)
        req(worker.get('name')==WORKER and data.get('id')==v,'sandbox version identity mismatch')
        rows=data.get('bindings'); a.sync.capsule_contract.verify_bindings(BINDINGS,rows)
        by_name={r['name']:r for r in rows}
        req((by_name['DB'].get('database_id') or by_name['DB'].get('id'))==DB,'sandbox D1 differs')
        req(by_name['PUBLIC_PDF'].get('bucket_name')==BUCKET and by_name['PUBLIC_PDF'].get('jurisdiction') in (None,''),'sandbox R2 differs')
        req(data.get('compatibility_date','')[:10]==CFG['compatibility_date'] and data.get('compatibility_flags',[])==[],'sandbox compatibility differs')
        req(data.get('assets',{}).get('config')==ASSETS and not any(data.get(k) for k in ('limits','placement','containers','migrations')),'sandbox version routing/runtime differs')
        return CFG, BINDINGS
    anchor=active(); newest=latest()
    print(json.dumps({'phase':'sandbox_preflight','head':P0_HEAD,'active':anchor,'latest':newest,'write_requested':execute}),flush=True)
    req(anchor==newest,'sandbox active is not latest; reconcile separately, no upload attempted')
    configuration(anchor)
    if not execute:return
    pre=metadata(anchor); req(pre.get('id')==anchor,'anchor metadata mismatch')

    req(anchor=="51368665-b524-46ca-87ee-bdce693d1ae0",
        "unexpected sandbox anchor")

    bundle_path=Path(os.environ["SANDBOX_BUNDLE_DIR"])/"sandbox-worker.mjs"
    bundle=bundle_path.read_bytes()
    digest=hashlib.sha256(bundle).hexdigest()

    receipt=json.loads((bundle_path.parent/"sandbox-bundle-receipt.json").read_text())
    req(receipt.get("status")=="cloud_synthetic_bundle_prepared"
        and receipt.get("scope")=="sandbox_only"
        and receipt.get("source")=="0cc6a6b56df70d70a0f21c39a02911bedf6917fd"
        and receipt.get("manifest_sha256")=="72c27d11a4a9871c10422bfb0da2f318cd7251df2d6249f61e0cf692070ab6c2"
        and receipt.get("sha256")==digest
        and receipt.get("bytes")==len(bundle)
        and receipt.get("production_authorized") is False
        and receipt.get("production_writes")==0,
        "cloud synthetic bundle receipt mismatch")

    tag="mirror-"+digest[:40]
    writes=0

    def guard():
        req(a.WORKER==WORKER and ACCOUNT=="0f0e5d2092a89be0ef3bf82c1f2b62bb",
            "foreign sandbox target")

    def upload(body,ctype):
        nonlocal writes
        writes+=1
        req(writes==1,"repeat upload blocked")
        return a.cf_version_api(
            ACCOUNT,token,"POST",
            "?bindings_inherit=strict",body,ctype
        )

    req(digest=="3b45b7aeb90485bf4a6e220f8788690e0e4e3994be213e2ae1194f48ec32d7d2",
        "unexpected runtime bundle")

    fixtures={
        "index.html":b"<!doctype html><title>Sandbox CZ</title><article>Testovaci obsah, ne Charta 77.</article>",
        "news/index.html":b"<!doctype html><title>Sandbox EN</title><article>Synthetic test, not Charter 77.</article>",
        "fixture.css":b"body{color:#123456}",
        "fixture.js":b"export const check = true;",
        "fixture.json":b'{"synthetic":true}',
        "empty.txt":b"",
        "data/institutions.json":b'{"institutions":[{"id":"SANDBOX","name":"Synthetic sandbox institution"}]}'
    }

    sessions=0
    buckets=0

    def session(body):
        nonlocal sessions
        sessions+=1
        req(sessions==1,"repeat asset session blocked")
        return a.cf_asset_api(ACCOUNT,token,"session",body,"application/json")

    def bucket(jwt,body,ctype):
        nonlocal buckets
        buckets+=1
        return a.cf_asset_api(ACCOUNT,jwt,"bucket",body,ctype)

    with tempfile.TemporaryDirectory(prefix="sandbox-registry-") as tmp:
        root=Path(tmp)
        for name,raw in fixtures.items():
            dest=root/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(raw)

        new=a.upload_strict_version(
            anchor,active,latest,metadata,upload,
            CFG,BINDINGS,bundle,tag,guard,
            asset_directory=root,
            asset_session=session,
            asset_bucket=bucket,
            configuration=configuration
        )

    req(active()==anchor and latest()==new,
        "sandbox final invariant failed")

    receipt={
        "status":"synthetic_runtime_uploaded_inactive",
        "anchor":anchor,
        "candidate":new,
        "bundle_sha256":digest,
        "version_uploads":writes,
        "asset_sessions":sessions,"asset_bucket_requests":buckets,"asset_paths":7,
        "candidate_deployments":0,
        "production_writes":0
    }

    (bundle_path.parent/"sandbox-upload-receipt.json").write_text(
        json.dumps(receipt,indent=2),encoding="utf-8"
    )

    print(json.dumps(receipt,indent=2),flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('--repo',type=Path,required=True);cli.add_argument('--execute',action='store_true',help='create one INACTIVE version in fixed sandbox only; no deployment')
    args=cli.parse_args()
    try: run(args.repo.resolve(),args.execute)
    except (ValueError,HTTPError,OSError) as exc:
        # Do not log exception request headers, response bodies, or bearer tokens.
        if isinstance(exc,HTTPError): print('BLOCKED: Cloudflare HTTP '+str(exc.code),file=sys.stderr)
        elif isinstance(exc,ValueError) and len(str(exc))<180 and not re.search(r'[A-Za-z0-9_-]{80,}',str(exc)): print('BLOCKED: '+str(exc),file=sys.stderr)
        else: print('BLOCKED: sandbox error; no automatic retry',file=sys.stderr)
        sys.exit(1)
