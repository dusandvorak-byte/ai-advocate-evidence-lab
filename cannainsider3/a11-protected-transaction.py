"""One exact A11 lane within existing serialized Publisher.
Only protected main may issue a digest-only review; a distinct exact
authorization and successful producer artifact are mandatory for apply.
No R2 writes, PDF uploads or generic record edits.
"""
import argparse,datetime,hashlib,importlib.util,json,os,re,subprocess,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
spec=importlib.util.spec_from_file_location('a11_activation',HERE/'activate-public-mirror.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
sync=a.sync;contract=sync.capsule_contract;tx=a.recipient_local_module('recipient-metadata-transaction');a10=a.recipient_local_module('a10-same-worker-transaction')
LEDGER_PATH='ops/release-pipeline/a11-combined-source-ledger.json'
WORKFLOW='.github/workflows/cannainsider-publish.yml'
REPO='dusandvorak-byte/ai-advocate-evidence-lab'
require=a.require;sha=a.sha
PHASE_JOB={'review':'a11-protected-review','git-plan':'verify-release','git':'create-public-revision','intent':'a11-protected-apply','prepare':'a11-protected-apply','commit':'a11-protected-apply','recover-prepare':'a11-protected-apply','recover':'a11-protected-apply','final':'final-readback'}

def positive(env,key):
    s=env.get(key,'');require(re.fullmatch(r'[1-9][0-9]*',s or ''),'A11 missing run identity');return int(s)

def normalized_env(env,phase):
    e=dict(env)
    if phase not in ('review','final') and e.get('PUBLISH_OPERATION')=='a11_metadata_apply' and not e.get('ORIGINAL_RUN') and not e.get('ORIGINAL_ATTEMPT'):
        n=positive(e,'GITHUB_RUN_ATTEMPT')
        if n>1:
            e['ORIGINAL_RUN']=str(positive(e,'GITHUB_RUN_ID'));e['ORIGINAL_ATTEMPT']=str(n-1)
            # Same approved rerun reuses the exact attempt. Do not silently
            # convert an already staged, possibly rolled-back attempt into
            # explicit prepared-resume approval.
            e.setdefault('RECIPIENT_RESUME_PREPARED','false')
    return e

def env_check(env,phase):
    require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')=='refs/heads/main'
        and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==PHASE_JOB[phase]
        and env.get('PUBLISH_OPERATION')==('a11_metadata_review' if phase=='review' else 'a11_metadata_apply')
        and sync.COMMIT.fullmatch(env.get('GITHUB_SHA','')) and env.get('AUTH_SHA')==env['GITHUB_SHA'],
        'A11 requires protected current-main manual Publisher phase')
    positive(env,'GITHUB_RUN_ID');positive(env,'GITHUB_RUN_ATTEMPT');positive(env,'PRIOR_RECEIPT_RUN')
    require(env.get('RECIPIENT_DRY_RUN')==('true' if phase=='review' else 'false') and
            env.get('RECIPIENT_APPLY')==('false' if phase=='review' else 'true'),'A11 exact exclusive dry-run/apply input')
    recover=bool(env.get('ORIGINAL_RUN') or env.get('ORIGINAL_ATTEMPT'))
    require(bool(env.get('ORIGINAL_RUN'))==bool(env.get('ORIGINAL_ATTEMPT')) and (not recover or phase in ('git-plan','git','recover-prepare','recover')),
            'A11 original attempt inputs are not valid for this phase')
    require(env.get('RECIPIENT_RESUME_PREPARED','false')!='true' or recover,'A11 explicit prepared resume requires original attempt')
    if phase in ('recover-prepare','recover'):require(recover,'A11 recovery requires exact original attempt')
    if phase in ('git-plan','git','final'):
        require(not any(env.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),
                'A11 Git-only phase must not inherit provider credentials')
    return env['GITHUB_SHA']

def inputs(env,phase):
    env=normalized_env(env,phase);auth=env_check(env,phase)
    require(sync.branch('main')==auth,'A11 protected main advanced')
    old_raw=sync.receipt_for(contract.relation_correction_module().A11_COMBINED_REVIEW_RUN,evidence=True).raw
    rr=positive(env,'PRIOR_RECEIPT_RUN');prior_raw=sync.receipt_for(rr,evidence=True).raw
    prior=contract.parse(prior_raw)
    require(prior.get('mode') in (a10.OPERATION,'a10_metadata_worker_v1') and sha(prior_raw)==env.get('A11_RECEIPT_SHA'),'A11 exact actual A10 receipt required')
    manifest=sync.prior_manifest_bytes(rr,prior,None)
    if prior.get('mode')=='a10_metadata_worker_v1':
        old_manifest=sync.prior_manifest_bytes(contract.relation_correction_module().A11_COMBINED_REVIEW_RUN,contract.parse(old_raw),None)
        transport=a.recipient_local_module('a10-transport-contract')
    else:old_manifest=manifest;transport=None
    append_receipt_raw=append_manifest_raw=None
    if prior.get('mode')=='a10_metadata_worker_v1' and prior.get('baseline_sha')==tx.A11_504_PRIOR_REV:
        append,append_manifest_raw=transport.protected_prior(sync)
        append_receipt_raw=sync.receipt_for(transport.PRIOR_RUN,evidence=True).raw
        require(sha(append_receipt_raw)==tx.A11_504_RECEIPT_SHA and append==contract.parse(append_receipt_raw),"A11 exact #504 receipt evidence differs")
    ledger=sync.raw(LEDGER_PATH,auth);require(sha(ledger)==contract.relation_correction_module().A11_COMBINED_SHA,'A11 source ledger changed')
    a10_ledger=sync.raw(a10.LEDGER_PATH,prior['source_sha'])
    def guard():require(sync.branch('main')==auth,'A11 protected main advanced')
    if phase in ('git-plan','git'):return locals()
    cfg_path=HERE/'wrangler.production.json';args=argparse.Namespace(config=cfg_path,checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,fixed_query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN'];zone=env.get('CANNAINSIDER_ZONE_ID','')
    require(re.fullmatch(r'[a-f0-9]{32}',zone),'A11 exact production zone required')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID']
    bindings=a.load(HERE/'production-bindings.json')
    def configuration(version):
        return a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+version),
              a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),version)
    def verify_config(version):
        actual,observed=configuration(version);require(actual==cfg,'A11 production config changed');contract.verify_bindings(bindings,observed)
    def query(sql):return a.cf_d1_query(account,d1_token,db,sql)
    return locals()

def read_hosts(version,peer=None):
    result={}
    for host in sync.HOSTS:
        result[host]={}
        for k,path in tx.A11_PUBLIC_PATHS.items():
            body,headers=a.read_public(host,path,version,recipient_peer=peer);result[host][k]=(body,headers.get('X-CannaInsider-Version'))
    return result

def anchor_count(i):
    return 498 if i['prior'].get('baseline_sha')==tx.A11_504_PRIOR_REV else 492


def rebind(i,*,provider_active,provider_module_sha256,d1_row,public):
    kw=dict(ledger_raw=i['ledger'],old_receipt_raw=i['old_raw'],successor_receipt_raw=i['prior_raw'],successor_run=i['rr'],
        manifest_raw=i['manifest'],a10_ledger_raw=i['a10_ledger'],old_manifest_raw=i.get('old_manifest'),a10_transport=i.get('transport'),
        provider_active=provider_active,provider_latest=provider_active,provider_module_sha256=provider_module_sha256,d1_row=d1_row,public=public)
    if anchor_count(i)==498:
        return tx.rebind_a11_after_authenticated_a10_504(contract,a10,**kw,append_receipt_raw=i['append_receipt_raw'],append_manifest_raw=i['append_manifest_raw'])
    return tx.rebind_a11_after_authenticated_a10(contract,a10,**kw)


