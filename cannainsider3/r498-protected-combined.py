"""Existing protected Publisher job adapter: combined R498 dry-run only.
No standalone runner/authority. The workflow must own serialization and pin main.
"""
import io, json, zipfile, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'ops/release-pipeline'))
import publisher_r498_apply as c
import publisher_r498_review as r

def exact_ui_artifact(a,contract,web,receipt_raw):
    # Existing verified protected audit workflow and exact digest, not a local ZIP.
    artifact=a.trusted_web_audit_artifact(web)
    raw=a.sync.api('actions/artifacts/'+str(artifact['id'])+'/zip',raw=True)
    c.req(0<len(raw)<=8*1024*1024 and c.sha(raw)==web['artifact_sha256'],'protected R498 editorial ZIP digest')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        c.req(len(z.namelist())==2 and set(z.namelist())=={'editorial-payload.zip','editorial-proof.json'} and
            0<z.getinfo('editorial-payload.zip').file_size<=5*1024*1024 and 0<z.getinfo('editorial-proof.json').file_size<=4096,
            'exact protected R498 editorial ZIP entries')
        inner=z.read('editorial-payload.zip')
        proof=r.load(z.read('editorial-proof.json'))
    source=web['source_sha']
    contract.verify_audit_proof(proof,source,c.sha(inner))
    manifest,files=a.editorial_payload.verify_artifact(inner,source,c.sha(inner),web['paths'])
    descriptor={'design_source_sha':source,'payload_source_sha':source,'audit_run':web['audit_run'],'artifact_sha256':web['artifact_sha256'],'files':{}}
    actual={}
    for path in a.editorial_payload.inventory(web['paths']):
        b=a.editorial_payload.source_bytes(path,files[path])
        c.req(a.git_file(a.editorial_payload.GIT_PREFIX+path,source)==b,'public UI artifact differs from immutable Git: '+path)
        descriptor['files'][path]={**manifest[path],'git_blob':c.git_blob(b)};actual[path]=b
    c.validate_overlay(receipt_raw,descriptor,actual)
    # Catalog/translation remain pinned by prior receipt and checked on both
    # hosts by exact editorial readback before combined review sealing.
    return descriptor,a.editorial_payload.payload_module(source,manifest,files),actual

def combined_dry_run(*,a,contract,data_proof_raw,receipt_raw,manifest_raw,prior_row,public,core,purpose,web,
                     source_sha,run_id,run_attempt,repo,wrangler,cfg,active,latest,details,pointer,guard,editorial_readback):
    # Called after #547 outer ZIP and successful producer have been authenticated by
    # the existing workflow's protected source verification.
    c.req(source_sha==web['source_sha'],'exact UI/source commit identity')
    guard();c.req(active()==latest()==r.PRIOR_WORKER,'prior Worker drift')
    prior=r.load(receipt_raw)
    canonical,slalom,new_manifest=c.rederive(data_proof_raw=data_proof_raw,receipt_raw=receipt_raw,
        manifest_raw=manifest_raw,prior_row=prior_row,public=public,core=core,purpose=purpose)
    c.git_plan(a.sync,prior_row['canonical_json'].encode(),canonical)
    expected_prior={k:prior_row[k] for k in ('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')}
    c.req(pointer()==expected_prior and editorial_readback(r.PRIOR_WORKER,prior['editorial_overlay']) is True,'exact prior pointer/editorial readback')
    old_overlay=a.editorial_payload.retain_overlay_from_verified_receipt(prior,r.PRIOR_WORKER,r.PRIOR_MODULE,active(),latest(),a.git_file)
    descriptor,new_overlay,files=exact_ui_artifact(a,contract,web,receipt_raw)
    old_bundle=a.build_original_worker(repo,wrangler,cfg,manifest_raw,prior['code_commit'],prior['authorization_sha'],editorial_module=old_overlay)
    a.verify_provider_worker_module(details(r.PRIOR_WORKER),r.PRIOR_WORKER,r.PRIOR_MODULE,expected_bundle=old_bundle)
    metadata_bundle=a.build_original_worker(repo,wrangler,cfg,new_manifest,prior['code_commit'],prior['authorization_sha'],editorial_module=old_overlay)
    target_bundle=a.build_original_worker(repo,wrangler,cfg,new_manifest,prior['code_commit'],source_sha,editorial_module=new_overlay)
    guard();c.req(active()==latest()==r.PRIOR_WORKER and pointer()==expected_prior,'combined review state moved')
    c.req(editorial_readback(r.PRIOR_WORKER,prior['editorial_overlay']) is True,'prior UI moved during review')
    return c.seal(c.combined_review(data_proof_raw=data_proof_raw,receipt_raw=receipt_raw,descriptor=descriptor,
        files=files,old_bundle=old_bundle,metadata_bundle=metadata_bundle,target_bundle=target_bundle,
        source_sha=source_sha,run_id=run_id,run_attempt=run_attempt))

