"""Existing serialized Publisher's P2 combined read-only producer."""
import argparse, importlib.util, io,json,os,re,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;HERE=ROOT/'cannainsider3'
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_r498_review as r
import publisher_r498_citations_review as p
import publisher_r498_p2_combined as c
PATHS={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json',
 'slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def request(source,web,transport):
    return {'schema':'r498_p2_combined_read_only_request_v1','source_sha':source,'prior_run':p.PRIOR_RUN,
       'prior_receipt_sha256':p.PRIOR_RECEIPT_SHA,'citation_ledger_sha256':p.LEDGER_SHA,'public_transport':transport,
       'web':web,'production_authority':False}
def check_env(env):
    source=env.get('AUTH_SHA','')
    c.req(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')=='dusandvorak-byte/ai-advocate-evidence-lab'
      and env.get('GITHUB_REF')=='refs/heads/main' and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')=='relation-review'
      and env.get('PUBLISH_OPERATION')=='r498_p2_combined_review' and env.get('GITHUB_SHA')==source and c.p1.valid_commit(source),
      'protected exact P2 combined read-only dispatch')
    c.req(env.get('PRIOR_RECEIPT_RUN')==str(p.PRIOR_RUN) and env.get('PRIOR_RECEIPT_SHA')==p.PRIOR_RECEIPT_SHA
       and env.get('RELATION_REVIEW_SHA')==p.LEDGER_SHA and env.get('UI_SOURCE_SHA')==source and c.p1.valid_sha(env.get('UI_ARTIFACT_SHA')),
       'P2 exact protected combined review identities')
    for key in ('UI_AUDIT_RUN','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT'):
        c.req(re.fullmatch('[1-9][0-9]*',env.get(key,'')),'P2 exact run identity')
    return source

def exact_ui_artifact(a,contract,web,transport,receipt_raw):
    artifact=a.trusted_web_audit_artifact(web)
    raw=a.sync.api('actions/artifacts/'+str(artifact['id'])+'/zip',raw=True)
    c.req(0<len(raw)<=8*1024*1024 and c.sha(raw)==web['artifact_sha256'],'protected P2 editorial ZIP digest')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        c.req(len(z.namelist())==2 and set(z.namelist())=={'editorial-payload.zip','editorial-proof.json'} and
            0<z.getinfo('editorial-payload.zip').file_size<=5*1024*1024 and 0<z.getinfo('editorial-proof.json').file_size<=4096,
            'exact protected P2 editorial ZIP entries')
        inner=z.read('editorial-payload.zip');proof=r.load(z.read('editorial-proof.json'))
    source=web['source_sha']
    contract.verify_audit_proof(proof,source,c.sha(inner),transport)
    manifest,files=a.editorial_payload.verify_artifact(inner,source,c.sha(inner),web['paths'])
    descriptor={'design_source_sha':source,'payload_source_sha':source,'audit_run':web['audit_run'],'artifact_sha256':web['artifact_sha256'],'files':{}}
    actual={}
    for path in a.editorial_payload.inventory(web['paths']):
        b=a.editorial_payload.source_bytes(path,files[path])
        c.req(a.git_file(a.editorial_payload.GIT_PREFIX+path,source)==b,'P2 public UI artifact differs from immutable Git')
        descriptor['files'][path]={**manifest[path],'git_blob':c.git_blob(b)};actual[path]=b
    c.validate_overlay(receipt_raw,descriptor,actual)
    return descriptor,a.editorial_payload.payload_module(source,manifest,files),actual

def run():
    env=os.environ;source=check_env(env)
    a=module('r498_p2_activation',HERE/'activate-public-mirror.py');sync=a.sync
    ui=module('r498_p2_protected_ui_contract',HERE/'editorial-r498-p2-ui-contract.py')
    def guard():c.req(sync.branch('main')==source,'protected P2 combined review main moved')
    guard()
    # Existing protected source-only UI intent explicitly identifies the actual
    # successful credential-free public citation review. No caller-supplied raw data.
    intent=r.load(sync.raw(ui.INTENT,source));ui.intent_check(intent);transport=intent['public_transport']
    web={'source_sha':source,'audit_run':int(env['UI_AUDIT_RUN']),'artifact_sha256':env['UI_ARTIFACT_SHA'],'paths':sorted(ui.TARGET)}
    c.req(env.get('RELATION_CAPSULE_SHA')==r.sha(r.enc(request(source,web,transport))),'P2 exact combined request digest')
    rc=sync.receipt_for(p.PRIOR_RUN,evidence=True);prior_raw=rc.raw;prior=p.receipt_check(prior_raw)
    manifest=sync.prior_manifest_bytes(p.PRIOR_RUN,prior,None)
    ledger=sync.raw(p.LEDGER_PATH,source)
    c.req(c.sha(ledger)==p.LEDGER_SHA and ledger==(ROOT/p.LEDGER_PATH).read_bytes(),'exact P2 retained citation ledger')
    args=argparse.Namespace(config=HERE/'wrangler.production.json',checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,fixed_query,account,token=a.recipient_provider_inputs(args,guard)
    bindings=a.load(HERE/'production-bindings.json');zone=env.get('CANNAINSIDER_ZONE_ID','')
    c.req(re.fullmatch('[a-f0-9]{32}',zone),'P2 exact production zone identity')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID']
    def provider_check():
        guard();c.req(active()==latest()==p.PRIOR_VERSION,'P2 exact prior active/latest Worker')
        actual,observed=a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+p.PRIOR_VERSION),
            a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),p.PRIOR_VERSION)
        c.req(actual==cfg,'P2 protected production configuration differs');sync.capsule_contract.verify_bindings(bindings,observed)
        a.verify_provider_worker_module(details(p.PRIOR_VERSION),p.PRIOR_VERSION,p.PRIOR_MODULE)
    provider_check()
    db=cfg['d1_databases'][0]['database_id']
    def capture_pointer():
        rows=fixed_query(a.RECIPIENT_D1_READ);c.req(len(rows)==1 and rows[0]['revision']==p.PRIOR_REV,'exact P2 fixed D1 read')
        full=a.recipient_read_d1_release(account,env['CLOUDFLARE_D1_API_TOKEN'],db,p.PRIOR_REV)
        c.req(rows[0]=={k:full[k] for k in rows[0]},'exact P2 immutable row vs pointer differs');return full
    row=capture_pointer()
    public={h:{k:a.read_public(h,path,p.PRIOR_VERSION)[0] for k,path in PATHS.items()} for h in r.HOSTS}
    expected=p.review(prior_raw,public,manifest,ledger)
    public_proof=c.verify_public_review(sync,transport,expected,source=source)
    canonical,slalom,new_manifest,snapshot=c.rederive(prior_raw,public,manifest,ledger,row)
    restored_raw=sync.receipt_for(c.RESTORE_RUN,evidence=True).raw
    pdfs={}
    for h in r.HOSTS:
        body,headers=a.read_public(h,c.STALE_PATH,p.PRIOR_VERSION)
        c.req(headers.get('Content-Type','').split(';',1)[0].strip().lower()=='application/pdf','P2 historical restored public PDF MIME')
        pdfs[h]=body
    tree,entries,blobs,restoration=c.git_plan(sync,row['canonical_json'].encode(),canonical,restored_raw,pdfs)
    git_raw=sync.git_blob(c.GIT_PATHS[0],tree)
    desc,new_overlay,files=exact_ui_artifact(a,ui,web,transport,prior_raw)
    old_overlay=a.editorial_payload.retain_overlay_from_verified_receipt(prior,p.PRIOR_VERSION,p.PRIOR_MODULE,active(),latest(),a.git_file)
    a.editorial_readback(a.editorial_target_probes(prior['editorial_overlay']),p.PRIOR_VERSION,prior['editorial_overlay'])
    old_bundle=a.build_original_worker(ROOT,args.wrangler,cfg,manifest,prior['code_commit'],c.PRIOR_BUILDER_SHA,editorial_module=old_overlay)
    a.verify_provider_worker_module(details(p.PRIOR_VERSION),p.PRIOR_VERSION,p.PRIOR_MODULE,expected_bundle=old_bundle)
    candidate=a.build_original_worker(ROOT,args.wrangler,cfg,new_manifest,prior['code_commit'],source,editorial_module=new_overlay)
    proof=c.combined_review(receipt_raw=prior_raw,public=public,manifest_raw=manifest,ledger_raw=ledger,prior_row=row,
       public_transport=transport,public_proof_raw=public_proof,restore_receipt_raw=restored_raw,public_pdfs=pdfs,git_raw=git_raw,
       descriptor=desc,files=files,old_bundle=old_bundle,target_bundle=candidate,config_sha=c.sha(c.seal({'config':cfg,'bindings':bindings})),
       source_sha=source,run_id=int(env['GITHUB_RUN_ID']),run_attempt=int(env['GITHUB_RUN_ATTEMPT']))
    provider_check();c.req(capture_pointer()==row,'P2 raw D1 prior drift during protected review')
    for h in r.HOSTS:c.req(a.read_public(h,PATHS['release'],p.PRIOR_VERSION)[0]==public[h]['release'],'P2 prior live release changed')
    payload=c.seal(proof);dest=Path(env['RUNNER_TEMP'])/'r498-p2-combined-readonly-proof.json'
    c.req(not dest.exists() and not dest.is_symlink(),'P2 combined proof already exists')
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(payload)
    print(json.dumps({'status':proof['schema'],'proof_sha256':c.sha(payload),'production_authority':False,'documentary_citations':438}))
if __name__=='__main__':run()
