"""Read-only exact #544 metadata projection in the existing Publisher job.
No authorization capsule, no Git/D1/R2/Worker mutations, no raw snapshot artifact.
"""
import argparse, importlib.util, json, os, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;HERE=ROOT/'cannainsider3'
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_r498_review as r
CORE='.release/cannainsider-source/r498-core58-review.json'
PURPOSE='.release/cannainsider-source/r498-purpose123-review.json'
REPO='dusandvorak-byte/ai-advocate-evidence-lab'
PATHS={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def descriptor(head):
    return {'schema':'r498_read_only_review_request_v1','source_sha':head,'prior_run':r.PRIOR_RUN,'prior_receipt_sha256':r.PRIOR_RECEIPT_SHA,'core_ledger_sha256':r.CORE_SHA,'purpose_ledger_sha256':r.PURPOSE_SHA,'production_authority':False}
def check_env(e):
    h=e.get('AUTH_SHA','')
    r.req(e.get('GITHUB_ACTIONS')=='true' and e.get('GITHUB_REPOSITORY')==REPO and e.get('GITHUB_REF')=='refs/heads/main'
     and e.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and e.get('GITHUB_JOB')=='relation-review' and e.get('PUBLISH_OPERATION')=='relation_review_readonly'
     and re.fullmatch(r'[a-f0-9]{40}',h) and h==e.get('GITHUB_SHA'),'protected exact review only')
    r.req(e.get('PRIOR_RECEIPT_RUN')==str(r.PRIOR_RUN) and e.get('PRIOR_RECEIPT_SHA')==r.PRIOR_RECEIPT_SHA and e.get('RELATION_REVIEW_SHA')==r.CORE_SHA
     and e.get('RELATION_CAPSULE_SHA')==r.sha(r.enc(descriptor(h))),'exact read-only review request differs')
    for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT'):r.req(re.fullmatch(r'[1-9][0-9]*',e.get(k,'')),'invalid producer identity')
    return h
def run():
    env=os.environ;head=check_env(env)
    a=module('activation',HERE/'activate-public-mirror.py');sync=a.sync
    def guard():r.req(sync.branch('main')==head,'protected main changed')
    guard()
    # Read exact files from the protected Git object and compare checkout bytes.
    source=sync.api('git/commits/'+head);parents=source['parents'];r.req(len(parents)==1,'isolated source successor required')
    parent=parents[0]['sha'];diff=sync.api('compare/'+parent+'...'+head)
    r.req(diff.get('status')=='ahead' and diff.get('total_commits')==1 and {f['filename'] for f in diff['files']}=={CORE,PURPOSE},'source-only exact scope differs')
    core=sync.raw(CORE,head);purpose=sync.raw(PURPOSE,head)
    r.req(core==(ROOT/CORE).read_bytes() and purpose==(ROOT/PURPOSE).read_bytes() and r.sha(core)==r.CORE_SHA and r.sha(purpose)==r.PURPOSE_SHA,'exact source files differ')
    receipt=sync.receipt_for(r.PRIOR_RUN,evidence=True).raw;prior=r.load(receipt)
    manifest=sync.prior_manifest_bytes(r.PRIOR_RUN,prior,None)
    args=argparse.Namespace(config=HERE/'wrangler.production.json',checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,query,account,token=a.recipient_provider_inputs(args,guard)
    def version_check():
        guard();r.req(active()==latest()==r.PRIOR_WORKER,'active/latest predecessor changed')
        return a.verify_provider_worker_module(details(r.PRIOR_WORKER),r.PRIOR_WORKER,r.PRIOR_MODULE)
    v=version_check()
    # Dedicated fixed SELECT and exact release retrieval only.
    before=query(a.RECIPIENT_D1_READ);r.req(len(before)==1,'one fixed D1 state required')
    db=cfg['d1_databases'][0]['database_id']
    row=a.recipient_read_d1_release(account,env['CLOUDFLARE_D1_API_TOKEN'],db,r.PRIOR_REV)
    r.req(before[0]=={k:row[k] for k in before[0]},'D1 active pointer and row differ')
    public={h:{k:a.read_public(h,path,r.PRIOR_WORKER)[0] for k,path in PATHS.items()} for h in r.HOSTS}
    proof,new_manifest=r.protected_review(receipt_raw=receipt,manifest_raw=manifest,prior_row=row,public=public,core=core,purpose=purpose)
    # Exact same pinned runtime and retained editorial payload. No new UI
    # asserted here; the later combined web overlay must be separately reviewed.
    overlay=a.editorial_payload.retain_overlay_from_verified_receipt(prior,r.PRIOR_WORKER,v,r.PRIOR_WORKER,r.PRIOR_WORKER,a.git_file)
    old_bundle=a.build_original_worker(ROOT,args.wrangler,cfg,manifest,prior['code_commit'],prior['authorization_sha'],editorial_module=overlay)
    a.verify_provider_worker_module(details(r.PRIOR_WORKER),r.PRIOR_WORKER,r.PRIOR_MODULE,expected_bundle=old_bundle)
    candidate=a.build_original_worker(ROOT,args.wrangler,cfg,new_manifest,prior['code_commit'],prior['authorization_sha'],editorial_module=overlay)
    r.req(candidate!=old_bundle,'manifest successor is a no-op')
    proof.update(source_sha=head,run_id=int(env['GITHUB_RUN_ID']),run_attempt=int(env['GITHUB_RUN_ATTEMPT']),
      prior_runtime_module_sha256=r.sha(old_bundle),metadata_only_runtime_module_sha256=r.sha(candidate),metadata_only_runtime_module_bytes=len(candidate),
      final_ui_overlay_review_required=True,publication_capsule_issued=False)
    version_check();r.req(query(a.RECIPIENT_D1_READ)==before,'protected D1 pointer moved during review')
    for h in r.HOSTS:r.req(a.read_public(h,PATHS['release'],r.PRIOR_WORKER)[0]==public[h]['release'],'live release moved during review')
    out=Path(env['RUNNER_TEMP'])/'relation-readonly-proof.json'
    r.req(not out.exists() and not out.is_symlink(),'proof path already exists')
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(r.enc(proof)+b'\n')
    print(json.dumps({'status':proof['status'],'proof_sha256':r.sha(out.read_bytes()),'changed_metadata_records':169,'production_authority':False}))
if __name__=='__main__':run()