def capture(i):
    prior=i['prior'];version=i['active']()
    require(version==i['latest']()==prior['runtime_version'],'A11 live Worker not exact predecessor')
    i['verify_config'](version)
    module=a.verify_provider_worker_module(i['details'](version),version,prior['runtime_module_sha256'])
    rows=i['fixed_query'](a.RECIPIENT_D1_READ);require(len(rows)==1,'A11 missing exact fixed SELECT')
    old_row=a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],prior['target_sha'])
    identity=prior_identity(i,old_row)
    a.recipient_verified_pointer(old_row,{'revision':prior['target_sha'],**identity,'snapshot_sha256':prior['runtime_snapshot_sha256'],'document_count':anchor_count(i)},old_row['canonical_json'],old_row['slalom_json'])
    require(rows[0]=={k:old_row[k] for k in rows[0]},'A11 active pointer differs from authenticated immutable row')
    public=read_hosts(version)
    c=rebind(i,provider_active=version,provider_module_sha256=module,d1_row=rows[0],public=public)
    i['guard']();require(i['active']()==i['latest']()==version and i['fixed_query'](a.RECIPIENT_D1_READ)==rows,'A11 predecessor drifted during capture')
    return c

def git_source_plan(i,c):
    tree=sync.release_tree(c['prior_revision'])
    paths=('data/documents-2026.json','web/data/documents-2026.json')
    require(all(tree.get(p,{}).get('mode')=='100644' and tree[p].get('type')=='blob' for p in paths),'A11 exact Git canonical aliases unavailable')
    raw=sync.git_blob(paths[0],tree)
    expected_git=i['transport'].GIT_CANONICAL_SHA if anchor_count(i)==498 else a10.GIT_CANONICAL_SHA
    require(raw==sync.git_blob(paths[1],tree) and sha(raw)==expected_git,'A11 Git predecessor bytes changed')
    data=contract.relation_correction_module().load(raw);rows={d['id']:d for d in data['documents']}
    before=contract.parse(i['ledger']);approved={r['id']:r for r in before['rows']}
    require(len(rows)==anchor_count(i) and set(approved)<=set(rows),'A11 Git canonical IDs differ')
    import copy
    target=copy.deepcopy(data);out={d['id']:d for d in target['documents']}
    for k,rec in approved.items():
        old=rows[k];require(old['public']['pdf']==rec['pdf'] and old['public']['sha256']==rec['sha256'],'A11 Git exact PDF mismatch')
        for change in rec['changes']:
            f=change['field'];require((f in old)==change['before_present'] and old.get(f)==change['before'],'A11 Git exact source change mismatch')
            out[k][f]=copy.deepcopy(change['after'])
    require(sum(rows[k]!=out[k] for k in rows)==64 and list(out)==list(rows),'A11 Git exact source-only scope differs')
    payload=(json.dumps(target,ensure_ascii=False,indent=2)+'\n').encode()
    oid=sync.git_object_sha(payload)
    return tree,dict.fromkeys(paths,oid),{oid:payload}

def overlay(i,c,web):
    prior=i['prior'];v=c['prior_worker_version']
    old=a.editorial_payload.retain_overlay_from_verified_receipt(prior,v,c['prior_module_sha256'],i['active'](),i['latest'](),a.git_file)
    descriptor,new=a.a11_verified_target_overlay(web,prior,i['rr'])
    return old,descriptor,new

def make_scope(c,proof_raw,source,web,old,descriptor,new):
    proof=contract.parse(proof_raw)
    return {'review_ledger_sha256':c['ledger_sha256'],'protected_review_sha256':sha(proof_raw),'protected_review_run':proof['run_id'],
        'prior_receipt_run':c['prior_receipt_run'],'prior_receipt_sha256':c['prior_receipt_sha256'],
        'prior_snapshot_sha256':c['prior_snapshot_sha256'],'target_snapshot_sha256':c['target_snapshot_sha256'],
        'prior_manifest_sha256':c['prior_manifest_sha256'],'target_manifest_sha256':c['target_manifest_sha256'],'prior_module_sha256':c['prior_module_sha256'],
        'prior_builder_sha':c['prior_builder_sha'],'target_builder_sha':source,'base_code_commit':c['base_code_commit'],
        'prior_overlay_sha256':sha(old),'target_overlay_sha256':sha(new),'target_public_slalom_sha256':tx.A11_EXPECTED_PUBLIC_SLALOM_SHA,
        'web_assets':web,'target_overlay_descriptor_sha256':sha(tx.encode(descriptor)),'target_runtime_module_sha256':c['target_runtime_module_sha256']}

def web_input(env):
    web={'source_sha':env.get('A11_OVERLAY_SOURCE'),'audit_run':positive(env,'A11_OVERLAY_RUN'),'artifact_sha256':env.get('A11_OVERLAY_SHA'),
         'paths':sorted(a.editorial_payload.HOME_LAYOUT_PATHS)}
    require(sync.COMMIT.fullmatch(web['source_sha'] or '') and sync.SHA.fullmatch(web['artifact_sha256'] or ''),'A11 exact editorial audit input missing')
    return web

def review(i):
    env=i['env'];source=i['auth'];c=capture(i);web=web_input(env)
    old,descriptor,new=overlay(i,c,web)
    args=i['args'];cfg=i['cfg']
    old_bundle=a.build_original_worker(ROOT,args.wrangler,cfg,i['manifest'],c['base_code_commit'],c['prior_builder_sha'],editorial_module=old)
    a.verify_provider_worker_module(i['details'](c['prior_worker_version']),c['prior_worker_version'],c['prior_module_sha256'],expected_bundle=old_bundle)
    candidate=a.build_original_worker(ROOT,args.wrangler,cfg,c['target_manifest'],c['base_code_commit'],source,editorial_module=new)
    require(candidate!=old_bundle,'A11 candidate module did not change');c['target_runtime_module_sha256']=sha(candidate)
    tree,entries,blobs=git_source_plan(i,c)
    require(capture(i)=={k:v for k,v in c.items() if k!='target_runtime_module_sha256'},'A11 predecessor changed during review build')
    proof=tx.seal_a11_review_proof(c,protected_source_sha=source,run_id=positive(env,'GITHUB_RUN_ID'),run_attempt=positive(env,'GITHUB_RUN_ATTEMPT'))
    proof_raw=tx.encode(proof)+b'\n'
    cap={'schema_version':1,'source_sha':source,'prior_release_sha':c['prior_revision'],'prior_worker_version':c['prior_worker_version'],'documents':[],
         tx.A11_SCOPE:make_scope(c,proof_raw,source,web,old,descriptor,new)}
    dest=Path(env['RUNNER_TEMP'])/'a11-review';dest.mkdir(mode=0o700,exist_ok=False)
    a.recipient_persist_once(dest/'proof.json',proof_raw)
    a.recipient_persist_once(dest/'capsule-candidate.json',tx.encode(cap)+b'\n')
    # Only two already-public invariant endpoint bodies. No raw D1, PDF or
    # mutable source snapshot. Recovery rechecks their sealed public hashes.
    a.recipient_persist_once(dest/'public-invariants.json',tx.encode({k:c['prior_public'][k].decode() for k in ('registry','institutions')})+b'\n')
    print(json.dumps({'status':proof['status'],'proof_sha256':sha(proof_raw),'capsule_candidate_sha256':sha((dest/'capsule-candidate.json').read_bytes()),'production_authority':False}))

