"""One exact read-only MV review inside existing protected relation-review job."""
import argparse, importlib.util, json, os, re, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;HERE=ROOT/'cannainsider3'
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_mv_metadata_review as c
PRIOR_RUN=51780785592
LEDGER='.release/cannainsider-source/mv-metadata-correction-review.json'
MODE='r498_mv_metadata_review'
BASE_SOURCE='9978aa759ba78b7e4f80611661b919b54836f2bd'
CANDIDATE_SHA='80570ea29b6dc56bf3898864508ee4781ed9b4a8e72999705e3c781c8f875164'
CANDIDATE_PATH='cannainsider3/runtime-godot.mv-reviewed.mjs'
REVIEW_PATHS={'.github/workflows/cannainsider-publish.yml','cannainsider3/activate-public-mirror.py','cannainsider3/runtime-godot.mv-reviewed.mjs','cannainsider3/r498-protected-mv-review.py','cannainsider3/r498-protected-mv-apply.py','cannainsider3/sync-public-mirrors.py','ops/release-pipeline/test_publisher_mv_metadata_review.py','ops/release-pipeline/mv_metadata_delta.py','ops/release-pipeline/publisher_mv_metadata_review.py',LEDGER}
PUBLIC_PATHS={'release':'/api/release','api':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json'}
def seal(o):return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'
def request(source):
    return {'schema':'r498_mv_exact_read_only_request_v1','source_sha':source,'prior_run':PRIOR_RUN,'prior_receipt_sha256':c.RECEIPT_SHA,'ledger_sha256':c.LEDGER_SHA,'production_authority':False}
def env_check(env):
    source=env.get('AUTH_SHA','')
    c.require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')=='dusandvorak-byte/ai-advocate-evidence-lab' and env.get('GITHUB_REF')=='refs/heads/main'
       and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')=='relation-review' and env.get('PUBLISH_OPERATION')==MODE
       and re.fullmatch('[a-f0-9]{40}',source) and source==env.get('GITHUB_SHA') and env.get('GITHUB_RUN_ATTEMPT')=='1'
       and re.fullmatch('[1-9][0-9]*',env.get('GITHUB_RUN_ID','')) and env.get('PRIOR_RECEIPT_RUN')==str(PRIOR_RUN)
       and env.get('PRIOR_RECEIPT_SHA')==c.RECEIPT_SHA and env.get('RELATION_REVIEW_SHA')==c.LEDGER_SHA and env.get('RELATION_CAPSULE_SHA')==c.sha(seal(request(source))),
       'exact protected MV review inputs')
    return source
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
def run():
    env=os.environ;source=env_check(env)
    a=module('mv_activation',HERE/'activate-public-mirror.py');sync=a.sync
    def guard():c.require(sync.branch('main')==source,'protected MV source moved')
    guard()
    delta=sync.api('compare/'+BASE_SOURCE+'...'+source)
    c.require(delta.get('status')=='ahead' and {f['filename'] for f in delta['files']}==REVIEW_PATHS and len(delta['files'])==len(REVIEW_PATHS) and all(f['status'] in ('added','modified') for f in delta['files']),'exact reviewed source change set')
    ledger=sync.raw(LEDGER,source);candidate=sync.raw(CANDIDATE_PATH,source)
    c.require(ledger==(ROOT/LEDGER).read_bytes() and c.sha(ledger)==c.LEDGER_SHA and candidate==(ROOT/CANDIDATE_PATH).read_bytes() and c.sha(candidate)==CANDIDATE_SHA,'reviewed source pins')
    rc=sync.receipt_for(PRIOR_RUN,evidence=True);prior_raw=rc.raw;prior=c.load(prior_raw)
    c.require(c.sha(prior_raw)==c.RECEIPT_SHA,'exact #553 authenticated receipt')
    manifest=sync.prior_manifest_bytes(PRIOR_RUN,prior,None)
    args=argparse.Namespace(config=HERE/'wrangler.production.json',checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id'];v=prior['runtime_version']
    c.require(active()==latest()==v,'unresolved competing Worker version')
    zone=env.get('CANNAINSIDER_ZONE_ID','');c.require(re.fullmatch('[a-f0-9]{32}',zone),'exact production zone')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID'];bindings=a.load(HERE/'production-bindings.json')
    def verify_config():
        actual,observed=a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+v),a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),v)
        c.require(actual==cfg,'production config differs');sync.capsule_contract.verify_bindings(bindings,observed)
    verify_config()
    def capture():
        rows=query(a.RECIPIENT_D1_READ)
        c.require(len(rows)==1 and rows[0]['revision']==prior['runtime_revision'],'exact active D1 predecessor')
        full=a.recipient_read_d1_release(account,env['CLOUDFLARE_D1_API_TOKEN'],db,prior['runtime_revision'])
        c.require(rows[0]=={k:full[k] for k in rows[0]},'D1 pointer/row mismatch')
        return full
    before=capture();public={h:{k:a.read_public(h,p,v)[0] for k,p in PUBLIC_PATHS.items()} for h in c.HOSTS}
    tree=sync.release_tree(prior['runtime_revision'])
    c.require(all(tree[p]['sha']==c.GIT_PRIOR_BLOB and tree[p]['type']=='blob' and tree[p]['mode']=='100644' for p in c.GIT_PATHS),'Git release aliases drift')
    aliases={p:sync.git_blob(p,tree) for p in c.GIT_PATHS}
    proof,parts,target_git=c.derive_review(ledger=ledger,prior_row=before,receipt=prior_raw,manifest=manifest,aliases=aliases,observations=public)
    overlay=a.editorial_payload.retain_overlay_from_verified_receipt(prior,v,prior['runtime_module_sha256'],active(),latest(),a.git_file)
    a.editorial_readback(a.editorial_target_probes(prior['editorial_overlay']),v,prior['editorial_overlay'])
    old=a.build_original_worker(ROOT,args.wrangler,cfg,manifest,prior['code_commit'],prior['source_sha'],editorial_module=overlay)
    a.verify_provider_worker_module(details(v),v,prior['runtime_module_sha256'],expected_bundle=old)
    target=a.build_original_worker(ROOT,args.wrangler,cfg,manifest,prior['code_commit'],source,editorial_module=overlay)
    c.require(c.sha(old)==prior['runtime_module_sha256'] and c.sha(target)!=c.sha(old),'predecessor/target exact module distinction')
    # Build only; no upload, no provider mutation, no raw snapshot artifact.
    guard();verify_config();c.require(active()==latest()==v and capture()==before,'live state moved during review')
    c.require(all(a.read_public(h,PUBLIC_PATHS['release'],v)[0]==public[h]['release'] for h in c.HOSTS),'public pointer moved during review')
    proof.update({'status':'mv_protected_readonly_verified','source_sha':source,'run_id':int(env['GITHUB_RUN_ID']),'run_attempt':1,'prior_builder_sha':prior['source_sha'],'target_builder_sha':source,
     'prior_runtime_module_sha256':c.sha(old),'target_runtime_module_sha256':c.sha(target),'target_runtime_module_bytes':len(target),
     'configuration_sha256':c.sha(seal({'config':cfg,'bindings':bindings})),'retained_editorial_overlay_sha256':c.sha(seal(prior['editorial_overlay'])),'d1_writes':0,'worker_writes':0,'publication_capsule_issued':False})
    out=Path(env['RUNNER_TEMP'])/'r498-mv-readonly-proof.json';raw=seal(proof)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw)
    print(json.dumps({'status':proof['status'],'proof_sha256':c.sha(raw),'production_authority':False}))
if __name__=='__main__':run()
