"""Exact A10 SHA-only successor Worker in the same serialized Publisher.
Shared typed inactive Worker build, D1 stage/CAS/recovery, durable artifacts,
Git-only immutable revision and independent final readback. No generic
metadata admission, private document uploads, or R2 writes.
"""
import argparse,datetime,importlib.util,json,os,re,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
spec=importlib.util.spec_from_file_location('metadata_shared',HERE/'a11-protected-transaction.py')
shared=importlib.util.module_from_spec(spec);spec.loader.exec_module(shared)
a=shared.a;sync=shared.sync;contract=shared.contract;a10=shared.a10;tx=shared.tx
transport=a.recipient_local_module('a10-transport-contract')
REPO=shared.REPO;WORKFLOW=shared.WORKFLOW
REVIEW_OP='a10_metadata_worker_review';APPLY_OP='a10_metadata_worker_apply'
KIND=transport.KIND;MODE=transport.MODE
require=a.require;sha=a.sha;enc=tx.encode
PHASE_JOB=shared.PHASE_JOB
def positive(env,key):return shared.positive(env,key)

def normalize(env,phase):
    e=dict(env)
    if phase not in ('review','final') and e.get('PUBLISH_OPERATION')==APPLY_OP and not e.get('ORIGINAL_RUN') and not e.get('ORIGINAL_ATTEMPT'):
        n=positive(e,'GITHUB_RUN_ATTEMPT')
        if n>1:e.update(ORIGINAL_RUN=str(positive(e,'GITHUB_RUN_ID')),ORIGINAL_ATTEMPT=str(n-1));e.setdefault('RECIPIENT_RESUME_PREPARED','false')
    return e

def check_env(env,phase):
    require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')=='refs/heads/main'
        and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==PHASE_JOB[phase]
        and env.get('PUBLISH_OPERATION')==(REVIEW_OP if phase=='review' else APPLY_OP)
        and sync.COMMIT.fullmatch(env.get('GITHUB_SHA','')) and env.get('AUTH_SHA')==env['GITHUB_SHA']
        and env.get('A10_REVIEW_SHA')==a10.a10.REVIEW_SHA and env.get('A10_RECEIPT_SHA')==transport.PRIOR_RECEIPT_SHA
        and positive(env,'PRIOR_RECEIPT_RUN')==transport.PRIOR_RUN,
        'A10 Worker requires exact protected main/manual/prior receipt')
    positive(env,'GITHUB_RUN_ID');positive(env,'GITHUB_RUN_ATTEMPT')
    require(env.get('RECIPIENT_DRY_RUN')==('true' if phase=='review' else 'false') and
            env.get('RECIPIENT_APPLY')==('false' if phase=='review' else 'true'),'A10 Worker exact exclusive dry-run/apply')
    recovering=bool(env.get('ORIGINAL_RUN') or env.get('ORIGINAL_ATTEMPT'))
    require(bool(env.get('ORIGINAL_RUN'))==bool(env.get('ORIGINAL_ATTEMPT')) and (not recovering or phase in ('git-plan','git','recover-prepare','recover')),
            'A10 Worker original attempt inputs are not valid for this phase')
    require(env.get('RECIPIENT_RESUME_PREPARED','false')!='true' or recovering,'A10 Worker explicit resume requires original attempt')
    if phase in ('recover-prepare','recover'):require(recovering,'A10 Worker recovery requires original terminal attempt')
    if phase in ('git-plan','git','final'):require(not any(env.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),'A10 Git/final no provider credentials')
    return env['GITHUB_SHA']

def inputs(env,phase):
    env=normalize(env,phase);auth=check_env(env,phase)
    require(sync.branch('main')==auth,'A10 Worker protected main advanced')
    ledger=sync.raw(a10.LEDGER_PATH,auth);require(sha(ledger)==a10.a10.REVIEW_SHA,'A10 immutable exact review ledger changed')
    a10.historical_evidence(sync,ledger);prior,manifest=transport.protected_prior(sync)
    target=transport.successor_manifest(manifest)
    def guard():require(sync.branch('main')==auth,'A10 Worker protected main advanced')
    if phase in ('git-plan','git'):return locals()
    config_path=HERE/'wrangler.production.json';args=argparse.Namespace(config=config_path,checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,fixed_query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN'];zone=env.get('CANNAINSIDER_ZONE_ID','')
    require(re.fullmatch(r'[a-f0-9]{32}',zone),'A10 exact production zone required')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID'];bindings=a.load(HERE/'production-bindings.json')
    def configuration(version):
        return a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+version),
              a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),version)
    def verify_config(version):
        actual,observed=configuration(version);require(actual==cfg,'A10 Worker config changed');contract.verify_bindings(bindings,observed)
    def query(sql):return a.cf_d1_query(account,d1_token,db,sql)
    return locals()

def read_hosts(version,peer=None):
    return {host:{k:a.read_public(host,path,version,recipient_peer=peer)[0] for k,path in
                   zip(('release','canonical','api','slalom'),a10.PATHS)} for host in sync.HOSTS}

