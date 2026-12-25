"""Exact P2 documentary citations Worker-first typed apply; existing Publisher only.
No automatic retry. No provider writes until protected combined proof and
separate owner capsule, Git-only exact revision, durable inactive intent.
"""
import argparse,datetime,importlib.util,json,os,re,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_r498_review as r
import publisher_r498_citations_review as p
import publisher_r498_p2_combined as c
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
a=load('r498_p2_apply_activation',HERE/'activate-public-mirror.py');sync=a.sync
ui=load('r498_p2_apply_ui',HERE/'editorial-r498-p2-ui-contract.py')
review=load('r498_p2_apply_review',HERE/'r498-protected-p2-combined.py')
WORKFLOW=sync.DIRECT_PUBLISH;MODE=c.MODE;OPS='r498_p2_metadata_apply';PATHS=review.PATHS
JOB={'git-plan':'verify-release','git':'create-public-revision','intent':'a11-protected-apply','prepare':'a11-protected-apply','commit':'a11-protected-apply','final':'final-readback'}
APPLY_STEPS=('Seal exact P2 inactive upload intent (read only)','Prepare exact P2 inactive Worker','Stage and activate exact P2 Worker-first D1 CAS with rollback')
def env_check(env,phase):
    auth=env.get('AUTH_SHA','')
    c.req(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==sync.REPO and env.get('GITHUB_REF')=='refs/heads/main'
      and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==JOB[phase] and env.get('PUBLISH_OPERATION')==OPS
      and c.p1.valid_commit(auth) and env.get('GITHUB_SHA')==auth and env.get('RECIPIENT_APPLY')=='true' and env.get('RECIPIENT_DRY_RUN')=='false'
      and env.get('GITHUB_RUN_ATTEMPT')=='1' and re.fullmatch('[1-9][0-9]*',env.get('GITHUB_RUN_ID',''))
      and env.get('PRIOR_RECEIPT_RUN')==str(p.PRIOR_RUN) and not env.get('ORIGINAL_RUN') and not env.get('ORIGINAL_ATTEMPT')
      and env.get('RECIPIENT_RESUME_PREPARED','false')!='true','exact protected P2 first-attempt apply only')
    if phase in ('git-plan','git','final'):c.req(not any(env.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),'Git-only P2 phase cannot inherit provider credentials')
    return auth
def combined_artifact(cap):
    run=cap['combined_proof_run_id'];attempt=cap['combined_proof_run_attempt']
    c.req(c.p1.positive(run) and c.p1.positive(attempt),'exact P2 protected combined producer')
    actual=sync.run_checked(run,WORKFLOW)
    c.req(actual.get('head_sha')==cap['source_sha'] and actual.get('run_attempt')==attempt and actual.get('event')=='workflow_dispatch','P2 protected combined producer identity')
    jobs=sync.api(f'actions/runs/{run}/attempts/{attempt}/jobs?per_page=100')
    c.req(jobs['total_count']==len(jobs['jobs'])<=100 and all(j['conclusion'] in ('success','skipped') for j in jobs['jobs']),'P2 combined review exact job inventory')
    selected=[j for j in jobs['jobs'] if j['name']=='relation-review' and j['conclusion']=='success']
    required={'Validate exact read-only inputs; no publication or recovery options','Capture authoritative D1 relation proof (GET and fixed SELECT only)','Retain sealed P2 combined protected review (no raw D1 snapshot)'}
    c.req(len(selected)==1 and required<={s['name'] for s in selected[0]['steps'] if s['conclusion']=='success'},'P2 actual successful combined review steps')
    c.req(all(j['conclusion']=='skipped' for j in jobs['jobs'] if j['name'] in ('verify-release','create-public-revision','production','a11-protected-apply','final-readback','recover-production')),'P2 combined review reached write job')
    result=sync.api(f'actions/runs/{run}/artifacts?per_page=100');name=f'cannainsider-r498-p2-combined-readonly-{run}-{attempt}'
    items=[x for x in result['artifacts'] if x['name']==name and x.get('expired') is False]
    c.req(result['total_count']==len(result['artifacts'])==1 and len(items)==1 and items[0]['id']==cap['combined_proof_artifact_id']
      and items[0]['digest']=='sha256:'+cap['combined_proof_zip_sha256'],'P2 protected combined artifact identity')
    raw=sync.trusted_artifact(run,name,'r498-p2-combined-readonly-proof.json')
    c.req(c.sha(raw)==cap['combined_proof_sha256'],'P2 protected combined proof content')
    return raw

