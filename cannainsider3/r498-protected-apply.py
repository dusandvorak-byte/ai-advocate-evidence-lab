"""One exact R498 P1 apply lane in existing serialized Publisher.
Only an independently authenticated combined review + separate owner capsule can enter.
No automatic retry, no raw snapshot artifact, no PDF or R2 writes.
"""
import argparse, datetime, importlib.util, io, json, os, re, subprocess, sys, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_r498_apply as c
import publisher_r498_review as r
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
a=load('r498_apply_activation',HERE/'activate-public-mirror.py');sync=a.sync
ui=load('r498_apply_ui',HERE/'editorial-r498-ui-contract.py')
review=load('r498_apply_review',HERE/'r498-protected-combined.py')
WORKFLOW='.github/workflows/cannainsider-publish.yml'
MODE='r498_p1_worker_first_v1'
OPS='r498_metadata_apply'
PATHS={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
JOB={'git-plan':'verify-release','git':'create-public-revision','intent':'a11-protected-apply','prepare':'a11-protected-apply','commit':'a11-protected-apply','final':'final-readback'}
PHASE_STEPS=('Seal exact R498 inactive upload intent (read only)','Prepare exact R498 inactive Worker','Stage and activate exact R498 Worker-first D1 CAS with rollback')
def env_check(env,phase):
    auth=env.get('AUTH_SHA','')
    c.req(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==sync.REPO and env.get('GITHUB_REF')=='refs/heads/main'
      and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==JOB[phase] and env.get('PUBLISH_OPERATION')==OPS
      and c.valid_commit(auth) and env.get('GITHUB_SHA')==auth and env.get('RECIPIENT_APPLY')=='true' and env.get('RECIPIENT_DRY_RUN')=='false'
      and env.get('GITHUB_RUN_ATTEMPT')=='1' and re.fullmatch('[1-9][0-9]*',env.get('GITHUB_RUN_ID',''))
      and env.get('PRIOR_RECEIPT_RUN')==str(r.PRIOR_RUN) and not env.get('ORIGINAL_RUN') and not env.get('ORIGINAL_ATTEMPT')
      and env.get('RECIPIENT_RESUME_PREPARED','false')!='true','exact protected R498 first-attempt apply only')
    if phase in ('git-plan','git','final'):c.req(not any(env.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),'Git-only R498 phase cannot inherit provider credentials')
    return auth
def review_artifact(cap):
    run_id=cap['combined_proof_run_id'];attempt=cap['combined_proof_run_attempt']
    c.req(c.positive(run_id) and c.positive(attempt),'exact combined review producer')
    run=sync.run_checked(run_id,WORKFLOW)
    c.req(run.get('head_sha')==cap['source_sha'] and run.get('run_attempt')==attempt and run.get('event')=='workflow_dispatch','protected combined producer identity')
    jobs=sync.api(f'actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100')
    c.req(jobs.get('total_count')==len(jobs['jobs'])<=100 and all(j['conclusion'] in ('success','skipped') for j in jobs['jobs']),'combined producer job inventory')
    selected=[j for j in jobs['jobs'] if j['name']=='relation-review' and j['conclusion']=='success']
    required={'Validate exact read-only inputs; no publication or recovery options','Capture authoritative D1 relation proof (GET and fixed SELECT only)','Retain sealed R498 combined proof (no raw D1 snapshot)'}
    c.req(len(selected)==1 and required<={s['name'] for s in selected[0]['steps'] if s['conclusion']=='success'},'exact successful combined review steps')
    c.req(all(j['conclusion']=='skipped' for j in jobs['jobs'] if j['name'] in ('verify-release','create-public-revision','production','a11-protected-apply','final-readback','recover-production')),'combined review reached write job')
    artifacts=sync.api(f'actions/runs/{run_id}/artifacts?per_page=100')
    name=f'cannainsider-r498-combined-readonly-{run_id}-{attempt}'
    items=[x for x in artifacts['artifacts'] if x['name']==name and x.get('expired') is False]
    c.req(artifacts['total_count']==len(artifacts['artifacts'])==1 and len(items)==1 and
      items[0]['id']==cap['combined_proof_artifact_id'] and items[0]['digest']=='sha256:'+cap['combined_proof_zip_sha256'],'exact protected combined artifact identity')
    raw=sync.trusted_artifact(run_id,name,'r498-combined-readonly-proof.json')
    c.req(c.sha(raw)==cap['combined_proof_sha256'],'protected combined proof content mismatch')
    return raw

def owner(auth,*,historical=False):
    if not historical:c.req(sync.branch('main')==auth,'R498 protected main moved')
    else:c.req(sync.api('compare/'+auth+'...'+sync.branch('main')).get('status') in ('identical','ahead'),'R498 historical authorization not retained on protected main')
    raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth);cap=r.load(raw)
    c.req(cap.get('scope')==MODE and cap.get('documents')==[],'no generic R498 capsule')
    tx=a.recipient_local_module('a10-same-worker-transaction')
    tx.exact_commit_delta(sync,cap['source_sha'],auth,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    proof_raw=review_artifact(cap)
    rc=sync.receipt_for(r.PRIOR_RUN,evidence=True);prior_raw=rc.raw
    expected=c.capsule_candidate(proof_raw,authenticated_proof_sha=cap['combined_proof_sha256'],artifact_id=cap['combined_proof_artifact_id'],
      artifact_zip_sha=cap['combined_proof_zip_sha256'],source_sha=cap['source_sha'],run_id=cap['combined_proof_run_id'],run_attempt=cap['combined_proof_run_attempt'],receipt_raw=prior_raw)
    c.verify_authorization(raw,auth_raw,expected)
    prior=r.load(prior_raw);manifest=sync.prior_manifest_bytes(r.PRIOR_RUN,prior,None)
    core=sync.raw('.release/cannainsider-source/r498-core58-review.json',cap['source_sha'])
    purpose=sync.raw('.release/cannainsider-source/r498-purpose123-review.json',cap['source_sha'])
    c.req(c.sha(core)==r.CORE_SHA and c.sha(purpose)==r.PURPOSE_SHA,'exact retained ledgers')
    return dict(auth=auth,cap=cap,raw=raw,auth_raw=auth_raw,expected=expected,proof_raw=proof_raw,scope=cap['metadata_delta'],
      prior=prior,prior_raw=prior_raw,manifest=manifest,core=core,purpose=purpose)

def live_prior_public():
    public={h:{k:sync.read_host_raw(h,p) for k,p in PATHS.items() if k in ('release','canonical','registry')} for h in r.HOSTS}
    c.req(public[r.HOSTS[0]]==public[r.HOSTS[1]] and all(c.sha(v[0])==r.PUBLIC_HASHES[k] and v[1]==r.PRIOR_WORKER for k,v in public[r.HOSTS[0]].items()),'Git-only exact prior public bytes/version')
    return public[r.HOSTS[0]]['canonical'][0]

def verify_revision(i,revision,*,historical=False):
    auth=i['auth'];c.req(c.valid_commit(revision) and sync.direct_revision(auth)==revision,'exact immutable R498 public tag')
    base=sync.release_tree(r.PRIOR_REV);actual=sync.release_tree(revision);entries=dict.fromkeys(c.GIT_PATHS,c.GIT_TARGET_BLOB)
    commit=sync.api('git/commits/'+revision)
    c.req([p['sha'] for p in commit['parents']]==[r.PRIOR_REV] and commit['message']=='CannaInsider exact public capsule '+auth,'R498 immutable public revision lineage')
    sync.verify_revision_tree(base,actual,entries)
    for p in c.GIT_PATHS:
        b=sync.git_blob(p,actual);c.req(c.sha(b)==c.GIT_TARGET_SHA and c.git_blob(b)==c.GIT_TARGET_BLOB,'exact public canonical Git aliases')
    if not historical:sync.direct_guard(auth,revision)

def git_phase(i,create):
    auth=i['auth'];prior=live_prior_public();target,manifest,_,_=r.project(i['core'],i['purpose'],prior,i['manifest'])
    c.req(c.sha(manifest)==c.TARGET_MANIFEST,'exact target manifest')
    tree,entries,blobs=c.git_plan(sync,prior,target)
    def guard():
        c.req(sync.branch('main')==auth and live_prior_public()==prior,'R498 Git guard drift')
    guard();revision=sync.direct_revision(auth)
    if revision:verify_revision(i,revision)
    elif create:
        revision=sync.write_exact_public_revision(auth,r.PRIOR_REV,tree,entries,blobs,guard,lambda rev:verify_revision(i,rev))
    if create:
        c.req(c.valid_commit(revision),'immutable public revision was not created')
        return {'status':'revision_ready','release_mode':OPS,'target_sha':revision}
    return {'status':OPS,'prior_receipt_run':r.PRIOR_RUN}

def provider(i):
    env=os.environ;scope=i['scope'];revision=env.get('PUBLIC_SHA','');verify_revision(i,revision)
    def guard():sync.direct_guard(i['auth'],revision)
    cfg_path=HERE/'wrangler.production.json';args=argparse.Namespace(config=cfg_path,checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,fixed_query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN'];zone=env.get('CANNAINSIDER_ZONE_ID','')
    c.req(re.fullmatch('[a-f0-9]{32}',zone),'exact production zone')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID'];bindings=a.load(HERE/'production-bindings.json')
    config_sha=c.sha(c.seal({'config':cfg,'bindings':bindings}))
    def configuration(version):
        return a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+version),
              a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),version)
    def verify_config(version):
        actual,observed=configuration(version);c.req(actual==cfg,'R498 production config changed');sync.capsule_contract.verify_bindings(bindings,observed)
    def query(sql):return a.cf_d1_query(account,d1_token,db,sql)
    def pointer():
        fields=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
        rows=query('SELECT '+','.join('r.'+k for k in fields)+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1')
        c.req(len(rows)==1 and set(rows[0])==set(fields),'exact singleton D1 pointer');return rows[0]
    def public(version,peer=None):
        return {h:{k:a.read_public(h,path,version,recipient_peer=peer)[0] for k,path in PATHS.items()} for h in r.HOSTS}
    def metadata(v):return json.loads(a.cli(['node',args.wrangler,'versions','view',v,'--json','--name',a.WORKER],cwd=ROOT,env=env.copy()))
    guard();return locals()

def capture(i,p,*,expected_latest):
    scope=i['scope'];v=r.PRIOR_WORKER
    c.req(p['active']()==v and p['latest']()==expected_latest,'R498 exact live predecessor / inactive pair')
    p['verify_config'](v)
    a.verify_provider_worker_module(p['details'](v),v,r.PRIOR_MODULE)
    prior_ptr,target_ptr=c.pointers(i['auth'],p['revision'])
    c.req(p['pointer']()==prior_ptr,'R498 exact old D1 pointer')
    row=a.recipient_read_d1_release(p['account'],p['d1_token'],p['db'],r.PRIOR_REV)
    c.req(p['fixed_query'](a.RECIPIENT_D1_READ)==[{k:row[k] for k in ('revision','snapshot_sha256','canonical_json','slalom_json','document_count')}],'R498 fixed SELECT drift')
    data=ui.authenticate_data_proof(sync,raw_result=True)
    canonical,slalom,manifest=c.rederive(data_proof_raw=data,receipt_raw=i['prior_raw'],manifest_raw=i['manifest'],prior_row=row,
       public=p['public'](v),core=i['core'],purpose=i['purpose'])
    desc=scope['editorial_overlay']
    web={'source_sha':desc['payload_source_sha'],'audit_run':desc['audit_run'],'artifact_sha256':desc['artifact_sha256'],'paths':sorted(desc['files'])}
    actual,new_overlay,_=review.exact_ui_artifact(a,ui,web,i['prior_raw'])
    c.req(actual==desc,'R498 reviewed protected overlay differs')
    if expected_latest==v:
        old_overlay=a.editorial_payload.retain_overlay_from_verified_receipt(i['prior'],v,r.PRIOR_MODULE,v,v,a.git_file)
    else:
        old_overlay=a.editorial_payload.immutable_overlay_from_verified_receipt(i['prior'],v,r.PRIOR_MODULE,a.git_file)
    p['guard']();return row,canonical,slalom,manifest,old_overlay,new_overlay

def intent_bytes(i,p):
    return c.seal({'schema':'r498_inactive_upload_intent_v1','authorization_sha':i['auth'],'target_sha':p['revision'],
      'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':1,'capsule_sha256':c.sha(i['raw']),
      'combined_proof_sha256':c.sha(i['proof_raw']),'prior_worker_version':r.PRIOR_WORKER,'prior_snapshot_sha256':r.PRIOR_SNAPSHOT,
      'target_module_sha256':i['scope']['target_runtime_module_sha256'],'target_manifest_sha256':c.TARGET_MANIFEST,'configuration_sha256':p['config_sha']})
def intent(i,p):
    capture(i,p,expected_latest=r.PRIOR_WORKER)
    a.recipient_persist_once(Path(os.environ['RUNNER_TEMP'])/'r498-upload-intent.json',intent_bytes(i,p))
def prepare(i,p):
    scope=i['scope'];run=int(os.environ['GITHUB_RUN_ID'])
    c.req(sync.trusted_artifact(run,f'r498-upload-intent-{run}-1','r498-upload-intent.json')==intent_bytes(i,p),'same-run durable pre-upload intent')
    row,canonical,slalom,manifest,old,new=capture(i,p,expected_latest=r.PRIOR_WORKER)
    def guard():
        p['guard']();c.req(p['active']()==r.PRIOR_WORKER and p['pointer']()==c.pointers(i['auth'],p['revision'])[0],'R498 predecessor changed before upload')
    version,module=a.prepare_exact_reviewed_metadata_version(anchor=r.PRIOR_WORKER,base_code_commit=scope['base_code_commit'],
      prior_builder_sha=scope['prior_builder_sha'],target_builder_sha=scope['target_builder_sha'],prior_manifest=i['manifest'],target_manifest=manifest,
      prior_manifest_sha256=r.PRIOR_MANIFEST_SHA,target_manifest_sha256=c.TARGET_MANIFEST,prior_module_sha256=r.PRIOR_MODULE,
      target_module_sha256=scope['target_runtime_module_sha256'],prior_overlay=old,target_overlay=new,repo=ROOT,wrangler=p['args'].wrangler,
      cfg=p['cfg'],bindings=p['bindings'],active=p['active'],latest=p['latest'],details=p['details'],metadata=p['metadata'],configuration=p['configuration'],
      upload=lambda body,ctype:a.cf_version_api(p['account'],p['token'],'POST','?bindings_inherit=strict',body,ctype),guard=guard)
    c.req(module==scope['target_runtime_module_sha256'],'prepared exact module differs');p['verify_config'](version)
    state=c.prepared_state(capsule_raw=i['raw'],authorization_raw=i['auth_raw'],expected_capsule=i['expected'],version=version,
      authorization=i['auth'],revision=p['revision'],run_id=run,run_attempt=1,configuration_sha256=p['config_sha'])
    a.recipient_persist_once(Path(os.environ['RUNNER_TEMP'])/'r498-prepared.json',state)

def commit(i,p):
    run=int(os.environ['GITHUB_RUN_ID']);temp=Path(os.environ['RUNNER_TEMP']);scope=i['scope']
    state=sync.trusted_artifact(run,f'r498-prepared-{run}-1','r498-prepared.json')
    c.req(state==(temp/'r498-prepared.json').read_bytes(),'same-run durable prepared proof differs')
    version=r.load(state)['target_worker_version']
    row,canonical,slalom,manifest,old,new=capture(i,p,expected_latest=version)
    c.req(state==c.prepared_state(capsule_raw=i['raw'],authorization_raw=i['auth_raw'],expected_capsule=i['expected'],version=version,
      authorization=i['auth'],revision=p['revision'],run_id=run,run_attempt=1,configuration_sha256=p['config_sha']),'exact inactive attempt differs')
    def verify_provider(v,module,cfg):
        c.req(cfg==p['config_sha'],'configuration changed');p['verify_config'](v);a.verify_provider_worker_module(p['details'](v),v,module);return True
    c.req(verify_provider(version,scope['target_runtime_module_sha256'],p['config_sha']),'inactive module differs before stage')
    target=a.recipient_read_d1_release(p['account'],p['d1_token'],p['db'],p['revision'],allow_missing=True)
    c.req(target is None,'existing target requires exact interrupted recovery; no retry upload')
    sql=c.stage_sql(d1=a.recipient_local_module('d1-runtime-state'),capsule_raw=i['raw'],authorization_raw=i['auth_raw'],expected_capsule=i['expected'],
      canonical=canonical,slalom=slalom,manifest=manifest,authorization=i['auth'],revision=p['revision'],guard=p['guard'],active_pointer=p['pointer'])
    fp=temp/'r498-stage.sql';a.recipient_persist_once(fp,sql.encode())
    try:
        cfg_d1=HERE/'wrangler.d1.json';c.req(a.load(cfg_d1)['d1_databases']==p['cfg']['d1_databases'],'exact D1 staging database')
        result=subprocess.run(['node',str(p['args'].wrangler),'d1','execute','DB','--remote','--config',str(cfg_d1),'--yes','--file',str(fp)],
            cwd=ROOT,env={**os.environ,'CLOUDFLARE_API_TOKEN':p['d1_token']},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
        c.req(result.returncode==0,'R498 immutable stage failed')
    finally:fp.unlink(missing_ok=True)
    target=a.recipient_read_d1_release(p['account'],p['d1_token'],p['db'],p['revision'])
    def deploy(v):
        c.req(v in (r.PRIOR_WORKER,version),'outside exact R498 deployment')
        a.cli(['node',p['args'].wrangler,'versions','deploy',v+'@100','--yes','--name',a.WORKER],cwd=ROOT,env=os.environ.copy())
    def observe(v):
        peer=r.PRIOR_WORKER if v==version else version
        ptr=p['pointer']()
        def guard():
            p['guard']();c.req(p['active']()==v and p['latest']()==version and p['pointer']()==ptr,'R498 propagation ownership drift')
        def check():
            observed=p['public'](v,peer)
            if v==version and ptr['revision']==p['revision']:
                releases=[r.load(observed[h]['release']) for h in r.HOSTS]
                old={'version':version,'runtime_revision':r.PRIOR_REV,'runtime_snapshot_sha256':r.PRIOR_SNAPSHOT,'scope':'d1-authoritative'}
                # Known old-pointer propagation is retryable only if both hosts
                # return exact old data; foreign/mixed hashes still fail closed.
                if all(release==old for release in releases):
                    c.readback(public=observed,version=version,revision=r.PRIOR_REV,snapshot=r.PRIOR_SNAPSHOT,canonical_sha=r.PUBLIC_HASHES['canonical'])
                    raise a.RecipientPropagationPending('exact old D1 predecessor propagation')
            return observed
        return a.recipient_wait_for_propagation(check,guard)
    def editorial(v,digest):
        desc=i['prior']['editorial_overlay'] if v==r.PRIOR_WORKER else scope['editorial_overlay']
        c.req((digest is None and v==r.PRIOR_WORKER) or c.sha(c.seal(desc))==digest,'R498 editorial phase identity')
        peer=r.PRIOR_WORKER if v==version else version
        ptr=p['pointer']()
        def guard():
            p['guard']();c.req(p['active']()==v and p['latest']()==version and p['pointer']()==ptr,'R498 editorial propagation ownership drift')
        a.recipient_wait_for_propagation(lambda:a.editorial_readback(a.editorial_target_probes(desc),v,desc,
          read=lambda h,path,w:a.read_public(h,path,w,recipient_peer=peer),scroll_peer=peer),guard)
        return True
    ok=c.commit_prepared(activation=a,capsule_raw=i['raw'],authorization_raw=i['auth_raw'],expected_capsule=i['expected'],
      state_raw=state,authenticated_state_raw=state,canonical=canonical,slalom=slalom,manifest=manifest,
      prior_canonical=row['canonical_json'].encode(),prior_slalom=row['slalom_json'].encode(),authorization=i['auth'],revision=p['revision'],
      version=version,run_id=run,run_attempt=1,configuration_sha256=p['config_sha'],prior_row=row,target_row=target,
      provider_verify=verify_provider,active=p['active'],latest=p['latest'],pointer=p['pointer'],query=p['query'],deploy=deploy,
      guard=p['guard'],public_read=observe,editorial_verify=editorial)
    c.req(ok is True,'no verified R498 successor receipt')
    rec={'status':'live_readback_verified','mode':MODE,'runtime_version':version,'runtime_revision':p['revision'],'runtime_module_sha256':scope['target_runtime_module_sha256'],
      'runtime_snapshot_sha256':c.TARGET_SNAPSHOT,'registry_sha256':r.PUBLIC_HASHES['registry'],'canonical_sha256':c.TARGET_CANONICAL,'slalom_sha256':r.PUBLIC_HASHES['slalom'],
      'authorization_sha':i['auth'],'source_sha':i['cap']['source_sha'],'capsule_sha256':c.sha(i['raw']),'baseline_sha':r.PRIOR_REV,'target_sha':p['revision'],
      'manifest_sha256':c.TARGET_MANIFEST,'code_commit':scope['base_code_commit'],'editorial_overlay':scope['editorial_overlay'],
      'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'changed_metadata_records':169,'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,
      'protected_review_run':i['cap']['combined_proof_run_id'],'protected_review_sha256':c.sha(i['proof_raw']),'prepared_state_sha256':c.sha(state),
      'hosts':[{'host':h,'registry_count':498,'verified_documents':0} for h in r.HOSTS]}
    final=temp/'final';stage=temp/'staged';final.mkdir(mode=0o700,exist_ok=False);stage.mkdir(mode=0o700,exist_ok=False)
    a.recipient_persist_once(final/'receipt.json',c.seal(rec));a.recipient_persist_once(stage/'legacy-public-mirror.json',manifest)
    print(json.dumps({'status':rec['status'],'target_sha':rec['target_sha'],'changed_metadata_records':169}))

def verify_persisted_receipt(run_id,rec,manifest,*,same_run_final=False):
    auth=rec['authorization_sha'];i=owner(auth,historical=not same_run_final);scope=i['scope']
    run=sync.api('actions/runs/'+str(run_id)) if same_run_final else sync.run_checked(run_id,WORKFLOW)
    c.req(run.get('head_sha')==auth and run.get('path')==WORKFLOW and run.get('head_branch')=='main' and run.get('event')=='workflow_dispatch'
       and run.get('run_attempt')==1 and run.get('repository',{}).get('full_name')==sync.REPO and run.get('head_repository',{}).get('full_name')==sync.REPO,
       'R498 protected receipt producer')
    if same_run_final:c.req(env_check(os.environ,'final')==auth and int(os.environ['GITHUB_RUN_ID'])==run_id and run.get('status')=='in_progress','R498 exact same-run final phase')
    jobs=sync.api(f'actions/runs/{run_id}/attempts/1/jobs?per_page=100')
    c.req(jobs['total_count']==len(jobs['jobs'])<=100,'R498 exact receipt job inventory')
    success={j['name'] for j in jobs['jobs'] if j['conclusion']=='success'}
    required={'verify-contract','verify-release','create-public-revision','a11-protected-apply'}|({'final-readback'} if not same_run_final else set())
    c.req(required<=success,'R498 exact protected gates not complete')
    j=[j for j in jobs['jobs'] if j['name']=='a11-protected-apply' and j['conclusion']=='success']
    c.req(len(j)==1 and set(PHASE_STEPS)<={s['name'] for s in j[0]['steps'] if s['conclusion']=='success'},'R498 exact prepare/switch steps')
    state=sync.trusted_artifact(run_id,f'r498-prepared-{run_id}-1','r498-prepared.json')
    prepared=r.load(state);revision=rec['target_sha'];version=rec['runtime_version']
    config_sha=c.sha(c.seal({'config':r.load(sync.raw('cannainsider3/wrangler.production.json',auth)),
      'bindings':r.load(sync.raw('cannainsider3/production-bindings.json',auth))}))
    c.req(prepared['configuration_sha256']==config_sha,'R498 durable configuration immutable proof differs')
    c.req(state==c.prepared_state(capsule_raw=i['raw'],authorization_raw=i['auth_raw'],expected_capsule=i['expected'],version=version,authorization=auth,
      revision=revision,run_id=run_id,run_attempt=1,configuration_sha256=prepared['configuration_sha256']),'R498 exact durable state')
    verify_revision(i,revision,historical=not same_run_final)
    expected={'status':'live_readback_verified','mode':MODE,'runtime_version':version,'runtime_revision':revision,'runtime_module_sha256':scope['target_runtime_module_sha256'],
      'runtime_snapshot_sha256':c.TARGET_SNAPSHOT,'registry_sha256':r.PUBLIC_HASHES['registry'],'canonical_sha256':c.TARGET_CANONICAL,'slalom_sha256':r.PUBLIC_HASHES['slalom'],
      'authorization_sha':auth,'source_sha':i['cap']['source_sha'],'capsule_sha256':c.sha(i['raw']),'baseline_sha':r.PRIOR_REV,'target_sha':revision,
      'manifest_sha256':c.TARGET_MANIFEST,'code_commit':scope['base_code_commit'],'editorial_overlay':scope['editorial_overlay'],
      'changed_metadata_records':169,'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,'protected_review_run':i['cap']['combined_proof_run_id'],
      'protected_review_sha256':c.sha(i['proof_raw']),'prepared_state_sha256':c.sha(state),'hosts':[{'host':h,'registry_count':498,'verified_documents':0} for h in r.HOSTS]}
    c.req(set(rec)==set(expected)|{'verified_at'} and all(rec[k]==v for k,v in expected.items()) and c.sha(manifest)==c.TARGET_MANIFEST,'R498 exact production receipt')
    return True

def final(auth):
    run=int(os.environ['GITHUB_RUN_ID']);rec=r.load(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'))
    manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    c.req(rec['authorization_sha']==auth and rec['target_sha']==os.environ['PUBLIC_SHA'],'R498 exact final revision identity')
    verify_persisted_receipt(run,rec,manifest,same_run_final=True)
    v=rec['runtime_version'];public={h:{k:a.read_public(h,path,v)[0] for k,path in PATHS.items()} for h in r.HOSTS}
    c.readback(public=public,version=v,revision=rec['target_sha'],snapshot=c.TARGET_SNAPSHOT,canonical_sha=c.TARGET_CANONICAL)
    sync.direct_guard(auth,rec['target_sha'])
    print(json.dumps({'status':'live_readback_verified','mode':MODE,'target_sha':rec['target_sha'],'host_hashes':10,'document_count':498}))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=tuple(JOB),required=True);phase=parser.parse_args().phase
    auth=env_check(os.environ,phase)
    if phase=='final':final(auth);return
    i=owner(auth)
    if phase in ('git-plan','git'):print(json.dumps(git_phase(i,phase=='git')));return
    p=provider(i);{'intent':intent,'prepare':prepare,'commit':commit}[phase](i,p)
if __name__=='__main__':main()