def derive(i,*,source,auth,revision,prior_row,public):
    # The old A10 pure planner verifies precisely the reviewed 20 cells and
    # every old raw/public/Git byte. Its old transaction identity is not used
    # as authorization; no same-Worker write path is called.
    typed={a10.KIND:a10.reviewed_inventory(i['ledger']),'source_sha':source}
    aliases=a10.git_aliases(sync,sync.release_tree(transport.PRIOR_REV))
    seal,c,s=transport.derive_plan(cap=typed,ledger_raw=i['ledger'],prior_row=prior_row,public=public,manifest_raw=i['manifest'],git_aliases=aliases,auth=auth,target_revision=revision)
    require(seal['target_pointer']['snapshot_sha256']==transport.TARGET_SNAPSHOT,'A10 exact new target raw snapshot differs')
    seal['target_pointer']['manifest_sha256']=sha(i['target'])
    return seal,c,s

def capture(i,*,source,auth,revision):
    i['guard']();require(i['active']()==i['latest']()==transport.WORKER,'A10 exact prior Worker not sole active/latest')
    a.verify_provider_worker_module(i['details'](transport.WORKER),transport.WORKER,transport.MODULE_SHA);i['verify_config'](transport.WORKER)
    row=a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],transport.PRIOR_REV)
    transport.inspect_d1(row,transport.fixed_prior_pointer())
    observed=i['fixed_query'](a.RECIPIENT_D1_READ)
    require(len(observed)==1 and observed[0]=={k:row[k] for k in observed[0]},'A10 prior pointer differs from authenticated immutable row')
    public=read_hosts(transport.WORKER);out=derive(i,source=source,auth=auth,revision=revision,prior_row=row,public=public)
    i['guard']();require(i['active']()==i['latest']()==transport.WORKER and i['fixed_query'](a.RECIPIENT_D1_READ)==observed,'A10 prior moved during capture')
    return out,public

def overlay(i):
    return a.editorial_payload.immutable_overlay_from_verified_receipt(i['prior'],transport.WORKER,transport.MODULE_SHA,a.git_file)

def read_pdf(i,version,peer=None):
    typed={a10.KIND:a10.reviewed_inventory(i['ledger'])}
    return a10.verify_pdf_observations(sync,typed,lambda h,p:a.read_public(h,p,version,recipient_peer=peer)[0])

def review(i):
    env=i['env'];builder=i['auth']
    (seal,c,s),public=capture(i,source=builder,auth=builder,revision='0'*40)
    old_overlay=overlay(i);require(isinstance(old_overlay,bytes) and old_overlay,'A10 retained overlay missing')
    old_bundle=a.build_original_worker(ROOT,i['args'].wrangler,i['cfg'],i['manifest'],i['prior']['code_commit'],transport.OLD_PRIOR_BUILDER,editorial_module=old_overlay)
    a.verify_provider_worker_module(i['details'](transport.WORKER),transport.WORKER,transport.MODULE_SHA,expected_bundle=old_bundle)
    candidate=a.build_original_worker(ROOT,i['args'].wrangler,i['cfg'],i['target'],i['prior']['code_commit'],builder,editorial_module=old_overlay)
    require(candidate!=old_bundle,'A10 exact Worker bundle did not change')
    ready=read_pdf(i,transport.WORKER)
    check,_=capture(i,source=builder,auth=builder,revision='0'*40)
    require(check==(seal,c,s),'A10 prior changed during protected review')
    proof={'status':'a10_worker_review_verified','run_id':positive(env,'GITHUB_RUN_ID'),'run_attempt':positive(env,'GITHUB_RUN_ATTEMPT'),
        'runtime_builder_sha':builder,'prior_overlay_sha256':sha(old_overlay),'target_runtime_module_sha256':sha(candidate),
        'prior_manifest_sha256':sha(i['manifest']),'target_manifest_sha256':sha(i['target']),
        'prior_worker_version':transport.WORKER,'prior_runtime_module_sha256':transport.MODULE_SHA,'prior_snapshot_sha256':transport.PRIOR_SNAPSHOT,
        'target_snapshot_sha256':transport.TARGET_SNAPSHOT,'canonical_sha256':transport.TARGET_PUBLIC_SHA['canonical'],
        'registry_sha256':transport.TARGET_PUBLIC_SHA['api'],'slalom_sha256':transport.TARGET_PUBLIC_SHA['slalom'],
        'verified_existing_public_pdf_gets':ready,'production_authority':False,'worker_writes':0,'r2_writes':0,'pdf_writes':0}
    proof_raw=enc(proof)+b'\n'
    scope=transport.reviewed_scope(i['ledger'],i['manifest'],builder,proof_raw)
    out=Path(env['RUNNER_TEMP'])/'a10-worker-review';out.mkdir(mode=0o700,exist_ok=False)
    a.recipient_persist_once(out/'proof.json',proof_raw)
    a.recipient_persist_once(out/'inventory-candidate.json',enc({'schema_version':1,KIND:scope})+b'\n')
    # Only public previously observed transport and Slalom bodies. No raw D1,
    # PDF, credentials or private review. Sealed old SHA identities checked.
    a.recipient_persist_once(out/'public-invariants.json',enc({k:public[clone][k].decode() for k in ('api','slalom') for clone in sync.HOSTS[:1]})+b'\n')
    print(json.dumps({'status':proof['status'],'proof_sha256':sha(proof_raw),'inventory_candidate_sha256':sha((out/'inventory-candidate.json').read_bytes()),'production_authority':False}))