def protected_owner(i):
    env=i['env'];auth=i['auth'];raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth)
    cap=contract.verify_a11_capsule(raw,auth_raw);source=cap['source_sha']
    a10.exact_commit_delta(sync,source,auth,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    require(sync.raw(LEDGER_PATH,source)==i['ledger'] and cap[tx.A11_SCOPE]['prior_receipt_run']==i['rr'],'A11 source/predecessor moved')
    rr=cap[tx.A11_SCOPE]['protected_review_run'];run=sync.run_checked(rr,WORKFLOW)
    require(run.get('head_sha')==source and run.get('event')=='workflow_dispatch' and rr!=positive(env,'GITHUB_RUN_ID'),'A11 review producer not exact')
    attempt=run['run_attempt'];jobs=sync.api(f'actions/runs/{rr}/attempts/{attempt}/jobs?per_page=100')
    require(jobs['total_count']==len(jobs['jobs']) and any(j['name']=='a11-protected-review' and j['conclusion']=='success' for j in jobs['jobs'])
        and all(j['conclusion'] in ('success','skipped') for j in jobs['jobs']),'A11 review run not successful')
    proof_raw=sync.trusted_artifact(rr,f'a11-protected-proof-{rr}-{attempt}','proof.json')
    candidate=sync.trusted_artifact(rr,f'a11-capsule-candidate-{rr}-{attempt}','capsule-candidate.json')
    require(raw==candidate and sha(proof_raw)==cap[tx.A11_SCOPE]['protected_review_sha256'],'A11 owner capsule not exact protected review candidate')
    return cap,raw,auth_raw,proof_raw


def prior_identity(i,row):
    expected={k:i['prior'][k] for k in ('authorization_sha','manifest_sha256')}
    require({k:row[k] for k in expected}==expected,'A11 immutable predecessor D1 identity differs from authenticated A10 receipt')
    return expected

def git_phase(i,cap,raw,proof_raw,*,create):
    env=i['env'];auth=i['auth'];proof=contract.parse(proof_raw);prior=i['prior']
    require(cap['prior_release_sha']==prior['target_sha'] and cap['prior_worker_version']==prior['runtime_version']
            and proof['prior_snapshot_sha256']==prior['runtime_snapshot_sha256'] and proof['prior_receipt_sha256']==sha(i['prior_raw']),
            'A11 Git-only protected predecessor differs')
    tree,entries,blobs=git_source_plan(i,{'prior_revision':prior['target_sha']})
    def verify(revision):
        sync.verify_direct_revision(auth,revision,prior['target_sha'],tree,entries)
        result=sync.release_tree(revision)
        require(all(sync.git_blob(p,result)==blobs[oid] for p,oid in entries.items()),'A11 exact immutable public Git alias bytes differ')
    def live_guard():
        i['guard']()
        for h in sync.HOSTS:
            body,version=sync.read_host_raw(h,'/api/release')
            require(version==prior['runtime_version'] and sha(body)==proof['prior_public_sha256']['release'],'A11 live prior changed before Git write')
    revision=sync.direct_revision(auth)
    if env.get('ORIGINAL_RUN'):
        require(sync.COMMIT.fullmatch(revision or ''),'A11 recovery immutable revision absent')
        verify(revision)
    elif revision:
        verify(revision);live_guard()
    elif create:
        live_guard()
        revision=sync.write_exact_public_revision(auth,prior['target_sha'],tree,entries,blobs,live_guard,verify)
    else:
        live_guard()
    i['guard']()
    if create:
        require(sync.COMMIT.fullmatch(revision or ''),'A11 immutable revision missing')
        return {'status':'revision_ready','release_mode':'a11_metadata_apply','target_sha':revision}
    return {'status':'a11_metadata_apply','prior_receipt_run':i['rr']}

def owner_context(i,cap,proof_raw):
    c=capture(i);c['target_runtime_module_sha256']=cap[tx.A11_SCOPE]['target_runtime_module_sha256']
    web=cap[tx.A11_SCOPE]['web_assets'];old,descriptor,new=overlay(i,c,web)
    return c,old,descriptor,new
def verified_git_target(i,c):
    env=i['env'];auth=i['auth'];revision=sync.direct_revision(auth)
    require(sync.COMMIT.fullmatch(revision or '') and revision==env.get('PUBLIC_SHA'),'A11 exact revision job output differs')
    tree,entries,blobs=git_source_plan(i,c)
    sync.verify_direct_revision(auth,revision,c['prior_revision'],tree,entries)
    result=sync.release_tree(revision)
    require(all(sync.git_blob(p,result)==blobs[oid] for p,oid in entries.items()),'A11 exact immutable public Git alias bytes differ')
    return revision

def intent_record(i,cap,raw,c,revision):
    env=i['env']
    return {'status':'a11_inactive_upload_intent','authorization_sha':i['auth'],'target_sha':revision,'capsule_sha256':sha(raw),
            'proof_sha256':cap[tx.A11_SCOPE]['protected_review_sha256'],'prior_version':c['prior_worker_version'],
            'prior_snapshot_sha256':c['prior_snapshot_sha256'],'target_runtime_module_sha256':c['target_runtime_module_sha256'],
            'target_manifest_sha256':c['target_manifest_sha256'],'run_id':positive(env,'GITHUB_RUN_ID'),'run_attempt':positive(env,'GITHUB_RUN_ATTEMPT')}

def intent(i,cap,raw,auth_raw,proof_raw):
    c,old,descriptor,new=owner_context(i,cap,proof_raw)
    tx.a11_approved_activation_scope(contract,raw,auth_raw,context=c,proof_raw=proof_raw,prior_overlay=old,target_overlay=new,target_overlay_descriptor=descriptor)
    revision=verified_git_target(i,c);i['guard']()
    p=Path(i['env']['RUNNER_TEMP'])/'a11-upload-intent.json'
    a.recipient_persist_once(p,tx.encode(intent_record(i,cap,raw,c,revision))+b'\n')

def prepare(i,cap,raw,auth_raw,proof_raw):
    c,old,descriptor,new=owner_context(i,cap,proof_raw);env=i['env'];auth=i['auth']
    tx.a11_approved_activation_scope(contract,raw,auth_raw,context=c,proof_raw=proof_raw,prior_overlay=old,target_overlay=new,target_overlay_descriptor=descriptor)
    revision=verified_git_target(i,c)
    def guard():
        i['guard']();sync.direct_guard(auth,revision)
        require(i['active']()==c['prior_worker_version'] and i['fixed_query'](a.RECIPIENT_D1_READ)[0]['snapshot_sha256']==c['prior_snapshot_sha256'],'A11 live prior changed before prepare')
    guarded=guard
    env_run,env_attempt=positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')
    sealed_intent=sync.trusted_artifact(env_run,f'a11-upload-intent-{env_run}-{env_attempt}','a11-upload-intent.json')
    require(sealed_intent==tx.encode(intent_record(i,cap,raw,c,revision))+b'\n','A11 immutable pre-upload intent differs')
    def metadata(v):return json.loads(a.cli(['node',i['args'].wrangler,'versions','view',v,'--json','--name',a.WORKER],cwd=ROOT,env=os.environ.copy()))
    version,module=a.prepare_a11_reviewed_inactive(capsule_raw=raw,authorization_raw=auth_raw,proof_raw=proof_raw,context=c,
        prior_receipt=i['prior'],prior_manifest=i['manifest'],target_overlay=new,target_overlay_descriptor=descriptor,repo=ROOT,wrangler=i['args'].wrangler,cfg=i['cfg'],bindings=i['bindings'],
        active=i['active'],latest=i['latest'],details=i['details'],metadata=metadata,configuration=i['configuration'],
        upload=lambda body,ctype:a.cf_version_api(i['account'],i['token'],'POST','?bindings_inherit=strict',body,ctype),guard=guarded)
    require(module==c['target_runtime_module_sha256'],'A11 inactive module differs from dry-run')
    attempt,state=tx.make_a11_prepared_state(contract,cap,raw,c,proof_raw,authorization=auth,revision=revision,
       config_raw=i['cfg_path'].read_bytes(),target_version=version,target_module=module,run_id=positive(env,'GITHUB_RUN_ID'),run_attempt=positive(env,'GITHUB_RUN_ATTEMPT'))
    dest=Path(env['RUNNER_TEMP'])/'a11-attempt';dest.mkdir(mode=0o700,exist_ok=False)
    for name,b in [('activation-attempt.json',attempt),('activation-context.json',state)]:
        a.recipient_persist_once(dest/name,b)
    print(json.dumps({'status':'a11_inactive_prepared','target_sha':revision,'version':version,'module_sha256':module}))
def public_invariants(cap,proof_raw):
    proof=contract.parse(proof_raw);review_run=cap[tx.A11_SCOPE]['protected_review_run'];attempt=proof['run_attempt']
    raw=sync.trusted_artifact(review_run,f'a11-public-invariants-{review_run}-{attempt}','public-invariants.json',2*1024*1024)
    data=json.loads(raw,object_pairs_hook=contract.unique)
    require(set(data)=={'registry','institutions'} and all(isinstance(v,str) for v in data.values()),'A11 public invariant archive shape differs')
    bodies={k:v.encode() for k,v in data.items()}
    require(all(sha(b)==proof['prior_public_sha256'][k] for k,b in bodies.items()),'A11 sealed public invariant bytes differ')
    return bodies

def replay_prior_slalom(i,old_row,invariants,expected):
    """Authenticated exact original builder source; no mutable current code or
    historic PDF fetch. The complete result must match protected old SHA."""
    original=contract.parse(i['old_raw'])['authorization_sha']
    files={'runtime-live-slalom-projection.mjs':'e3228a33e9f142a6bcd92e347d1906174ef3bee1','runtime-justice-slalom-projection.mjs':'030962fd1806d27ff7ca74c7ea33d99ba99cc4fb'}
    with tempfile.TemporaryDirectory(prefix='a11-recovery-') as d:
        local=Path(d)
        for name,blob in files.items():(local/name).write_bytes(a.git_file('cannainsider3/'+name,original,blob))
        for name,body in {'base':old_row['slalom_json'].encode(),'canonical':old_row['canonical_json'].encode(),**invariants}.items():
            (local/(name+'.json')).write_bytes(body)
        (local/'replay.mjs').write_text("""import fs from 'node:fs';import {projectLiveSlalom} from './runtime-live-slalom-projection.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n+'.json',import.meta.url),'utf8'));
process.stdout.write(JSON.stringify(projectLiveSlalom(read('base'),read('canonical'),read('registry'),read('institutions').institutions)));
""")
        run=subprocess.run(['node',str(local/'replay.mjs')],cwd=local,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=60)
        require(run.returncode==0 and sha(run.stdout)==expected,'A11 exact original Slalom reconstruction differs')
        return run.stdout

def rederive(i,cap,raw,auth_raw,proof_raw,*,target_version):
    """Never load runner-local raw context. Re-read immutable prior D1 row;
    reproduce exact sealed public predecessor and reverse/reapply A10 20 SHA
    cells. A stale/foreign provider is never treated as a historic anchor."""
    proof=contract.parse(proof_raw);prior=i['prior'];v=prior['runtime_version']
    require(i['latest']()==target_version and i['active']() in (v,target_version),'A11 recovery provider ownership differs')
    for version,m in ((v,prior['runtime_module_sha256']),(target_version,cap[tx.A11_SCOPE]['target_runtime_module_sha256'])):
        a.verify_provider_worker_module(i['details'](version),version,m);i['verify_config'](version)
    old_row=a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],prior['target_sha'])
    identity=prior_identity(i,old_row)
    a.recipient_verified_pointer(old_row,{'revision':prior['target_sha'],**identity,'snapshot_sha256':prior['runtime_snapshot_sha256'],'document_count':anchor_count(i)},old_row['canonical_json'],old_row['slalom_json'])
    invariants=public_invariants(cap,proof_raw)
    old_slalom=replay_prior_slalom(i,old_row,invariants,proof['prior_public_sha256']['slalom'])
    prior_bodies={**invariants,'canonical':old_row['canonical_json'].encode(),'slalom':old_slalom,
        'release':tx.encode({'version':v,'runtime_revision':prior['target_sha'],'runtime_snapshot_sha256':prior['runtime_snapshot_sha256'],'scope':'d1-authoritative'})}
    require({k:sha(b) for k,b in prior_bodies.items()}==proof['prior_public_sha256'],'A11 reconstructed historical public predecessor differs')
    # These are hash-proven reconstructed historical values, NOT responses
    # attributed falsely to the current (possibly partially switched) Worker.
    old_projection={h:{k:(b,v) for k,b in prior_bodies.items()} for h in sync.HOSTS}
    fixed={k:old_row[k] for k in ('revision','snapshot_sha256','canonical_json','slalom_json','document_count')}
    c=rebind(i,provider_active=v,provider_module_sha256=prior['runtime_module_sha256'],d1_row=fixed,public=old_projection)
    c['target_runtime_module_sha256']=cap[tx.A11_SCOPE]['target_runtime_module_sha256']
    old=a.editorial_payload.immutable_overlay_from_verified_receipt(prior,v,c['prior_module_sha256'],a.git_file)
    serving=i['active']()
    def invariant_read(host,path):body,headers=a.read_public(host,path,serving);return body,headers.get('X-CannaInsider-Version')
    descriptor,new=a.a11_verified_target_overlay(cap[tx.A11_SCOPE]['web_assets'],prior,i['rr'],catalog_read=invariant_read,
        a11_recovery_version=serving)
    tx.a11_approved_activation_scope(contract,raw,auth_raw,context=c,proof_raw=proof_raw,prior_overlay=old,target_overlay=new,target_overlay_descriptor=descriptor)
    verified_git_target(i,c);i['guard']()
    require(i['active']()==serving and i['latest']()==target_version,'A11 provider moved during reconstruction')
    return c,old,descriptor,new,old_row