def request(source,web):
    return {'schema':'r498_combined_read_only_request_v1','source_sha':source,'prior_run':r.PRIOR_RUN,
        'prior_receipt_sha256':r.PRIOR_RECEIPT_SHA,'data_proof_sha256':c.DATA_PROOF_SHA,
        'web':web,'production_authority':False}

def check_environment(env):
    source=env.get('AUTH_SHA','')
    c.req(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')=='dusandvorak-byte/ai-advocate-evidence-lab'
      and env.get('GITHUB_REF')=='refs/heads/main' and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
      and env.get('GITHUB_JOB')=='relation-review' and env.get('PUBLISH_OPERATION')=='r498_combined_review'
      and c.valid_commit(source) and env.get('GITHUB_SHA')==source,'protected exact combined review dispatch only')
    c.req(env.get('PRIOR_RECEIPT_RUN')==str(r.PRIOR_RUN) and env.get('PRIOR_RECEIPT_SHA')==r.PRIOR_RECEIPT_SHA
       and env.get('RELATION_REVIEW_SHA')==r.CORE_SHA and env.get('UI_SOURCE_SHA')==source
       and c.valid_sha(env.get('UI_ARTIFACT_SHA')),'exact combined review dispatch identities')
    import re
    for key in ('UI_AUDIT_RUN','GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT'):
        c.req(re.fullmatch('[1-9][0-9]*',env.get(key,'')),'invalid exact run identity')
    return source

def run():
    import argparse, importlib.util, os, sys
    root=Path(__file__).resolve().parent.parent;here=root/'cannainsider3';env=os.environ
    source=check_environment(env)
    def load(name,path):
        spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
    a=load('r498_combined_activation',here/'activate-public-mirror.py')
    ui=load('r498_combined_ui_contract',here/'editorial-r498-ui-contract.py')
    web={'source_sha':source,'audit_run':int(env['UI_AUDIT_RUN']),'artifact_sha256':env['UI_ARTIFACT_SHA'],'paths':sorted(ui.TARGET)}
    c.req(env.get('RELATION_CAPSULE_SHA')==c.sha(c.seal(request(source,web))),'exact combined read-only request digest')
    def guard():c.req(a.sync.branch('main')==source,'protected review main moved')
    guard()
    # Existing successful read-only #547 authentication (exact workflow/job/ZIP).
    data=ui.authenticate_data_proof(a.sync,raw_result=True)
    c.metadata_proof(data)
    rc=a.sync.receipt_for(r.PRIOR_RUN,evidence=True);receipt=rc.raw;prior=r.load(receipt)
    manifest=a.sync.prior_manifest_bytes(r.PRIOR_RUN,prior,None)
    core_path='.release/cannainsider-source/r498-core58-review.json';purpose_path='.release/cannainsider-source/r498-purpose123-review.json'
    core=a.sync.raw(core_path,source);purpose=a.sync.raw(purpose_path,source)
    c.req(core==(root/core_path).read_bytes() and purpose==(root/purpose_path).read_bytes() and c.sha(core)==r.CORE_SHA and c.sha(purpose)==r.PURPOSE_SHA,'exact retained ledgers')
    args=argparse.Namespace(config=here/'wrangler.production.json',checkout=root,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id']
    def capture_pointer():
        rows=query(a.RECIPIENT_D1_READ);c.req(len(rows)==1 and rows[0]['revision']==r.PRIOR_REV,'exact singleton prior D1 pointer')
        full=a.recipient_read_d1_release(account,env['CLOUDFLARE_D1_API_TOKEN'],db,r.PRIOR_REV)
        c.req(rows[0]=={k:full[k] for k in rows[0]},'D1 active pointer and row differ')
        return full
    def pointer():
        full=capture_pointer()
        return {k:full[k] for k in ('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')}
    row=capture_pointer()
    paths={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
    public={h:{k:a.read_public(h,path,r.PRIOR_WORKER)[0] for k,path in paths.items()} for h in r.HOSTS}
    def read_editorial(v,d):
        a.editorial_readback(a.editorial_target_probes(d),v,d)
        return True
    sealed=combined_dry_run(a=a,contract=ui,data_proof_raw=data,receipt_raw=receipt,manifest_raw=manifest,prior_row=row,public=public,
        core=core,purpose=purpose,web=web,source_sha=source,run_id=int(env['GITHUB_RUN_ID']),run_attempt=int(env['GITHUB_RUN_ATTEMPT']),
        repo=root,wrangler=args.wrangler,cfg=cfg,active=active,latest=latest,details=details,pointer=pointer,guard=guard,editorial_readback=read_editorial)
    guard()
    for h in r.HOSTS:c.req(a.read_public(h,paths['release'],r.PRIOR_WORKER)[0]==public[h]['release'],'live release moved during combined review')
    out=Path(env['RUNNER_TEMP'])/'r498-combined-readonly-proof.json'
    c.req(not out.exists() and not out.is_symlink(),'proof path already exists')
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(sealed)
    print(json.dumps({'status':'r498_combined_readonly_verified','proof_sha256':c.sha(sealed),'production_authority':False}))
if __name__=='__main__':run()