def protected_owner(i):
    auth=i['auth'];raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth)
    preliminary=contract.parse(raw);scope=preliminary[KIND];source=preliminary['source_sha'];builder=scope['runtime_builder_sha']
    require(sync.COMMIT.fullmatch(source or '') and sync.COMMIT.fullmatch(builder or ''),'A10 exact source/builder SHA missing')
    a10.exact_commit_delta(sync,source,auth,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    source_tree=a10.exact_commit_delta(sync,builder,source,(transport.INVENTORY_PATH,))
    inventory=sync.git_blob(transport.INVENTORY_PATH,source_tree)
    require(sync.raw(a10.LEDGER_PATH,builder)==i['ledger'] and sync.raw(a10.LEDGER_PATH,source)==i['ledger'],'A10 source ledger moved')
    rr=scope['protected_review_run'];run=sync.run_checked(rr,WORKFLOW)
    require(run.get('head_sha')==builder and run.get('event')=='workflow_dispatch' and rr!=positive(i['env'],'GITHUB_RUN_ID'),'A10 exact protected review producer differs')
    n=run['run_attempt'];jobs=sync.api(f'actions/runs/{rr}/attempts/{n}/jobs?per_page=100')
    require(jobs['total_count']==len(jobs['jobs'])<=100 and any(j['name']=='a11-protected-review' and j['conclusion']=='success' and any(st['name']=='Exact A10 Worker protected read-only review and bundle build' and st['conclusion']=='success' for st in j.get('steps',[])) for j in jobs['jobs'])
        and all(j['conclusion'] in ('success','skipped') for j in jobs['jobs']),'A10 protected Worker review not successful')
    proof=sync.trusted_artifact(rr,f'a10-worker-proof-{rr}-{n}','proof.json')
    expected=sync.trusted_artifact(rr,f'a10-worker-inventory-{rr}-{n}','inventory-candidate.json')
    require(inventory==expected and sha(proof)==scope['protected_review_sha256'],'A10 isolated inventory differs from protected reviewed proof')
    cap=transport.verify_capsule(raw,auth_raw,i['ledger'],inventory,i['manifest'],builder,proof)
    return cap,raw,auth_raw,proof

def verify_current_git_revision(auth,target,tree):
    require(sync.branch('main')==auth and sync.api('git/commits/'+target)['tree']['sha']==sync.api('git/commits/'+transport.PRIOR_REV)['tree']['sha'],
        'A10 #504 exact same-tree successor or current main differs')
    sync.verify_direct_revision(auth,target,transport.PRIOR_REV,tree,{})
    require(sync.branch('main')==auth,'A10 #504 current main moved')


def git_phase(i,cap,raw,proof,*,create):
    env=i['env'];auth=i['auth'];tree=sync.release_tree(transport.PRIOR_REV)
    aliases=a10.git_aliases(sync,tree);require(aliases['data/documents-2026.json']==aliases['web/data/documents-2026.json'] and
        sha(aliases['data/documents-2026.json'])==transport.GIT_CANONICAL_SHA,'A10 exact same-tree canonical aliases differ')
    def live_guard():
        i['guard']()
        for h in sync.HOSTS:
            body,version=sync.read_host_raw(h,'/api/release')
            require(version==transport.WORKER and sha(body)==transport.PUBLIC_SHA['release'],'A10 exact prior changed before Git write')
    def verify(t):verify_current_git_revision(auth,t,tree)
    revision=sync.direct_revision(auth)
    if env.get('ORIGINAL_RUN'):
        require(sync.COMMIT.fullmatch(revision or ''),'A10 recovery exact Git revision missing');verify(revision)
    elif revision:verify(revision);live_guard()
    elif create:
        live_guard();revision=sync.write_exact_public_revision(auth,transport.PRIOR_REV,tree,{}, {},live_guard,verify,same_tree=True)
    else:live_guard()
    i['guard']()
    if create:
        require(sync.COMMIT.fullmatch(revision or ''),'A10 immutable revision missing')
        return {'status':'revision_ready','release_mode':MODE,'target_sha':revision}
    return {'status':MODE,'prior_receipt_run':transport.PRIOR_RUN}

def git_target(i):
    target=sync.direct_revision(i['auth']);require(sync.COMMIT.fullmatch(target or '') and target==i['env'].get('PUBLIC_SHA'),'A10 Worker exact Git job revision differs')
    verify_current_git_revision(i['auth'],target,sync.release_tree(transport.PRIOR_REV));return target

def verify_review_context(i,cap,proof_raw,seal,old_overlay):
    proof=contract.parse(proof_raw);scope=cap[KIND]
    require(sha(proof_raw)==scope['protected_review_sha256'] and scope['prior_overlay_sha256']==sha(old_overlay)
        and scope['target_runtime_module_sha256']==proof['target_runtime_module_sha256']
        and scope['prior_snapshot_sha256']==seal['prior_pointer']['snapshot_sha256']
        and scope['target_snapshot_sha256']==seal['target_pointer']['snapshot_sha256']==transport.TARGET_SNAPSHOT
        and scope['prior_manifest_sha256']==sha(i['manifest']) and scope['target_manifest_sha256']==sha(i['target'])
        and scope['prior_module_sha256']==transport.MODULE_SHA and scope['prior_builder_sha']==transport.OLD_PRIOR_BUILDER
        and scope['base_code_commit']==i['prior']['code_commit'],'A10 exact protected review context differs')
    return scope

def state_bytes(i,cap,raw,proof_raw,revision,version,run,attempt,*,config_raw=None):
    scope=cap[KIND]
    ar=contract.attempt_bytes(contract.make_attempt(cap,revision,i['auth'],raw,i['target'],(i['config_path'].read_bytes() if config_raw is None else config_raw),version))
    state={'status':'a10_worker_inactive_prepared','mode':MODE,'run_id':run,'run_attempt':attempt,'attempt_sha256':sha(ar),
           'protected_review_sha256':sha(proof_raw),'scope_sha256':sha(enc(scope)),'prior_receipt_sha256':transport.PRIOR_RECEIPT_SHA,
           'prior_snapshot_sha256':transport.PRIOR_SNAPSHOT,'target_snapshot_sha256':transport.TARGET_SNAPSHOT,
           'prior_manifest_sha256':sha(i['manifest']),'target_manifest_sha256':sha(i['target']),
           'prior_runtime_module_sha256':transport.MODULE_SHA,'target_runtime_module_sha256':scope['target_runtime_module_sha256'],
           'runtime_builder_sha':scope['runtime_builder_sha'],'prior_builder_sha':scope['prior_builder_sha'],'prior_overlay_sha256':scope['prior_overlay_sha256']}
    return ar,enc(state)+b'\n'

def durable(i,run,attempt):return shared.durable(i,run,attempt)

def intent_bytes(i,cap,raw,proof,revision,run,attempt):
    scope=cap[KIND]
    return enc({'status':'a10_worker_inactive_intent','authorization_sha':i['auth'],'target_sha':revision,'capsule_sha256':sha(raw),
      'proof_sha256':sha(proof),'prior_version':transport.WORKER,'prior_snapshot_sha256':transport.PRIOR_SNAPSHOT,
      'target_runtime_module_sha256':scope['target_runtime_module_sha256'],'target_manifest_sha256':scope['target_manifest_sha256'],
      'run_id':run,'run_attempt':attempt})+b'\n'

def fresh_context(i,cap,proof):
    revision=git_target(i);(seal,c,s),_=capture(i,source=cap['source_sha'],auth=i['auth'],revision=revision)
    old=overlay(i);scope=verify_review_context(i,cap,proof,seal,old)
    return revision,seal,c,s,old,scope

def intent(i,cap,raw,auth_raw,proof):
    revision,*_=fresh_context(i,cap,proof)
    env=i['env'];p=Path(env['RUNNER_TEMP'])/'a10-worker-upload-intent.json'
    a.recipient_persist_once(p,intent_bytes(i,cap,raw,proof,revision,positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')))

def provider_metadata(i,v):return json.loads(a.cli(['node',i['args'].wrangler,'versions','view',v,'--json','--name',a.WORKER],cwd=ROOT,env=os.environ.copy()))

def prepare(i,cap,raw,auth_raw,proof):
    revision,seal,c,s,old,scope=fresh_context(i,cap,proof);env=i['env'];run,n=positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')
    expected=intent_bytes(i,cap,raw,proof,revision,run,n)
    require(sync.trusted_artifact(run,f'a10-worker-upload-intent-{run}-{n}','a10-worker-upload-intent.json')==expected,'A10 immutable pre-upload intent differs')
    def guard():
        i['guard']();sync.direct_guard(i['auth'],revision)
        require(i['active']()==transport.WORKER and i['fixed_query'](a.RECIPIENT_D1_READ)[0]['snapshot_sha256']==transport.PRIOR_SNAPSHOT,'A10 prior moved before inactive upload')
    version,module=a.prepare_exact_reviewed_metadata_version(anchor=transport.WORKER,base_code_commit=scope['base_code_commit'],
        prior_builder_sha=scope['prior_builder_sha'],target_builder_sha=scope['runtime_builder_sha'],
        prior_manifest=i['manifest'],target_manifest=i['target'],prior_manifest_sha256=scope['prior_manifest_sha256'],target_manifest_sha256=scope['target_manifest_sha256'],
        prior_module_sha256=scope['prior_module_sha256'],target_module_sha256=scope['target_runtime_module_sha256'],
        prior_overlay=old,target_overlay=old,repo=ROOT,wrangler=i['args'].wrangler,cfg=i['cfg'],bindings=i['bindings'],
        active=i['active'],latest=i['latest'],details=i['details'],metadata=lambda v:provider_metadata(i,v),configuration=i['configuration'],
        upload=lambda body,ct:a.cf_version_api(i['account'],i['token'],'POST','?bindings_inherit=strict',body,ct),guard=guard)
    ar,sr=state_bytes(i,cap,raw,proof,revision,version,run,n)
    dest=Path(env['RUNNER_TEMP'])/'a11-attempt';dest.mkdir(mode=0o700,exist_ok=False)
    for name,b in (('activation-attempt.json',ar),('activation-context.json',sr)):a.recipient_persist_once(dest/name,b)

def public_invariants(cap,proof_raw):
    proof=contract.parse(proof_raw);r=cap[KIND]['protected_review_run'];n=proof['run_attempt']
    raw=sync.trusted_artifact(r,f'a10-worker-public-invariants-{r}-{n}','public-invariants.json',2*1024*1024)
    data=json.loads(raw,object_pairs_hook=contract.unique)
    require(set(data)=={'api','slalom'} and all(isinstance(v,str) for v in data.values()),'A10 public invariant archive shape differs')
    bodies={k:v.encode() for k,v in data.items()}
    require(all(sha(b)==transport.PUBLIC_SHA[k] for k,b in bodies.items()),'A10 sealed public invariant bytes differ')
    return bodies

def rederive(i,cap,raw,proof,version):
    revision=git_target(i)
    require(i['latest']()==version and i['active']() in (transport.WORKER,version) and version!=transport.WORKER,'A10 prepared Worker ownership lost')
    for v,m in ((transport.WORKER,transport.MODULE_SHA),(version,cap[KIND]['target_runtime_module_sha256'])):
        a.verify_provider_worker_module(i['details'](v),v,m);i['verify_config'](v)
    row=a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],transport.PRIOR_REV)
    transport.inspect_d1(row,transport.fixed_prior_pointer())
    old={**public_invariants(cap,proof),'canonical':row['canonical_json'].encode(),
         'release':enc({'version':transport.WORKER,'runtime_revision':transport.PRIOR_REV,'runtime_snapshot_sha256':transport.PRIOR_SNAPSHOT,'scope':'d1-authoritative'})}
    require({k:sha(b) for k,b in old.items()}==transport.PUBLIC_SHA,'A10 reconstructed authenticated prior public bytes differ')
    seal,c,s=derive(i,source=cap['source_sha'],auth=i['auth'],revision=revision,prior_row=row,public={h:old for h in sync.HOSTS})
    retained=overlay(i);scope=verify_review_context(i,cap,proof,seal,retained)
    i['guard']();return revision,seal,c,s,row,retained,scope

def recover_prepare(i,cap,raw,auth_raw,proof):
    env=i['env'];r,n=positive(env,'ORIGINAL_RUN'),positive(env,'ORIGINAL_ATTEMPT')
    job=shared.verify_original_attempt(i,cap,raw,proof,origin_run=r,origin_attempt=n)
    inventory=sync.api(f'actions/runs/{r}/artifacts?per_page=100')
    require(inventory.get('total_count')==len(inventory['artifacts'])<=100,'A10 original artifact enumeration differs')
    names={x['name'] for x in inventory['artifacts'] if not x.get('expired')}
    expected={f'cannainsider-activation-attempt-{r}-{n}',f'cannainsider-activation-context-{r}-{n}'}
    if expected<=names:
        ar,sr=durable(i,r,n);attempt=contract.validate_attempt(contract.parse(ar));version=attempt['new_version']
        revision,seal,c,s,row,old,scope=rederive(i,cap,raw,proof,version)
        require((ar,sr)==state_bytes(i,cap,raw,proof,revision,version,r,n),'A10 original durable attempt differs')
        origin={'kind':'exact_durable_attempt','run':r,'attempt':n,'attempt_sha256':sha(ar),'state_sha256':sha(sr)}
    else:
        require(not expected&names,'A10 incomplete durable artifact pair; no recovery write')
        pre=sync.trusted_artifact(r,f'a10-worker-upload-intent-{r}-{n}','a10-worker-upload-intent.json')
        require(i['active']()==transport.WORKER and i['latest']()!=transport.WORKER,'A10 no exact inactive orphan to adopt')
        version=i['latest']();revision,seal,c,s,row,old,scope=rederive(i,cap,raw,proof,version)
        require(pre==intent_bytes(i,cap,raw,proof,revision,r,n),'A10 immutable original pre-upload intent differs')
        steps=[st for st in job['steps'] if st['name']=='Prepare exact A10 inactive Worker']
        require(len(steps)==1 and steps[0].get('started_at') and steps[0].get('completed_at'),'A10 original upload window absent')
        bundle=a.build_original_worker(ROOT,i['args'].wrangler,i['cfg'],i['target'],scope['base_code_commit'],scope['runtime_builder_sha'],editorial_module=old)
        require(sha(bundle)==scope['target_runtime_module_sha256'],'A10 orphan rebuilt module differs')
        require(i['fixed_query'](a.RECIPIENT_D1_READ)[0]['snapshot_sha256']==transport.PRIOR_SNAPSHOT
            and a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],revision,allow_missing=True) is None,'A10 orphan unexpectedly staged')
        actual=a.verify_orphan_candidate(transport.WORKER,i['active'],i['latest'],lambda v:provider_metadata(i,v),i['details'],i['configuration'],i['cfg'],i['bindings'],
                bundle,a.version_tag(i['target']),i['guard'],(steps[0]['started_at'],steps[0]['completed_at']))
        require(actual==version,'A10 orphan identity changed')
        origin={'kind':'exact_verified_orphan','run':r,'attempt':n,'intent_sha256':sha(pre),'target_module_sha256':sha(bundle)}
    run,no=positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')
    ar,sr=state_bytes(i,cap,raw,proof,revision,version,run,no)
    dest=Path(env['RUNNER_TEMP'])/'a11-attempt';dest.mkdir(mode=0o700,exist_ok=False)
    for name,b in (('activation-attempt.json',ar),('activation-context.json',sr),('recovery-origin.json',enc(origin)+b'\n')):
        a.recipient_persist_once(dest/name,b)
    print(json.dumps({'status':'a10_worker_recovery_attempt_reconstructed','target_sha':revision,'version':version,'uploads':0}))