def durable(i,run,attempt):
    return (a.trusted_attempt(run,attempt,i['auth']),sync.trusted_artifact(run,
            f'cannainsider-activation-context-{run}-{attempt}','activation-context.json'))

def verify_original_attempt(i,cap,raw,proof_raw,*,origin_run,origin_attempt):
    env=i['env'];producer=sync.api(f'actions/runs/{origin_run}/attempts/{origin_attempt}')
    require(producer.get('path')==WORKFLOW and producer.get('head_branch')=='main' and producer.get('head_sha')==i['auth']
        and producer.get('event')=='workflow_dispatch' and producer.get('repository',{}).get('full_name')==REPO
        and producer.get('head_repository',{}).get('full_name')==REPO and producer.get('run_attempt')==origin_attempt
        and producer.get('status')=='completed' and producer.get('conclusion') in ('success','failure','cancelled','timed_out')
        and (origin_run,origin_attempt)!=(positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')),
        'A11 original attempt is not trusted terminal exact-main manual publication')
    jobs=sync.api(f'actions/runs/{origin_run}/attempts/{origin_attempt}/jobs?per_page=100')
    selected=[j for j in jobs['jobs'] if j['name']=='a11-protected-apply']
    require(jobs['total_count']==len(jobs['jobs']) and len(selected)==1 and selected[0]['conclusion'] in ('success','failure','cancelled','timed_out'),
        'A11 original protected production job missing')
    return selected[0]

def recover_prepare(i,cap,raw,auth_raw,proof_raw):
    env=i['env'];r,n=positive(env,'ORIGINAL_RUN'),positive(env,'ORIGINAL_ATTEMPT')
    job=verify_original_attempt(i,cap,raw,proof_raw,origin_run=r,origin_attempt=n)
    inventory=sync.api(f'actions/runs/{r}/artifacts?per_page=100')
    require(inventory.get('total_count')==len(inventory['artifacts'])<=100,'A11 incomplete original artifact enumeration')
    names={x['name'] for x in inventory['artifacts'] if not x.get('expired')}
    expected={f'cannainsider-activation-attempt-{r}-{n}',f'cannainsider-activation-context-{r}-{n}'}
    if expected<=names:
        ar,sr=durable(i,r,n);attempt=contract.validate_attempt(contract.parse(ar));v=attempt['new_version']
        c,old,descriptor,new,prior_row=rederive(i,cap,raw,auth_raw,proof_raw,target_version=v)
        tx.verify_a11_durable_state(contract,cap,raw,c,proof_raw,authorization=i['auth'],revision=attempt['target_sha'],
            config_raw=i['cfg_path'].read_bytes(),target_version=v,target_module=c['target_runtime_module_sha256'],
            run_id=r,run_attempt=n,read_durable=lambda:(ar,sr))
        origin={'kind':'exact_durable_attempt','run':r,'attempt':n,'attempt_sha256':sha(ar),'state_sha256':sha(sr)}
    else:
        # Lost ACK/durable artifact gap: never upload a replacement. A unique
        # exact pre-upload intent + immediate inactive provider successor and
        # authenticated original step window are mandatory for adoption.
        require(not expected&names,'A11 partial durable artifact pair; hold for independent review')
        pre=sync.trusted_artifact(r,f'a11-upload-intent-{r}-{n}','a11-upload-intent.json')
        require(i['active']()==i['prior']['runtime_version'] and i['latest']()!=i['active'](),'A11 no exact inactive orphan to adopt')
        v=i['latest']()
        c,old,descriptor,new,prior_row=rederive(i,cap,raw,auth_raw,proof_raw,target_version=v)
        require(pre==tx.encode(intent_record({**i,'env':{**env,'GITHUB_RUN_ID':str(r),'GITHUB_RUN_ATTEMPT':str(n)}},cap,raw,c,verified_git_target(i,c)))+b'\n',
                'A11 original pre-upload intent differs')
        steps=[st for st in job['steps'] if st['name']=='Prepare exact A11 inactive Worker']
        require(len(steps)==1 and steps[0].get('started_at') and steps[0].get('completed_at'),'A11 original exact upload step window missing')
        # Rebuild exact review target, compare every module byte and provider
        # resource/config/tag, and prove no target D1 row was staged.
        bundle=a.build_original_worker(ROOT,i['args'].wrangler,i['cfg'],c['target_manifest'],c['base_code_commit'],cap['source_sha'],editorial_module=new)
        require(sha(bundle)==c['target_runtime_module_sha256'],'A11 orphan target rebuilt module differs')
        def metadata(w):return json.loads(a.cli(['node',i['args'].wrangler,'versions','view',w,'--json','--name',a.WORKER],cwd=ROOT,env=os.environ.copy()))
        require(i['fixed_query'](a.RECIPIENT_D1_READ)[0]['snapshot_sha256']==c['prior_snapshot_sha256']
            and a.recipient_read_d1_release(i['account'],i['d1_token'],i['db'],verified_git_target(i,c),allow_missing=True) is None,
            'A11 orphan unexpectedly staged or pointer moved')
        v2=a.verify_orphan_candidate(c['prior_worker_version'],i['active'],i['latest'],metadata,i['details'],i['configuration'],i['cfg'],i['bindings'],
            bundle,a.version_tag(c['target_manifest']),i['guard'],(steps[0]['started_at'],steps[0]['completed_at']))
        require(v==v2,'A11 orphan changed during verification')
        origin={'kind':'exact_verified_orphan','run':r,'attempt':n,'intent_sha256':sha(pre),'target_module_sha256':sha(bundle)}
    revision=verified_git_target(i,c);run,no=positive(env,'GITHUB_RUN_ID'),positive(env,'GITHUB_RUN_ATTEMPT')
    ar,sr=tx.make_a11_prepared_state(contract,cap,raw,c,proof_raw,authorization=i['auth'],revision=revision,
        config_raw=i['cfg_path'].read_bytes(),target_version=v,target_module=c['target_runtime_module_sha256'],run_id=run,run_attempt=no)
    dest=Path(env['RUNNER_TEMP'])/'a11-attempt';dest.mkdir(mode=0o700,exist_ok=False)
    for name,b in (('activation-attempt.json',ar),('activation-context.json',sr),('recovery-origin.json',tx.encode(origin)+b'\n')):
        a.recipient_persist_once(dest/name,b)
    print(json.dumps({'status':'a11_recovery_attempt_reconstructed','target_sha':revision,'version':v,'uploads':0}))
def commit(i,cap,raw,auth_raw,proof_raw,*,recovering=False):
    env=i['env'];auth=i['auth'];run=positive(env,'GITHUB_RUN_ID');attempt_no=positive(env,'GITHUB_RUN_ATTEMPT')
    dest=Path(env['RUNNER_TEMP'])/'a11-attempt';dest.mkdir(mode=0o700,exist_ok=True)
    def read_durable():return durable(i,run,attempt_no)
    attempt_raw,state=read_durable();attempt=contract.validate_attempt(contract.parse(attempt_raw));revision=attempt['target_sha'];version=attempt['new_version']
    c,old,descriptor,new,old_row=rederive(i,cap,raw,auth_raw,proof_raw,target_version=version)
    tx.verify_a11_durable_state(contract,cap,raw,c,proof_raw,authorization=auth,revision=revision,
        config_raw=i['cfg_path'].read_bytes(),target_version=version,target_module=c['target_runtime_module_sha256'],run_id=run,run_attempt=attempt_no,read_durable=read_durable)
    origin=None
    if recovering:
        r,n=positive(env,'ORIGINAL_RUN'),positive(env,'ORIGINAL_ATTEMPT')
        verify_original_attempt(i,cap,raw,proof_raw,origin_run=r,origin_attempt=n)
        origin=contract.parse(sync.trusted_artifact(run,f'a11-recovery-origin-{run}-{attempt_no}','recovery-origin.json'))
        require(origin['run']==r and origin['attempt']==n,'A11 durable recovery origin differs')
        if origin['kind']=='exact_durable_attempt':
            ar,sr=durable(i,r,n)
            require(origin=={'kind':'exact_durable_attempt','run':r,'attempt':n,'attempt_sha256':sha(ar),'state_sha256':sha(sr)},
                    'A11 original durable artifact pair changed')
            tx.verify_a11_durable_state(contract,cap,raw,c,proof_raw,authorization=auth,revision=revision,
                config_raw=i['cfg_path'].read_bytes(),target_version=version,target_module=c['target_runtime_module_sha256'],run_id=r,run_attempt=n,read_durable=lambda:(ar,sr))
        else:
            pre=sync.trusted_artifact(r,f'a11-upload-intent-{r}-{n}','a11-upload-intent.json')
            require(origin=={'kind':'exact_verified_orphan','run':r,'attempt':n,'intent_sha256':sha(pre),'target_module_sha256':c['target_runtime_module_sha256']},
                    'A11 original orphan adoption evidence differs')
    def guard():i['guard']();sync.direct_guard(auth,revision)
    guard();require(i['latest']()==version and i['active']() in (c['prior_worker_version'],version),'A11 prepared Worker ownership lost')
    verified_git_target(i,c)
    account,db,token=i['account'],i['db'],i['d1_token']
    prior_binding=prior_identity(i,old_row)
    target_row=a.recipient_read_d1_release(account,token,db,revision,allow_missing=True)
    pointer_fields=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
    def pointer():
        rows=i['query']('SELECT '+','.join('r.'+k for k in pointer_fields)+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1')
        require(len(rows)==1 and set(rows[0])==set(pointer_fields),'A11 active pointer missing');return rows[0]
    # A missing immutable target row proves authority was never switched,
    # so resuming the existing exact upload is safe. A previously staged
    # row with restored prior pointer may be a deliberate rollback; only
    # explicit prepared-resume approval can restart that known state.
    resume_authorized=recovering and (target_row is None or env.get('RECIPIENT_RESUME_PREPARED')=='true')
    if target_row is None:
        require(i['active']()==c['prior_worker_version'] and pointer()['revision']==c['prior_revision'],'A11 cannot stage after authority moved')
        sql,snapshot=a.stage_a11_reviewed_snapshot(capsule_raw=raw,authorization_raw=auth_raw,proof_raw=proof_raw,context=c,prior_overlay=old,target_overlay=new,target_overlay_descriptor=descriptor,authorization=auth,revision=revision,guard=guard)
        p=dest/'stage.sql';a.recipient_persist_once(p,sql.encode())
        try:
            config_d1=HERE/'wrangler.d1.json'
            require(a.load(config_d1)['d1_databases']==i['cfg']['d1_databases'],'A11 D1 stage database differs')
            result=subprocess.run(['node',str(i['args'].wrangler),'d1','execute','DB','--remote','--config',str(config_d1),'--yes','--file',str(p)],cwd=ROOT,env={**env,'CLOUDFLARE_API_TOKEN':token},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
            require(result.returncode==0,'A11 immutable stage failed')
        finally:p.unlink(missing_ok=True)
        target_row=a.recipient_read_d1_release(account,token,db,revision)
    def deploy(v):
        require(v in (c['prior_worker_version'],version),'A11 deployment outside exact attempt')
        a.cli(['node',i['args'].wrangler,'versions','deploy',v+'@100','--yes','--name',a.WORKER],cwd=ROOT,env=env.copy())
    def observe(v):
        peer=c['prior_worker_version'] if v==version else version
        expected_revision=revision if v==version else c['prior_revision']
        expected_descriptor=descriptor if v==version else i['prior']['editorial_overlay']
        def retry_guard():
            guard();require(i['active']()==v and i['latest']()==version and pointer()['revision']==expected_revision,'A11 propagation ownership moved')
        def check():
            observed=read_hosts(v,peer)
            a.editorial_readback(a.editorial_target_probes(expected_descriptor),v,expected_descriptor,
                read=lambda h,p,w:a.read_public(h,p,w,recipient_peer=peer),scroll_peer=peer)
            return observed
        return a.recipient_wait_for_propagation(check,retry_guard)
    already=i['active']()==version and pointer()['revision']==revision
    result=a.commit_a11_reviewed_prepared(capsule_raw=raw,authorization_raw=auth_raw,proof_raw=proof_raw,context=c,prior_overlay=old,target_overlay=new,target_overlay_descriptor=descriptor,target_version=version,
      verified_target_module=c['target_runtime_module_sha256'],prior_record=old_row,target_record=target_row,prior_identity=prior_binding,target_revision=revision,authorization=auth,config_raw=i['cfg_path'].read_bytes(),run_id=run,run_attempt=attempt_no,read_durable=read_durable,
      active=i['active'],latest=i['latest'],pointer=pointer,query=i['query'],deploy=deploy,details=i['details'],guard=guard,readback=observe,recovering=recovering,resume_prepared=resume_authorized)
    require(result is not None,'A11 exact rollback/predecessor verified; no successor receipt')
    require(result['status']=='a11_exact_live_readback_verified','A11 readback was not successful')
    proof=contract.parse(proof_raw)
    receipt={'status':'live_readback_verified','mode':tx.A11_SCOPE,'runtime_version':version,'runtime_revision':revision,
      'runtime_module_sha256':c['target_runtime_module_sha256'],'runtime_snapshot_sha256':c['target_snapshot_sha256'],'registry_sha256':sha(c['prior_public']['registry']),
      'canonical_sha256':c['target_public_canonical_sha256'],'slalom_sha256':tx.A11_EXPECTED_PUBLIC_SLALOM_SHA,'authorization_sha':auth,'source_sha':cap['source_sha'],'capsule_sha256':sha(raw),
      'baseline_sha':c['prior_revision'],'target_sha':revision,'manifest_sha256':c['target_manifest_sha256'],'code_commit':c['base_code_commit'],'editorial_overlay':descriptor,
      'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'changed_metadata_records':64,'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,'idempotent_noop':already,
      'protected_review_run':proof['run_id'],'protected_review_sha256':sha(proof_raw),**({'recovery_origin':origin} if origin else {}),'hosts':[{'host':h,'registry_count':c['document_count'],'verified_documents':0} for h in sync.HOSTS]}
    final=Path(env['RUNNER_TEMP'])/'final';final.mkdir(mode=0o700,exist_ok=False);stage=Path(env['RUNNER_TEMP'])/'staged';stage.mkdir(mode=0o700,exist_ok=False)
    a.recipient_persist_once(final/'receipt.json',tx.encode(receipt)+b'\n');a.recipient_persist_once(stage/'legacy-public-mirror.json',c['target_manifest'])
    print(json.dumps({'status':receipt['status'],'target_sha':revision,'idempotent_noop':already}))


def verified_prerequisite_gate(run_id,attempt_no,auth,jobs,name):
    """Same-run rerun may omit already-successful prerequisite jobs. Reuse
    only a success from an exact earlier attempt of this same run/head; a
    current listed failure/skip is never replaced by an older green result."""
    current=[j for j in jobs if j['name']==name]
    if current:return len(current)==1 and current[0]['conclusion']=='success'
    for n in range(attempt_no-1,0,-1):
        previous=sync.api(f'actions/runs/{run_id}/attempts/{n}')
        require(previous.get('head_sha')==auth and previous.get('path')==WORKFLOW and previous.get('event')=='workflow_dispatch'
            and previous.get('status')=='completed' and previous.get('repository',{}).get('full_name')==REPO
            and previous.get('head_repository',{}).get('full_name')==REPO,'A11 earlier prerequisite producer differs')
        result=sync.api(f'actions/runs/{run_id}/attempts/{n}/jobs?per_page=100')
        require(result['total_count']==len(result['jobs'])<=100,'A11 earlier prerequisite enumeration differs')
        found=[j for j in result['jobs'] if j['name']==name]
        if found:return len(found)==1 and found[0]['conclusion']=='success'
    return False

def resolve_completed_apply_attempt(run_id,attempt_no,auth,jobs):
    """Final-only retry can reuse the same run's successful protected apply,
    never a foreign or failed earlier transaction/receipt."""
    for n in range(attempt_no,0,-1):
        if n==attempt_no:items=jobs
        else:
            previous=sync.api(f'actions/runs/{run_id}/attempts/{n}')
            require(previous.get('head_sha')==auth and previous.get('path')==WORKFLOW and previous.get('event')=='workflow_dispatch'
                and previous.get('status')=='completed' and previous.get('repository',{}).get('full_name')==REPO
                and previous.get('head_repository',{}).get('full_name')==REPO,'A11 earlier apply producer differs')
            result=sync.api(f'actions/runs/{run_id}/attempts/{n}/jobs?per_page=100')
            require(result['total_count']==len(result['jobs'])<=100,'A11 earlier apply enumeration differs');items=result['jobs']
        selected=[j for j in items if j['name']=='a11-protected-apply']
        if selected:
            require(len(selected)==1 and selected[0]['conclusion']=='success','A11 exact protected apply did not succeed')
            return n,selected[0]
    raise ValueError('A11 no successful protected apply attempt in this exact run')

def verify_final_attempt_state(cap,raw,receipt,manifest,config_raw,proof_raw,attempt_raw,state_raw,run_id,apply_attempt):
    """Independently verify *all* fields and canonical trusted attempt bytes.
    No live provider credentials or raw D1 are needed in final-readback."""
    scope=cap[tx.A11_SCOPE]
    require(receipt.get('status')=='live_readback_verified' and receipt.get('mode')==tx.A11_SCOPE
        and receipt.get('baseline_sha')==cap['prior_release_sha'] and receipt.get('runtime_revision')==receipt.get('target_sha')
        and receipt.get('authorization_sha') and receipt.get('runtime_version')!=cap['prior_worker_version']
        and [h.get('host') for h in receipt.get('hosts',[])]==list(sync.HOSTS)
        and all(h.get('registry_count')==(498 if scope['prior_snapshot_sha256']==tx.A11_504_A10_SNAPSHOT else 492) for h in receipt['hosts']),'A11 final receipt status/scope differs')
    expected=contract.make_attempt(cap,receipt['target_sha'],receipt['authorization_sha'],raw,manifest,config_raw,receipt['runtime_version'])
    contract.verify_durable_attempt(attempt_raw,expected)
    state=contract.parse(state_raw)
    expected_state={'status':'a11_inactive_prepared','mode':tx.A11_SCOPE,'run_id':run_id,'run_attempt':apply_attempt,
        'attempt_sha256':sha(attempt_raw),'protected_review_sha256':sha(proof_raw),'source_ledger_sha256':scope['review_ledger_sha256'],
        'prior_receipt_run':scope['prior_receipt_run'],'prior_receipt_sha256':scope['prior_receipt_sha256'],
        'prior_snapshot_sha256':scope['prior_snapshot_sha256'],'target_snapshot_sha256':scope['target_snapshot_sha256'],
        'prior_manifest_sha256':scope['prior_manifest_sha256'],'target_manifest_sha256':scope['target_manifest_sha256'],
        'prior_runtime_module_sha256':scope['prior_module_sha256'],'target_runtime_module_sha256':scope['target_runtime_module_sha256'],
        'prior_builder_sha':scope['prior_builder_sha'],'target_builder_sha':scope['target_builder_sha'],'base_code_commit':scope['base_code_commit'],
        'prior_overlay_sha256':scope['prior_overlay_sha256'],'target_overlay_sha256':scope['target_overlay_sha256'],
        'target_overlay_descriptor_sha256':scope['target_overlay_descriptor_sha256'],'target_overlay_source_sha':scope['web_assets']['source_sha'],
        'target_overlay_audit_run':scope['web_assets']['audit_run'],'target_overlay_artifact_sha256':scope['web_assets']['artifact_sha256']}
    require(state==expected_state and state_raw==tx.encode(expected_state)+b'\n','A11 final exact durable context or attempt hash differs')
    return expected,state

def verify_persisted_receipt(run_id,receipt,manifest,*,same_run_final=False):
    """Existing receipt_for consumer; authenticate successful apply, review,
    exact immutable attempt and Git alias delta without provider writes."""
    auth=receipt['authorization_sha'];raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth)
    cap=contract.verify_a11_capsule(raw,auth_raw);scope=cap[tx.A11_SCOPE]
    if same_run_final:
        env=os.environ
        require(env_check(env,'final')==auth and positive(env,'GITHUB_RUN_ID')==run_id,
                'A11 same-run final readback requires exact protected job')
        run=sync.api('actions/runs/'+str(run_id))
        require(run.get('path')==WORKFLOW and run.get('head_branch')=='main' and run.get('repository',{}).get('full_name')==REPO
                and run.get('head_repository',{}).get('full_name')==REPO and run.get('run_attempt')==positive(env,'GITHUB_RUN_ATTEMPT')
                and run.get('status')=='in_progress','A11 final-readback run identity differs')
    else:
        run=sync.run_checked(run_id,WORKFLOW)
    require(run.get('head_sha')==auth and run.get('event')=='workflow_dispatch','A11 receipt producer differs')
    attempt_no=run['run_attempt'];jobs=sync.api(f'actions/runs/{run_id}/attempts/{attempt_no}/jobs?per_page=100')
    require(jobs['total_count']==len(jobs['jobs'])<=100,'A11 final job enumeration differs')
    apply_attempt,selected=resolve_completed_apply_attempt(run_id,attempt_no,auth,jobs['jobs'])
    require(all(verified_prerequisite_gate(run_id,attempt_no,auth,jobs['jobs'],name) for name in ('verify-contract','verify-release','create-public-revision')),
        'A11 protected apply/verification/revision gates were not successful')
    if not same_run_final:
        require(any(j['name']=='final-readback' and j['conclusion']=='success' for j in jobs['jobs']),'A11 independent final-readback was not successful')
    expected_steps=(('Reconstruct exact A11 original attempt or verified inactive orphan (read only)',
                      'Resume or reconcile exact A11 owned D1 CAS and Worker without upload')
                    if 'recovery_origin' in receipt else
                    ('Seal exact A11 inactive upload intent (read only)','Prepare exact A11 inactive Worker',
                     'Stage and activate exact A11 D1 CAS and Worker with rollback'))
    require(all(any(st['name']==name and st['conclusion']=='success' for st in selected['steps']) for name in expected_steps),
            'A11 receipt protected prepare/switch steps differ')
    if 'recovery_origin' in receipt:
        origin=contract.parse(sync.trusted_artifact(run_id,f'a11-recovery-origin-{run_id}-{apply_attempt}','recovery-origin.json'))
        require(origin==receipt['recovery_origin'] and type(origin['run']) is int and origin['run']>0 and type(origin['attempt']) is int and origin['attempt']>0,
                'A11 authenticated recovery provenance differs')
        original=sync.api(f'actions/runs/{origin["run"]}/attempts/{origin["attempt"]}')
        require(original.get('head_sha')==auth and original.get('path')==WORKFLOW and original.get('event')=='workflow_dispatch'
            and original.get('status')=='completed' and original.get('repository',{}).get('full_name')==REPO
            and original.get('head_repository',{}).get('full_name')==REPO,'A11 original recovery source differs')
        if origin['kind']=='exact_durable_attempt':
            ar=a.trusted_attempt(origin['run'],origin['attempt'],auth)
            sr=sync.trusted_artifact(origin['run'],f'cannainsider-activation-context-{origin["run"]}-{origin["attempt"]}','activation-context.json')
            old=contract.validate_attempt(contract.parse(ar))
            require(sha(ar)==origin['attempt_sha256'] and sha(sr)==origin['state_sha256'] and old['target_sha']==receipt['target_sha']
                and old['new_version']==receipt['runtime_version'] and old['capsule_sha256']==sha(raw),'A11 original durable receipt identity differs')
        else:
            pre=sync.trusted_artifact(origin['run'],f'a11-upload-intent-{origin["run"]}-{origin["attempt"]}','a11-upload-intent.json')
            intent=contract.parse(pre)
            require(origin['kind']=='exact_verified_orphan' and origin['intent_sha256']==sha(pre)
                and origin['target_module_sha256']==scope['target_runtime_module_sha256']
                and intent['target_sha']==receipt['target_sha'] and intent['capsule_sha256']==sha(raw) and intent['authorization_sha']==auth,
                'A11 original orphan intent receipt identity differs')
    attempt_raw=a.trusted_attempt(run_id,apply_attempt,auth)
    state_raw=sync.trusted_artifact(run_id,f'cannainsider-activation-context-{run_id}-{apply_attempt}','activation-context.json')
    review_run=scope['protected_review_run'];review=sync.run_checked(review_run,WORKFLOW)
    require(review.get('event')=='workflow_dispatch' and review.get('head_sha')==cap['source_sha'],'A11 receipt protected source differs')
    review_attempt=review['run_attempt'];proof_raw=sync.trusted_artifact(review_run,f'a11-protected-proof-{review_run}-{review_attempt}','proof.json');proof=contract.parse(proof_raw)
    attempt,state=verify_final_attempt_state(cap,raw,receipt,manifest,sync.raw('cannainsider3/wrangler.production.json',auth),proof_raw,
        attempt_raw,state_raw,run_id,apply_attempt)
    require(raw==sync.trusted_artifact(review_run,f'a11-capsule-candidate-{review_run}-{review_attempt}','capsule-candidate.json')
        and sha(proof_raw)==scope['protected_review_sha256']==receipt['protected_review_sha256']==state['protected_review_sha256']
        and state['status']=='a11_inactive_prepared' and state['target_runtime_module_sha256']==scope['target_runtime_module_sha256']
        and receipt['runtime_version']==attempt['new_version'] and receipt['runtime_revision']==receipt['target_sha']==attempt['target_sha']==sync.direct_revision(auth)
        and receipt['runtime_module_sha256']==scope['target_runtime_module_sha256'] and receipt['runtime_snapshot_sha256']==scope['target_snapshot_sha256']
        and receipt['canonical_sha256']==proof['target_public_canonical_sha256'] and receipt['registry_sha256']==proof['prior_public_sha256']['registry']
        and receipt['slalom_sha256']==scope['target_public_slalom_sha256'] and sha(manifest)==scope['target_manifest_sha256']==receipt['manifest_sha256']==attempt['manifest_sha256']
        and receipt['capsule_sha256']==sha(raw)==attempt['capsule_sha256'] and receipt['source_sha']==cap['source_sha']==attempt['source_sha']
        and receipt['changed_metadata_records']==64 and all(receipt[k]==0 for k in ('changed_documents','downloaded_pdfs','r2_writes','pdf_writes'))
        and sha(tx.encode(receipt['editorial_overlay']))==scope['target_overlay_descriptor_sha256'],
        'A11 receipt differs from exact reviewed transaction')
    return proof if same_run_final else True

def verify_final_hosts(receipt,proof,observed):
    before=proof['prior_public_sha256'];expected={'release':sha(tx.encode({'version':receipt['runtime_version'],
        'runtime_revision':receipt['target_sha'],'runtime_snapshot_sha256':receipt['runtime_snapshot_sha256'],'scope':'d1-authoritative'})),
        'registry':receipt['registry_sha256'],'canonical':receipt['canonical_sha256'],'slalom':receipt['slalom_sha256'],
        'institutions':before['institutions']}
    require(set(observed)==set(sync.HOSTS) and observed[sync.HOSTS[0]]==observed[sync.HOSTS[1]],
            'A11 final domain results differ')
    for host in sync.HOSTS:
        values=observed[host]
        require(set(values)==set(expected) and all(sha(body)==expected[k] and version==receipt['runtime_version']
                for k,(body,version) in values.items()),'A11 final exact public hashes/version differ: '+host)
    return True

def final_readback(env):
    auth=env_check(env,'final');run=positive(env,'GITHUB_RUN_ID');target=env.get('PUBLIC_SHA','')
    require(sync.COMMIT.fullmatch(target),'A11 final revision identity missing');sync.direct_guard(auth,target)
    receipt=contract.parse(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'))
    manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    require(receipt['authorization_sha']==auth and receipt['target_sha']==target and receipt['mode']==tx.A11_SCOPE,'A11 same-run receipt detached')
    proof=verify_persisted_receipt(run,receipt,manifest,same_run_final=True)
    require(proof['prior_receipt_run']==positive(env,'PRIOR_RECEIPT_RUN') and proof['prior_receipt_sha256']==env.get('A11_RECEIPT_SHA'),
            'A11 final proof exact prior receipt differs')
    # No provider credential or mutation. Only five exact public endpoints
    # per host; the earlier protected switch already checked editorial bytes.
    verify_final_hosts(receipt,proof,read_hosts(receipt['runtime_version']))
    sync.direct_guard(auth,target)
    print(json.dumps({'status':'live_readback_verified','mode':tx.A11_SCOPE,'target_sha':target,'host_hashes':10,'document_count':proof['document_count']}))

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',required=True,choices=tuple(PHASE_JOB))
    phase=parser.parse_args().phase;os.umask(0o077)
    if phase=='final':return final_readback(os.environ)
    i=inputs(os.environ,phase)
    if phase=='review':return review(i)
    cap,raw,auth_raw,proof_raw=protected_owner(i)
    if phase in ('git-plan','git'):
        print(json.dumps(git_phase(i,cap,raw,proof_raw,create=phase=='git')));return
    if phase in ('commit','recover'):
        return commit(i,cap,raw,auth_raw,proof_raw,recovering=phase=='recover')
    return {'intent':intent,'prepare':prepare,'recover-prepare':recover_prepare}[phase](i,cap,raw,auth_raw,proof_raw)
if __name__=='__main__':main()