def owner(auth,*,historical=False):
    if historical:c.req(sync.api('compare/'+auth+'...'+sync.branch('main')).get('status') in ('identical','ahead'),'P2 historical authorization not ancestor')
    else:c.req(sync.branch('main')==auth,'P2 protected main moved')
    capsule=sync.raw(sync.CAPSULE_PATH,auth);authorization=sync.raw(sync.AUTH_PATH,auth);cap=r.load(capsule)
    c.req(cap.get('scope')==MODE and cap.get('documents')==[],'no generic P2 capsule')
    a.recipient_local_module('a10-same-worker-transaction').exact_commit_delta(sync,cap['source_sha'],auth,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    proof_raw=combined_artifact(cap)
    expected=c.capsule_candidate(proof_raw,authenticated_proof_sha=cap['combined_proof_sha256'],artifact_id=cap['combined_proof_artifact_id'],
       artifact_zip_sha=cap['combined_proof_zip_sha256'],source=cap['source_sha'],run_id=cap['combined_proof_run_id'],run_attempt=cap['combined_proof_run_attempt'])
    c.verify_authorization(capsule,authorization,expected)
    prior_raw=sync.receipt_for(p.PRIOR_RUN,evidence=True).raw;prior=p.receipt_check(prior_raw)
    manifest=sync.prior_manifest_bytes(p.PRIOR_RUN,prior,None)
    ledger=sync.raw(p.LEDGER_PATH,cap['source_sha'])
    c.req(c.sha(ledger)==p.LEDGER_SHA,'P2 exact retained ledger')
    restored=sync.receipt_for(c.RESTORE_RUN,evidence=True).raw
    c.req(c.sha(restored)==c.RESTORE_RECEIPT_SHA,'P2 exact historical restoration receipt')
    return dict(auth=auth,cap=cap,capsule=capsule,authorization=authorization,expected=expected,proof_raw=proof_raw,scope=cap['metadata_delta'],
       prior_raw=prior_raw,prior=prior,manifest=manifest,ledger=ledger,restored=restored)
def public(version,peer=None):
    return {h:{k:a.read_public(h,path,version,recipient_peer=peer)[0] for k,path in PATHS.items()} for h in r.HOSTS}
def pdfs(version):
    result={}
    for h in r.HOSTS:
        b,headers=a.read_public(h,c.STALE_PATH,version)
        c.req(headers.get('Content-Type','').split(';',1)[0].strip().lower()=='application/pdf','P2 restored public PDF MIME')
        result[h]=b
    return result
def verified_public_review(i,observed):
    expected=p.review(i['prior_raw'],observed,i['manifest'],i['ledger'])
    c.verify_public_review(sync,i['scope']['public_review'],expected,source=i['cap']['source_sha'])
def verify_revision(i,revision,*,historical=False):
    auth=i['auth'];c.req(c.p1.valid_commit(revision) and sync.direct_revision(auth)==revision,'P2 exact immutable public tag')
    base=sync.release_tree(p.PRIOR_REV);actual=sync.release_tree(revision);entries=dict.fromkeys(c.GIT_PATHS,c.GIT_TARGET_BLOB)
    commit=sync.api('git/commits/'+revision)
    c.req([x['sha'] for x in commit['parents']]==[p.PRIOR_REV] and commit['message']=='CannaInsider exact public capsule '+auth,'P2 exact public revision lineage')
    sync.verify_revision_tree(base,actual,entries)
    for path in c.GIT_PATHS:
        raw=sync.git_blob(path,actual)
        c.req(c.sha(raw)==c.GIT_TARGET_SHA and c.git_blob(raw)==c.GIT_TARGET_BLOB,'P2 exact reconciled canonical Git aliases')
    if not historical:sync.direct_guard(auth,revision)

def git_phase(i,create):
    auth=i['auth'];observed=public(p.PRIOR_VERSION);prior=p.public_check(observed);verified_public_review(i,observed)
    canonical,_=p.project(prior,i['manifest'],i['ledger'])
    tree,entries,blobs,evidence=c.git_plan(sync,prior,canonical,i['restored'],pdfs(p.PRIOR_VERSION))
    c.req(evidence==i['scope']['git_only_restoration_reconciliation'],'P2 separate exact approved Git reconciliation')
    def guard():
        c.req(sync.branch('main')==auth,'P2 exact authorization main changed')
        for h in r.HOSTS:
            b,_=a.read_public(h,PATHS['release'],p.PRIOR_VERSION)
            c.req(b==observed[h]['release'],'P2 live prior changed before Git write')
    guard();revision=sync.direct_revision(auth)
    if revision:verify_revision(i,revision)
    elif create:
        revision=sync.write_exact_public_revision(auth,p.PRIOR_REV,tree,entries,blobs,guard,lambda rev:verify_revision(i,rev))
    if create:
        c.req(c.p1.valid_commit(revision),'P2 exact immutable Git revision was not created')
        return {'status':'revision_ready','release_mode':OPS,'target_sha':revision}
    return {'status':OPS,'prior_receipt_run':p.PRIOR_RUN}

def provider(i):
    env=os.environ;scope=i['scope'];revision=env.get('PUBLIC_SHA','');verify_revision(i,revision)
    def guard():sync.direct_guard(i['auth'],revision)
    args=argparse.Namespace(config=HERE/'wrangler.production.json',checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,fixed_query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN'];zone=env.get('CANNAINSIDER_ZONE_ID','')
    c.req(re.fullmatch('[a-f0-9]{32}',zone),'P2 exact production zone')
    bindings=a.load(HERE/'production-bindings.json');prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID']
    config_sha=c.sha(c.seal({'config':cfg,'bindings':bindings}))
    c.req(config_sha==scope['configuration_sha256'],'P2 protected reviewed provider config bytes')
    def configuration(version):
        return a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+version),
              a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),version)
    def verify_config(version):
        actual,observed=configuration(version);c.req(actual==cfg,'P2 production config moved');sync.capsule_contract.verify_bindings(bindings,observed)
    def query(sql):return a.cf_d1_query(account,d1_token,db,sql)
    def pointer():
        fields=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
        rows=query('SELECT '+','.join('r.'+k for k in fields)+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1')
        c.req(len(rows)==1 and set(rows[0])==set(fields),'P2 exact singleton D1 pointer');return rows[0]
    def metadata(v):return json.loads(a.cli(['node',args.wrangler,'versions','view',v,'--json','--name',a.WORKER],cwd=ROOT,env=env.copy()))
    guard();return locals()
def capture(i,x,*,expected_latest):
    scope=i['scope'];v=p.PRIOR_VERSION
    c.req(x['active']()==v and x['latest']()==expected_latest,'P2 exact prior active/latest state')
    x['verify_config'](v);a.verify_provider_worker_module(x['details'](v),v,p.PRIOR_MODULE)
    prior,_=c.pointer_proof(i['auth'],x['revision'],scope['target_snapshot_sha256'])
    c.req(x['pointer']()==prior,'P2 exact active prior D1 pointer')
    row=a.recipient_read_d1_release(x['account'],x['d1_token'],x['db'],p.PRIOR_REV)
    c.req(x['fixed_query'](a.RECIPIENT_D1_READ)==[{k:row[k] for k in ('revision','snapshot_sha256','canonical_json','slalom_json','document_count')}],'P2 exact fixed D1 read')
    observed=public(v);verified_public_review(i,observed)
    canonical,slalom,manifest,snapshot=c.rederive(i['prior_raw'],observed,i['manifest'],i['ledger'],row)
    c.req(snapshot==scope['target_snapshot_sha256'],'P2 exact protected raw snapshot target')
    _,_,_,restore=c.git_plan(sync,row['canonical_json'].encode(),canonical,i['restored'],pdfs(v))
    c.req(restore==scope['git_only_restoration_reconciliation'],'P2 approved exact Git-only reconciliation')
    desc=scope['editorial_overlay'];web={'source_sha':desc['payload_source_sha'],'audit_run':desc['audit_run'],'artifact_sha256':desc['artifact_sha256'],'paths':sorted(desc['files'])}
    actual,new,_=review.exact_ui_artifact(a,ui,web,scope['public_review'],i['prior_raw'])
    c.req(actual==desc,'P2 exact approved retained UI')
    if expected_latest==v:old=a.editorial_payload.retain_overlay_from_verified_receipt(i['prior'],v,p.PRIOR_MODULE,v,v,a.git_file)
    else:old=a.editorial_payload.immutable_overlay_from_verified_receipt(i['prior'],v,p.PRIOR_MODULE,a.git_file)
    x['guard']();return row,canonical,slalom,manifest,old,new

def intent_bytes(i,x):
    return c.seal({'schema':'r498_p2_inactive_upload_intent_v1','authorization_sha':i['auth'],'target_sha':x['revision'],
      'run_id':int(os.environ['GITHUB_RUN_ID']),'run_attempt':1,'capsule_sha256':c.sha(i['capsule']),'combined_proof_sha256':c.sha(i['proof_raw']),
      'prior_worker_version':p.PRIOR_VERSION,'prior_snapshot_sha256':p.PRIOR_SNAPSHOT,'target_module_sha256':i['scope']['target_module_sha256'],
      'target_manifest_sha256':p.TARGET_MANIFEST,'configuration_sha256':x['config_sha']})
def intent(i,x):
    capture(i,x,expected_latest=p.PRIOR_VERSION)
    a.recipient_persist_once(Path(os.environ['RUNNER_TEMP'])/'r498-p2-upload-intent.json',intent_bytes(i,x))
def prepare(i,x):
    run=int(os.environ['GITHUB_RUN_ID'])
    c.req(sync.trusted_artifact(run,f'r498-p2-upload-intent-{run}-1','r498-p2-upload-intent.json')==intent_bytes(i,x),'P2 exact same-run pre-upload intent')
    row,canonical,slalom,manifest,old,new=capture(i,x,expected_latest=p.PRIOR_VERSION)
    def guard():
        x['guard']();c.req(x['active']()==p.PRIOR_VERSION and x['pointer']()==c.pointer_proof(i['auth'],x['revision'],i['scope']['target_snapshot_sha256'])[0],'P2 exact predecessor during upload')
    version,module=c.prepare_inactive(activation=a,capsule=i['capsule'],authorization=i['authorization'],expected=i['expected'],receipt_raw=i['prior_raw'],
       prior_manifest=i['manifest'],target_manifest=manifest,prior_overlay=old,target_overlay=new,descriptor=i['scope']['editorial_overlay'],repo=ROOT,
       wrangler=x['args'].wrangler,cfg=x['cfg'],bindings=x['bindings'],active=x['active'],latest=x['latest'],details=x['details'],metadata=x['metadata'],
       configuration=x['configuration'],upload=lambda body,ct:a.cf_version_api(x['account'],x['token'],'POST','?bindings_inherit=strict',body,ct),guard=guard)
    c.req(module==i['scope']['target_module_sha256'],'P2 exact inactive Worker module');x['verify_config'](version)
    state=c.prepared_state(capsule=i['capsule'],authorization=i['authorization'],expected=i['expected'],auth_commit=i['auth'],revision=x['revision'],
        version=version,run_id=run,attempt=1,config_sha=x['config_sha'])
    a.recipient_persist_once(Path(os.environ['RUNNER_TEMP'])/'r498-p2-prepared.json',state)

def commit(i,x):
    run=int(os.environ['GITHUB_RUN_ID']);temp=Path(os.environ['RUNNER_TEMP']);scope=i['scope']
    state=sync.trusted_artifact(run,f'r498-p2-prepared-{run}-1','r498-p2-prepared.json')
    c.req(state==(temp/'r498-p2-prepared.json').read_bytes(),'P2 same-run durable prepared proof differs')
    version=r.load(state)['target_worker_version']
    row,canonical,slalom,manifest,old,new=capture(i,x,expected_latest=version)
    c.req(state==c.prepared_state(capsule=i['capsule'],authorization=i['authorization'],expected=i['expected'],auth_commit=i['auth'],
       revision=x['revision'],version=version,run_id=run,attempt=1,config_sha=x['config_sha']),'P2 exact durable inactive state')
    def verify_provider(v,module,cfg):
        c.req(cfg==x['config_sha'],'P2 config changed');x['verify_config'](v);a.verify_provider_worker_module(x['details'](v),v,module);return True
    c.req(verify_provider(version,scope['target_module_sha256'],x['config_sha']),'P2 inactive module differs before stage')
    target=a.recipient_read_d1_release(x['account'],x['d1_token'],x['db'],x['revision'],allow_missing=True)
    c.req(target is None,'existing P2 target requires exact interrupted recovery; no retry upload')
    sql=c.stage_sql(a.recipient_local_module('d1-runtime-state'),i['capsule'],i['authorization'],i['expected'],canonical,slalom,manifest,
       i['auth'],x['revision'],x['guard'],x['pointer'])
    fp=temp/'r498-p2-stage.sql';a.recipient_persist_once(fp,sql.encode())
    try:
        cfg=HERE/'wrangler.d1.json';c.req(a.load(cfg)['d1_databases']==x['cfg']['d1_databases'],'P2 exact D1 staging database')
        result=subprocess.run(['node',str(x['args'].wrangler),'d1','execute','DB','--remote','--config',str(cfg),'--yes','--file',str(fp)],
            cwd=ROOT,env={**os.environ,'CLOUDFLARE_API_TOKEN':x['d1_token']},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
        c.req(result.returncode==0,'P2 immutable stage failed')
    finally:fp.unlink(missing_ok=True)
    target=a.recipient_read_d1_release(x['account'],x['d1_token'],x['db'],x['revision'])
    def deploy(v):
        c.req(v in (p.PRIOR_VERSION,version),'outside exact P2 deployment')
        a.cli(['node',x['args'].wrangler,'versions','deploy',v+'@100','--yes','--name',a.WORKER],cwd=ROOT,env=os.environ.copy())
    def observe(v):
        peer=p.PRIOR_VERSION if v==version else version;ptr=x['pointer']()
        def guard():x['guard']();c.req(x['active']()==v and x['latest']()==version and x['pointer']()==ptr,'P2 propagation ownership drift')
        def check():
            observed=public(v,peer)
            if v==version and ptr['revision']==x['revision']:
                releases=[r.load(observed[h]['release']) for h in r.HOSTS]
                old={'version':version,'runtime_revision':p.PRIOR_REV,'runtime_snapshot_sha256':p.PRIOR_SNAPSHOT,'scope':'d1-authoritative'}
                if all(q==old for q in releases):
                    c.readback(observed,version,p.PRIOR_REV,p.PRIOR_SNAPSHOT,p.PUBLIC_HASHES['canonical'])
                    raise a.RecipientPropagationPending('exact old P2 D1 predecessor propagation')
            return observed
        return a.recipient_wait_for_propagation(check,guard)
    def editorial(v,digest):
        desc=i['prior']['editorial_overlay'] if v==p.PRIOR_VERSION else scope['editorial_overlay']
        c.req((digest is None and v==p.PRIOR_VERSION) or c.sha(c.seal(desc))==digest,'P2 exact editorial phase identity')
        peer=p.PRIOR_VERSION if v==version else version;ptr=x['pointer']()
        def guard():x['guard']();c.req(x['active']()==v and x['latest']()==version and x['pointer']()==ptr,'P2 editorial propagation ownership drift')
        a.recipient_wait_for_propagation(lambda:a.editorial_readback(a.editorial_target_probes(desc),v,desc,
           read=lambda h,path,w:a.read_public(h,path,w,recipient_peer=peer),scroll_peer=peer),guard)
        return True
    ok=c.commit_prepared(activation=a,capsule=i['capsule'],authorization=i['authorization'],expected=i['expected'],state=state,authenticated_state=state,
      canonical=canonical,slalom=slalom,manifest=manifest,prior_canonical=row['canonical_json'].encode(),prior_slalom=row['slalom_json'].encode(),
      auth_commit=i['auth'],revision=x['revision'],version=version,run_id=run,attempt=1,config_sha=x['config_sha'],prior_row=row,target_row=target,
      provider_verify=verify_provider,active=x['active'],latest=x['latest'],pointer=x['pointer'],query=x['query'],deploy=deploy,guard=x['guard'],
      public_read=observe,editorial_verify=editorial)
    c.req(ok is True,'P2 no verified successor receipt')
    rec=receipt_fields(i,x['revision'],version,state)
    rec['verified_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    final=temp/'final';stage=temp/'staged';final.mkdir(mode=0o700,exist_ok=False);stage.mkdir(mode=0o700,exist_ok=False)
    a.recipient_persist_once(final/'receipt.json',c.seal(rec));a.recipient_persist_once(stage/'legacy-public-mirror.json',manifest)
    print(json.dumps({'status':rec['status'],'target_sha':rec['target_sha'],'documentary_citations':438}))
def receipt_fields(i,revision,version,state):
    q=i['scope']
    return {'status':'live_readback_verified','mode':MODE,'runtime_version':version,'runtime_revision':revision,
      'runtime_module_sha256':q['target_module_sha256'],'runtime_snapshot_sha256':q['target_snapshot_sha256'],'registry_sha256':p.PUBLIC_HASHES['registry'],
      'canonical_sha256':p.TARGET_CANONICAL,'slalom_sha256':p.PUBLIC_HASHES['slalom'],'authorization_sha':i['auth'],'source_sha':i['cap']['source_sha'],
      'capsule_sha256':c.sha(i['capsule']),'baseline_sha':p.PRIOR_REV,'target_sha':revision,'manifest_sha256':p.TARGET_MANIFEST,
      'code_commit':q['base_code_commit'],'editorial_overlay':q['editorial_overlay'],'changed_metadata_records':154,'documentary_citations':438,
      'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,'protected_review_run':i['cap']['combined_proof_run_id'],
      'protected_review_sha256':c.sha(i['proof_raw']),'prepared_state_sha256':c.sha(state),'git_only_restoration_reconciliation':q['git_only_restoration_reconciliation'],
      'hosts':[{'host':h,'registry_count':498,'verified_documents':0} for h in r.HOSTS]}
def verify_persisted_receipt(run_id,rec,manifest,*,same_run_final=False):
    auth=rec['authorization_sha'];i=owner(auth,historical=not same_run_final);q=i['scope']
    run=sync.api('actions/runs/'+str(run_id)) if same_run_final else sync.run_checked(run_id,WORKFLOW)
    c.req(run.get('head_sha')==auth and run.get('path')==WORKFLOW and run.get('head_branch')=='main' and run.get('event')=='workflow_dispatch'
       and run.get('run_attempt')==1 and run.get('repository',{}).get('full_name')==sync.REPO and run.get('head_repository',{}).get('full_name')==sync.REPO,'P2 protected receipt producer')
    if same_run_final:c.req(env_check(os.environ,'final')==auth and int(os.environ['GITHUB_RUN_ID'])==run_id and run.get('status')=='in_progress','P2 exact same-run final phase')
    jobs=sync.api(f'actions/runs/{run_id}/attempts/1/jobs?per_page=100');c.req(jobs['total_count']==len(jobs['jobs'])<=100,'P2 exact receipt job inventory')
    success={j['name'] for j in jobs['jobs'] if j['conclusion']=='success'}
    required={'verify-contract','verify-release','create-public-revision','a11-protected-apply'}|({'final-readback'} if not same_run_final else set())
    c.req(required<=success,'P2 exact protected gates not complete')
    j=[j for j in jobs['jobs'] if j['name']=='a11-protected-apply' and j['conclusion']=='success']
    c.req(len(j)==1 and set(APPLY_STEPS)<={s['name'] for s in j[0]['steps'] if s['conclusion']=='success'},'P2 exact prepare/switch steps')
    state=sync.trusted_artifact(run_id,f'r498-p2-prepared-{run_id}-1','r498-p2-prepared.json')
    config_sha=c.sha(c.seal({'config':r.load(sync.raw('cannainsider3/wrangler.production.json',auth)),'bindings':r.load(sync.raw('cannainsider3/production-bindings.json',auth))}))
    c.req(config_sha==q['configuration_sha256'],'P2 immutable approved provider configuration')
    revision=rec['target_sha'];version=rec['runtime_version']
    c.req(state==c.prepared_state(capsule=i['capsule'],authorization=i['authorization'],expected=i['expected'],auth_commit=auth,revision=revision,
       version=version,run_id=run_id,attempt=1,config_sha=config_sha),'P2 exact durable inactive proof')
    verify_revision(i,revision,historical=not same_run_final)
    expected=receipt_fields(i,revision,version,state)
    c.req(set(rec)==set(expected)|{'verified_at'} and all(rec[k]==v for k,v in expected.items()) and c.sha(manifest)==p.TARGET_MANIFEST,'P2 exact production receipt')
    return True

def final(auth):
    run=int(os.environ['GITHUB_RUN_ID']);rec=r.load(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'))
    manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    c.req(rec['authorization_sha']==auth and rec['target_sha']==os.environ['PUBLIC_SHA'],'P2 exact final revision')
    verify_persisted_receipt(run,rec,manifest,same_run_final=True)
    v=rec['runtime_version'];c.readback(public(v),v,rec['target_sha'],rec['runtime_snapshot_sha256'],p.TARGET_CANONICAL)
    sync.direct_guard(auth,rec['target_sha'])
    print(json.dumps({'status':'live_readback_verified','mode':MODE,'target_sha':rec['target_sha'],'host_hashes':10,'document_count':498}))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=tuple(JOB),required=True);phase=parser.parse_args().phase
    auth=env_check(os.environ,phase)
    if phase=='final':final(auth);return
    i=owner(auth)
    if phase in ('git-plan','git'):print(json.dumps(git_phase(i,phase=='git')));return
    x=provider(i);{'intent':intent,'prepare':prepare,'commit':commit}[phase](i,x)
if __name__=='__main__':main()