def verify_readback(seal,observed,version,*,rollback=False):
    data=a10.public_reads(observed)
    p=seal['prior_pointer'] if rollback else seal['target_pointer']
    expect=seal['prior_public_hashes'] if rollback else seal['target_public_hashes']
    require(data['release']==enc({'version':version,'runtime_revision':p['revision'],'runtime_snapshot_sha256':p['snapshot_sha256'],'scope':'d1-authoritative'})
        and all(sha(data[k])==expect[k] for k in ('canonical','api','slalom')),'A10 exact Worker/public projection differs')
    return True

def commit(i,cap,raw,auth_raw,proof,*,recovering=False):
    env=i['env'];run,n=positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')
    ar,sr=durable(i,run,n);attempt=contract.validate_attempt(contract.parse(ar));version=attempt['new_version']
    revision,seal,c,s,row,old,scope=rederive(i,cap,raw,proof,version)
    require((ar,sr)==state_bytes(i,cap,raw,proof,revision,version,run,n),'A10 independently reconstructed durable context differs')
    origin=None
    if recovering:
        r,no=positive(env,'ORIGINAL_RUN'),positive(env,'ORIGINAL_ATTEMPT')
        shared.verify_original_attempt(i,cap,raw,proof,origin_run=r,origin_attempt=no)
        origin=contract.parse(sync.trusted_artifact(run,f'a10-worker-recovery-origin-{run}-{n}','recovery-origin.json'))
        require(origin['run']==r and origin['attempt']==no,'A10 durable recovery origin detached')
        if origin['kind']=='exact_durable_attempt':
            original=durable(i,r,no)
            require(original==state_bytes(i,cap,raw,proof,revision,version,r,no)
                and origin=={'kind':'exact_durable_attempt','run':r,'attempt':no,'attempt_sha256':sha(original[0]),'state_sha256':sha(original[1])},
                'A10 original durable pair differs')
        else:
            pre=sync.trusted_artifact(r,f'a10-worker-upload-intent-{r}-{no}','a10-worker-upload-intent.json')
            require(pre==intent_bytes(i,cap,raw,proof,revision,r,no)
                and origin=={'kind':'exact_verified_orphan','run':r,'attempt':no,'intent_sha256':sha(pre),'target_module_sha256':scope['target_runtime_module_sha256']},
                'A10 orphan recovery proof differs')
    def guard():i['guard']();sync.direct_guard(i['auth'],revision)
    guard();require(i['latest']()==version and i['active']() in (transport.WORKER,version),'A10 prepared Worker ownership lost')
    oldp,newp=seal['prior_pointer'],seal['target_pointer']
    a.recipient_verified_pointer(row,oldp,row['canonical_json'],row['slalom_json'])
    target_row=a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],revision,allow_missing=True)
    pointer_fields=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
    def pointer():
        rows=i['query']('SELECT '+','.join('r.'+k for k in pointer_fields)+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1')
        require(len(rows)==1 and set(rows[0])==set(pointer_fields),'A10 exact active pointer unavailable');return rows[0]
    resume=recovering and (target_row is None or env.get('RECIPIENT_RESUME_PREPARED')=='true')
    if target_row is None:
        require(i['active']()==transport.WORKER and pointer()==oldp,'A10 cannot stage after authority moved')
        d1=a.recipient_local_module('d1-runtime-state')
        sql,snapshot=d1.recipient_stage_sql({'canonical':c,'slalom':s},revision,i['auth'],sha(i['target']),oldp['revision'],oldp['snapshot_sha256'],oldp['document_count'])
        require(snapshot==newp['snapshot_sha256'],'A10 exact immutable stage differs')
        dest=Path(env['RUNNER_TEMP'])/'a11-attempt';dest.mkdir(mode=0o700,exist_ok=True)
        p=dest/'a10-worker-stage.sql';a.recipient_persist_once(p,sql.encode())
        try:
            dc=HERE/'wrangler.d1.json';require(a.load(dc)['d1_databases']==i['cfg']['d1_databases'],'A10 D1 binding differs')
            guard();require(pointer()==oldp,'A10 prior pointer moved before immutable stage')
            result=subprocess.run(['node',str(i['args'].wrangler),'d1','execute','DB','--remote','--config',str(dc),'--yes','--file',str(p)],
              cwd=ROOT,env={**env,'CLOUDFLARE_API_TOKEN':i['d1_token']},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
            require(result.returncode==0,'A10 immutable stage failed')
        finally:p.unlink(missing_ok=True)
        target_row=a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],revision)
    a.recipient_verified_pointer(target_row,newp,c.decode(),s.decode())
    def deploy(v):
        require(v in (transport.WORKER,version),'A10 Worker deploy outside exact attempt')
        a.cli(['node',i['args'].wrangler,'versions','deploy',v+'@100','--yes','--name',a.WORKER],cwd=ROOT,env=env.copy())
    def observe(v,rollback=False):
        peer=transport.WORKER if v==version else version;p=oldp if rollback else newp
        def bounded():
            guard();require(i['active']()==v and i['latest']()==version and pointer()==p,'A10 exact propagation ownership moved')
        def check():
            bounded();verify_readback(seal,read_hosts(v,peer),v,rollback=rollback)
            if not rollback:read_pdf(i,v,peer=peer)
            bounded();return True
        return a.recipient_wait_for_propagation(check,bounded)
    already=i['active']()==version and pointer()==newp
    state=a.recipient_classify_recovery(i['active'](),i['latest'](),pointer(),transport.WORKER,version,oldp,newp)
    mutate=a.recover_recipient_prepared if recovering and (state!='prepared_inactive' or not resume) else a.commit_recipient_prepared
    result=mutate(prior_worker=transport.WORKER,target_worker=version,prior=oldp,target=newp,active=i['active'],latest=i['latest'],pointer=pointer,
        query=i['query'],deploy=deploy,guard=guard,readback=lambda:observe(version),rollback_readback=lambda:observe(transport.WORKER,True),
        worker_first_readback=lambda:observe(version,True))
    require(result is True,'A10 exact rollback/predecessor verified; no successor receipt')
    receipt={'status':'live_readback_verified','mode':MODE,'prior_worker_version':transport.WORKER,'prior_runtime_module_sha256':transport.MODULE_SHA,
        'prior_builder_sha':scope['prior_builder_sha'],'runtime_builder_sha':scope['runtime_builder_sha'],'code_commit':scope['base_code_commit'],
        'prior_overlay_sha256':scope['prior_overlay_sha256'],'runtime_overlay_sha256':scope['prior_overlay_sha256'],'protected_review_run':scope['protected_review_run'],'protected_review_sha256':scope['protected_review_sha256'],
        'prior_manifest_sha256':sha(i['manifest']),'manifest_sha256':sha(i['target']),'runtime_version':version,'runtime_module_sha256':scope['target_runtime_module_sha256'],
        'runtime_snapshot_sha256':transport.TARGET_SNAPSHOT,'runtime_revision':revision,'target_sha':revision,'baseline_sha':transport.PRIOR_REV,
        'source_sha':cap['source_sha'],'authorization_sha':i['auth'],'capsule_sha256':sha(raw),'editorial_overlay':i['prior']['editorial_overlay'],
        'registry_sha256':transport.TARGET_PUBLIC_SHA['api'],'canonical_sha256':transport.TARGET_PUBLIC_SHA['canonical'],'slalom_sha256':transport.TARGET_PUBLIC_SHA['slalom'],
        'changed_metadata_records':20,'held_id':a10.HELD,'verified_existing_public_pdf_gets':40,'worker_writes':1,
        'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,'idempotent_noop':already,
        'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        **({'recovery_origin':origin} if origin else {}),'hosts':[{'host':h,'registry_count':transport.COUNT,'verified_documents':0} for h in sync.HOSTS]}
    transport.verify_receipt(receipt,cap,raw,i['manifest'],i['target'])
    for name,body in (('final/receipt.json',enc(receipt)+b'\n'),('staged/legacy-public-mirror.json',i['target'])):
        p=Path(env['RUNNER_TEMP'])/name;p.parent.mkdir(mode=0o700,exist_ok=False);a.recipient_persist_once(p,body)
    print(json.dumps({'status':receipt['status'],'target_sha':revision,'idempotent_noop':already}))

def verify_historical_git_revision(auth,target):
    """Read-only proof of a historical A10 immutable revision after main advances.
    Exact ancestry is mandatory. Reuse the normal tag/parent/message/tree
    verifier with the observed protected head as its bracketing guard; no
    authorization to write the old revision or deploy it is created.
    """
    head=sync.branch('main')
    require(all(sync.COMMIT.fullmatch(v or '') for v in (auth,target,head))
        and sync.api('compare/'+auth+'...'+head).get('status') in ('identical','ahead'),
        'A10 historical authorization not retained on protected main')
    sync.direct_guard(auth,target,recovery_head=head)
    require(sync.api('git/commits/'+target)['tree']['sha']==sync.api('git/commits/'+transport.PRIOR_REV)['tree']['sha'],
        'A10 historical immutable revision tree differs')
    sync.verify_direct_revision(auth,target,transport.PRIOR_REV,sync.release_tree(transport.PRIOR_REV),{},recovery_head=head)
    sync.direct_guard(auth,target,recovery_head=head)
    return True


def verify_persisted_receipt(run_id,receipt,manifest,*,same_run_final=False):
    """Authenticate standard receipt/artifacts, exact owner source proof and
    same-tree revision. No provider secrets, no independent writer."""
    auth=receipt['authorization_sha'];ledger=sync.raw(a10.LEDGER_PATH,auth);prior,old_manifest=transport.protected_prior(sync)
    i={'env':{'GITHUB_RUN_ID':str(run_id)},'auth':auth,'ledger':ledger,'manifest':old_manifest,'target':manifest,'prior':prior}
    cap,raw,_,proof=protected_owner(i)
    transport.verify_receipt(receipt,cap,raw,old_manifest,manifest)
    require(receipt['editorial_overlay']==prior['editorial_overlay'],'A10 receipt changed retained editorial overlay')
    if same_run_final:
        require(sync.branch('main')==auth,'A10 own final protected main advanced')
        verify_current_git_revision(auth,receipt['target_sha'],sync.release_tree(transport.PRIOR_REV))
    else:verify_historical_git_revision(auth,receipt['target_sha'])
    if same_run_final:
        env=os.environ;require(check_env(env,'final')==auth and positive(env,'GITHUB_RUN_ID')==run_id,'A10 same-run final outside exact gate')
        run=sync.api('actions/runs/'+str(run_id))
        require(run.get('path')==WORKFLOW and run.get('head_branch')=='main' and run.get('repository',{}).get('full_name')==REPO
                and run.get('head_repository',{}).get('full_name')==REPO and run.get('run_attempt')==positive(env,'GITHUB_RUN_ATTEMPT')
                and run.get('status')=='in_progress','A10 exact final producer differs')
    else:run=sync.run_checked(run_id,WORKFLOW)
    require(run.get('head_sha')==auth and run.get('event')=='workflow_dispatch','A10 receipt producer differs')
    n=run['run_attempt'];jobs=sync.api(f'actions/runs/{run_id}/attempts/{n}/jobs?per_page=100')
    require(jobs['total_count']==len(jobs['jobs'])<=100,'A10 receipt job enumeration differs')
    attempt,apply=shared.resolve_completed_apply_attempt(run_id,n,auth,jobs['jobs'])
    require(all(shared.verified_prerequisite_gate(run_id,n,auth,jobs['jobs'],name) for name in ('verify-contract','verify-release','create-public-revision')),
            'A10 prerequisite protected gates not successful')
    if not same_run_final:
        require(any(j['name']=='final-readback' and j['conclusion']=='success' for j in jobs['jobs']),'A10 independent final-readback not successful')
    steps=(('Reconstruct exact A10 original attempt or verified inactive orphan (read only)',
            'Resume or reconcile exact A10 owned D1 CAS and Worker without upload')
           if 'recovery_origin' in receipt else
           ('Seal exact A10 Worker inactive upload intent (read only)','Prepare exact A10 inactive Worker','Stage and activate exact A10 D1 CAS and Worker with rollback'))
    require(all(any(st['name']==name and st['conclusion']=='success' for st in apply['steps']) for name in steps),'A10 protected apply step provenance differs')
    config=sync.raw('cannainsider3/wrangler.production.json',auth)
    actual=durable(i,run_id,attempt)
    require(actual==state_bytes(i,cap,raw,proof,receipt['target_sha'],receipt['runtime_version'],run_id,attempt,config_raw=config),
            'A10 exact final immutable attempt/context bytes differ')
    if 'recovery_origin' in receipt:
        origin=contract.parse(sync.trusted_artifact(run_id,f'a10-worker-recovery-origin-{run_id}-{attempt}','recovery-origin.json'))
        require(origin==receipt['recovery_origin'],'A10 recovery origin receipt differs')
        r,no=origin['run'],origin['attempt'];orig=sync.api(f'actions/runs/{r}/attempts/{no}')
        require(orig.get('head_sha')==auth and orig.get('event')=='workflow_dispatch' and orig.get('path')==WORKFLOW
            and orig.get('status')=='completed' and orig.get('repository',{}).get('full_name')==REPO
            and orig.get('head_repository',{}).get('full_name')==REPO,'A10 original recovery source differs')
        if origin['kind']=='exact_durable_attempt':
            ar,sr=durable(i,r,no)
            require((ar,sr)==state_bytes(i,cap,raw,proof,receipt['target_sha'],receipt['runtime_version'],r,no,config_raw=config)
                and origin['attempt_sha256']==sha(ar) and origin['state_sha256']==sha(sr),'A10 original durable pair receipt differs')
        else:
            pre=sync.trusted_artifact(r,f'a10-worker-upload-intent-{r}-{no}','a10-worker-upload-intent.json')
            require(origin['kind']=='exact_verified_orphan' and origin['intent_sha256']==sha(pre)
                and pre==intent_bytes(i,cap,raw,proof,receipt['target_sha'],r,no)
                and origin['target_module_sha256']==receipt['runtime_module_sha256'],'A10 orphan receipt provenance differs')
    return True

def final_readback(env):
    auth=check_env(env,'final');run=positive(env,'GITHUB_RUN_ID');revision=env.get('PUBLIC_SHA','')
    require(sync.COMMIT.fullmatch(revision),'A10 final exact Git revision missing');sync.direct_guard(auth,revision)
    receipt=contract.parse(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'))
    manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    require(receipt['authorization_sha']==auth and receipt['target_sha']==revision,'A10 detached final receipt')
    verify_persisted_receipt(run,receipt,manifest,same_run_final=True)
    seal={'target_pointer':{'revision':revision,'snapshot_sha256':transport.TARGET_SNAPSHOT},'target_public_hashes':transport.TARGET_PUBLIC_SHA}
    verify_readback(seal,read_hosts(receipt['runtime_version']),receipt['runtime_version']);sync.direct_guard(auth,revision)
    require(sync.branch('main')==auth,'A10 final protected main advanced')
    print(json.dumps({'status':'live_readback_verified','mode':MODE,'target_sha':revision,'host_hashes':8,'document_count':transport.COUNT}))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',required=True,choices=tuple(PHASE_JOB))
    phase=parser.parse_args().phase;os.umask(0o077)
    if phase=='final':return final_readback(os.environ)
    i=inputs(os.environ,phase)
    if phase=='review':return review(i)
    cap,raw,auth_raw,proof=protected_owner(i)
    if phase in ('git-plan','git'):
        print(json.dumps(git_phase(i,cap,raw,proof,create=phase=='git')));return
    if phase in ('commit','recover'):return commit(i,cap,raw,auth_raw,proof,recovering=phase=='recover')
    return {'intent':intent,'prepare':prepare,'recover-prepare':recover_prepare}[phase](i,cap,raw,auth_raw,proof)
if __name__=='__main__':main()
