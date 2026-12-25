"""One exact HTML19 typed transaction in the existing serialized Publisher.
Only protected review may capture; only separately authorized apply may CAS.
No Worker/R2/PDF callbacks, no alternative Publisher.
"""
import argparse,concurrent.futures,datetime,importlib.util,json,os,re,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_capsule as capsule_contract
import publisher_html_metadata as h
REPO='dusandvorak-byte/ai-advocate-evidence-lab'
WORKFLOW='.github/workflows/cannainsider-publish.yml'
LEDGER_PATH='.release/cannainsider-source/html19-review-ledger.json'
EVIDENCE_PATH='.release/cannainsider-source/html19-public-observations.json'
PATHS={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
PROOF_PREFIX='html19-protected-proof-'
CAPSULE_PREFIX='html19-capsule-candidate-'
req=h.req;sha=h.sha;enc=h.enc;load=h.load

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

def positive(env,key):
    value=env.get(key,'');req(isinstance(value,str) and re.fullmatch(r'[1-9][0-9]*',value or ''),'HTML19 missing exact run identity')
    return int(value)

def check_env(env,phase):
    job={'review':'a11-protected-review','verify':'verify-release','git':'create-public-revision','apply':'production','final':'final-readback'}[phase]
    kind=h.REVIEW_MODE if phase=='review' else h.MODE
    req(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')=='refs/heads/main'
        and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==job and env.get('PUBLISH_OPERATION')==kind
        and h.COMMIT.fullmatch(env.get('AUTH_SHA','')) and env.get('AUTH_SHA')==env.get('GITHUB_SHA'),'HTML19 protected exact-main dispatch required')
    req(env.get('PRIOR_RECEIPT_RUN')==str(h.PRIOR_RUN) and env.get('A11_RECEIPT_SHA')==h.PRIOR_RECEIPT_SHA,'HTML19 exact prior #523 receipt required')
    req((phase=='review' and env.get('RECIPIENT_DRY_RUN')=='true' and env.get('RECIPIENT_APPLY')=='false')
       or (phase!='review' and env.get('RECIPIENT_APPLY')=='true' and env.get('RECIPIENT_DRY_RUN')=='false'),'HTML19 exclusive review/apply required')
    req(not env.get('HTML19_OTHER_INPUTS') and env.get('HTML19_OTHER_FLAGS')!='true' and env.get('RECIPIENT_RESUME_PREPARED')!='true','HTML19 unrelated workflow inputs prohibited')
    if phase in ('verify','git','final'):
        req(not any(env.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),'HTML19 Git-only phase must not inherit provider credentials')
    positive(env,'GITHUB_RUN_ID');positive(env,'GITHUB_RUN_ATTEMPT')
    return env['AUTH_SHA']

def exact_source(sync,shared,source):
    parent=sync.api('git/commits/'+source)['parents'];req(len(parent)==1,'HTML19 isolated source required')
    tree=shared.exact_commit_delta(sync,parent[0]['sha'],source,(LEDGER_PATH,EVIDENCE_PATH))
    ledger=sync.git_blob(LEDGER_PATH,tree);evidence=sync.git_blob(EVIDENCE_PATH,tree);l=h.read_ledger(ledger)
    req(sha(evidence)==l['protected_readback_sha256'],'HTML19 source evidence differs')
    return ledger,evidence

def prior_receipt(sync):
    # Existing verified receipt_for transitively checks A11 prior protected run
    # and actual production artifact lineage. Do not select by version alone.
    checked=sync.receipt_for(h.PRIOR_RUN)
    raw=sync.trusted_artifact(h.PRIOR_RUN,'cannainsider-production-receipt','receipt.json')
    manifest=sync.trusted_artifact(h.PRIOR_RUN,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    req(h.verify_prior_receipt(raw,manifest)==checked,'HTML19 prior receipt differs from authenticated producer')
    return raw,manifest

def retrieve_review(sync,cap):
    scope=cap.get(h.KIND,{});run_id=scope.get('protected_review_run');attempt=scope.get('protected_review_attempt')
    req(type(run_id) is int and run_id>0 and type(attempt) is int and attempt>0,'HTML19 invalid review producer')
    run=sync.run_checked(run_id,WORKFLOW)
    req(run.get('id')==run_id and run.get('head_sha')==cap['source_sha'] and run.get('run_attempt')==attempt and run.get('event')=='workflow_dispatch','HTML19 review producer differs')
    data=sync.api(f'actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100');jobs={j['name']:j for j in data['jobs']}
    req(data.get('total_count')==len(jobs)==len(data['jobs']) and jobs.get('verify-contract',{}).get('conclusion')=='success'
        and jobs.get('a11-protected-review',{}).get('conclusion')=='success'
        and all(jobs.get(k,{}).get('conclusion')=='skipped' for k in ('verify-release','create-public-revision','production','a11-protected-apply','final-readback'))
        and any(s['name']=='Exact HTML19 protected read-only review' and s['conclusion']=='success' for s in jobs['a11-protected-review']['steps']),
        'HTML19 review did not execute only read-only phase')
    raw=sync.trusted_artifact(run_id,PROOF_PREFIX+str(run_id)+'-'+str(attempt),'proof.json')
    req(sha(raw)==scope['protected_review_sha256'],'HTML19 protected proof digest differs')
    candidate=sync.trusted_artifact(run_id,CAPSULE_PREFIX+str(run_id)+'-'+str(attempt),'capsule-candidate.json')
    req(load(candidate)==h.capsule_candidate(raw)==cap,'HTML19 candidate differs from protected producer')
    return raw

def authorized(sync,shared,auth,*,current=True):
    if current:req(sync.branch('main')==auth,'HTML19 owner authorization main moved')
    raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth)
    cap=load(raw);h.exact(cap,h.CAP_FIELDS,'HTML19 exclusive capsule fields differ')
    source=cap['source_sha'];req(h.COMMIT.fullmatch(source or ''),'HTML19 invalid source')
    shared.exact_commit_delta(sync,source,auth,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    ledger,evidence=exact_source(sync,shared,source);proof=retrieve_review(sync,cap)
    req(sync.raw(LEDGER_PATH,auth)==ledger and sync.raw(EVIDENCE_PATH,auth)==evidence,'HTML19 exact source changed after review')
    cap=capsule_contract.verify_html19_capsule(raw,auth_raw,reviewed_ledger_raw=ledger,protected_review_raw=proof)
    return cap,raw,ledger,evidence,proof

def verify_git_revision(sync,auth,target):
    req(h.COMMIT.fullmatch(target or '') and target!=h.PRIOR_REV and sync.direct_revision(auth)==target,'HTML19 exact immutable ref differs')
    c=sync.api('git/commits/'+target);p=sync.api('git/commits/'+h.PRIOR_REV)
    req(c.get('sha')==target and [x['sha'] for x in c['parents']]==[h.PRIOR_REV]
       and c['tree']['sha']==p['tree']['sha'] and c['message']=='CannaInsider exact public capsule '+auth,'HTML19 target same-tree lineage differs')

def artifact(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(data)

def public_readback(a,ledger_raw):
    ledger=h.read_ledger(ledger_raw);public={k:{} for k in h.HOSTS};observed=[]
    jobs=[(host,k,path) for host in h.HOSTS for k,path in PATHS.items()]+[(host,None,'/'+x['after_public_html']) for host in h.HOSTS for x in ledger['rows']]
    def get(job):
        host,key,path=job
        body,headers=a.read_public('https://'+host,path,h.PRIOR_WORKER)
        req(headers.get('X-CannaInsider-Version')==h.PRIOR_WORKER,'HTML19 public readback Worker differs')
        if key is not None:
            req(len(body)<=8*1024*1024,'HTML19 public JSON too large');load(body)
            return host,key,body
        mime=headers.get('Content-Type','').split(';')[0].strip().lower()
        req(0<len(body)<=512*1024 and mime=='text/html','HTML19 historical HTML response shape differs')
        return host,None,{'host':host,'path':path,'sha256':sha(body),'version':h.PRIOR_WORKER,'status':200,'mime':mime}
    # Independent read-only GETs, bounded by existing Publisher timeout.
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for host,key,value in pool.map(get,jobs):
            if key is None:observed.append(value)
            else:public[host][key]=value
    h.verify_html_observations(ledger,observed)
    return public,observed

def verify_prior_live(a,ledger_raw):
    p,_=public_readback(a,ledger_raw);l=h.read_ledger(ledger_raw)
    req(p[h.HOSTS[0]]==p[h.HOSTS[1]] and all(sha(v)==l['prior_public_hashes'][k] for k,v in p[h.HOSTS[0]].items()),'HTML19 public prior moved')

def provider(a,sync,shared,env,auth,target=None):
    config=ROOT/'cannainsider3/wrangler.production.json';wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js'
    args=argparse.Namespace(config=config,checkout=ROOT,wrangler=wrangler)
    def git_guard():
        if target is None:req(sync.branch('main')==auth,'HTML19 source main moved')
        else:sync.direct_guard(auth,target)
    cfg,_,active,latest,details,_query,account,token=a.recipient_provider_inputs(args,git_guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN'];zone=env.get('CANNAINSIDER_ZONE_ID')
    req(re.fullmatch(r'[a-f0-9]{32}',zone or ''),'HTML19 exact provider zone required')
    expected_bindings=a.load(ROOT/'cannainsider3/production-bindings.json');prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID']
    def guard():git_guard();req(active()==latest()==h.PRIOR_WORKER,'HTML19 provider active/latest moved')
    def verify():
        guard();req(a.verify_provider_worker_module(details(h.PRIOR_WORKER),h.PRIOR_WORKER,h.PRIOR_MODULE)==h.PRIOR_MODULE,'HTML19 exact provider module differs')
        actual,bindings=a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+h.PRIOR_WORKER),
            a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),h.PRIOR_WORKER)
        req(actual==cfg,'HTML19 provider config differs');capsule_contract.verify_bindings(expected_bindings,bindings);guard()
    def pointer():
        rows=a.cf_d1_query(account,d1_token,db,shared.D1_POINTER_READ)
        req(isinstance(rows,list) and len(rows)==1 and set(rows[0])==set(h.POINTER_FIELDS),'HTML19 one exact active pointer required')
        return rows[0]
    def row(revision,allow_missing=False):
        req(revision in (h.PRIOR_REV,target),'HTML19 exact predecessor/target row scope')
        return a.recipient_read_d1_release(account,d1_token,db,revision,allow_missing=allow_missing)
    return cfg,wrangler,account,d1_token,db,guard,verify,pointer,row

# Fixed stage and reason IDs only. Never log exception messages, response
# bodies, raw D1, SQL, file paths, headers, IDs, secrets, or even mismatching hashes.
REVIEW_STAGES=frozenset(('environment','source_identity','prior_receipt','provider_setup','provider_verify_before',
    'pointer_before','pointer_identity','raw_snapshot_fetch','public_readback','derive_proof','provider_verify_after',
    'pointer_recheck','capsule_candidate','proof_artifact'))
REVIEW_REASONS={
    'HTML19 public readback Worker differs':'public_worker',
    'HTML19 public JSON too large':'public_json_size',
    'duplicate JSON key':'json_duplicate_key',
    'HTML19 historical HTML response shape differs':'html_body_mime_or_size',
    'HTML19 scoped HTML readback inventory differs':'html_observation_inventory',
    'HTML19 exact HTML receipt fields differ':'html_observation_fields',
    'HTML19 scoped HTML readback differs':'html_observation_identity',
    'HTML19 exact D1 row shape differs':'raw_d1_row_shape',
    'HTML19 exact pointer fields differ':'raw_d1_pointer_shape',
    'HTML19 exact D1 identity differs':'raw_d1_identity',
    'HTML19 exact raw D1 digest/shape differs':'raw_d1_digest_or_shape',
    'authenticated raw D1 snapshot differs':'raw_d1_snapshot',
    'raw D1 canonical identity differs':'raw_d1_canonical',
    'raw predecessor row differs':'raw_d1_source_row',
    'raw target canonical differs':'raw_d1_target',
    'HTML19 protected raw/public projection differs':'raw_public_projection',
    'HTML19 public host bytes differ':'public_host_bytes',
    'prior public bytes differ':'public_pinned_bytes',
    'prior retained manifest differs':'prior_manifest',
    'prior observations differ':'pinned_observations',
    'registry identity changed':'registry_identity',
    'retained manifest source differs':'retained_manifest_source',
    'manifest membership changed':'manifest_membership',
    'readback inventory differs':'pinned_observation_inventory',
    'observed response version/status differs':'pinned_observation_version',
    'observed predecessor moved':'pinned_observation_predecessor',
    'historical source identity differs':'historical_identity',
    'public historical HTML bytes differ':'pinned_html_bytes',
    'target canonical differs':'public_target_canonical',
    'unrelated public transport change':'public_unrelated_transport',
    'HTML19 protected pointer changed during review':'pointer_changed',
    'HTML19 exact provider module differs':'provider_module',
    'HTML19 provider config differs':'provider_config',
    'HTML19 provider active/latest moved':'provider_version',
    'HTML19 source main moved':'source_moved',
    'HTML19 prior pointer differs':'prior_pointer',
}

def review_check(stage,fn,*args,**kwargs):
    req(stage in REVIEW_STAGES,'HTML19 unknown review diagnostic stage')
    try:result=fn(*args,**kwargs)
    except Exception as exc:
        category=('value' if isinstance(exc,ValueError) else 'key' if isinstance(exc,KeyError)
                  else 'type' if isinstance(exc,TypeError) else 'io' if isinstance(exc,OSError)
                  else 'subprocess' if isinstance(exc,subprocess.SubprocessError) else 'other')
        reason=(REVIEW_REASONS.get(exc.args[0],'unclassified') if type(exc) is ValueError and len(exc.args)==1 and type(exc.args[0]) is str else 'unclassified')
        print(json.dumps({'event':'html19_review_phase','stage':stage,'status':'hold','category':category,'reason':reason},separators=(',',':')),file=sys.stderr,flush=True)
        raise
    print(json.dumps({'event':'html19_review_phase','stage':stage,'status':'pass'},separators=(',',':')),file=sys.stderr,flush=True)
    return result

def review_phase(sync,shared,a,env):
    source=review_check('environment',check_env,env,'review')
    ledger,evidence=review_check('source_identity',exact_source,sync,shared,source)
    receipt,manifest=review_check('prior_receipt',prior_receipt,sync)
    _cfg,_wrangler,_account,_token,_db,guard,verify,pointer,row=review_check('provider_setup',provider,a,sync,shared,env,source)
    review_check('provider_verify_before',verify)
    before=review_check('pointer_before',pointer);review_check('pointer_identity',req,before==h.fixed_prior_pointer(),'HTML19 prior pointer differs')
    old=review_check('raw_snapshot_fetch',row,h.PRIOR_REV)
    public,observed=review_check('public_readback',public_readback,a,ledger)
    proof,parts=review_check('derive_proof',h.derive_protected,ledger_raw=ledger,review_evidence_raw=evidence,receipt_raw=receipt,manifest_raw=manifest,
        prior_row=old,prior_public=public,html_observations=observed,source_sha=source,run_id=positive(env,'GITHUB_RUN_ID'),run_attempt=positive(env,'GITHUB_RUN_ATTEMPT'))
    review_check('provider_verify_after',verify)
    review_check('pointer_recheck',lambda:req(pointer()==before and row(h.PRIOR_REV)==old,'HTML19 protected pointer changed during review'))
    proof_raw=enc(proof)+b'\n';candidate=review_check('capsule_candidate',h.capsule_candidate,proof_raw)
    def write_proof():
        out=Path(env['RUNNER_TEMP'])/'html19-review';out.mkdir(mode=0o700,exist_ok=False)
        artifact(out/'proof.json',proof_raw);artifact(out/'capsule-candidate.json',enc(candidate)+b'\n')
    review_check('proof_artifact',write_proof)
    return {'status':proof['status'],'proof_sha256':sha(proof_raw),'changed_metadata_records':19,'production_authority':False}

def git_phase(sync,shared,a,env,phase):
    auth=check_env(env,phase);cap,raw,ledger,evidence,proof_raw=authorized(sync,shared,auth);prior_receipt(sync)
    proof=load(proof_raw);current=sync.direct_revision(auth)
    if current:verify_git_revision(sync,auth,current)
    def guard():
        req(sync.branch('main')==auth,'HTML19 owner authorization moved before immutable revision')
        releases=[]
        for host in h.HOSTS:
            b,v=sync.read_host_raw('https://'+host,'/api/release')
            req(v==h.PRIOR_WORKER,'HTML19 immutable Git phase Worker moved')
            releases.append(b)
        req(releases[0]==releases[1],'HTML19 immutable Git phase release hosts differ')
        prior=sha(releases[0])==proof['prior_public_hashes']['release']
        if not prior:
            req(current and load(releases[0])==dict(version=h.PRIOR_WORKER,runtime_revision=current,
                runtime_snapshot_sha256=proof['target_snapshot_sha256'],scope='d1-authoritative'),'HTML19 immutable Git phase foreign runtime revision')
    guard()
    if phase=='verify':return {'status':h.MODE,'prior_receipt_run':h.PRIOR_RUN}
    target=sync.write_exact_public_revision(auth,h.PRIOR_REV,sync.release_tree(h.PRIOR_REV),{}, {},guard,
        verify=lambda t:verify_git_revision(sync,auth,t),same_tree=True)
    verify_git_revision(sync,auth,target)
    return {'status':'revision_ready','release_mode':h.MODE,'target_sha':target}


def apply_phase(sync,shared,a,d1,env):
    auth=check_env(env,'apply');cap,raw,ledger,evidence,proof_raw=authorized(sync,shared,auth);receipt,manifest=prior_receipt(sync)
    target=env.get('PUBLIC_SHA');verify_git_revision(sync,auth,target);sealed=load(proof_raw)
    cfg,wrangler,account,d1_token,db,guard,verify,pointer,row=provider(a,sync,shared,env,auth,target)
    verify();before=pointer();seal=h.bind_apply_proof(cap,proof_raw,sealed,auth,target)
    req(before in (seal['prior_pointer'],seal['target_pointer']),'HTML19 foreign active pointer')
    old=row(h.PRIOR_REV);prior_c,prior_s=h.inspect_d1(old,seal['prior_pointer'])
    public,observed=public_readback(a,ledger)
    if before==seal['target_pointer']:
        h.verify_readback(seal,public,observed,ledger)
        # Exact sealed prior raw canonical plus unchanged public transports;
        # verify exact immutable prior release hash, never infer raw Slalom.
        r=enc(dict(version=h.PRIOR_WORKER,runtime_revision=h.PRIOR_REV,runtime_snapshot_sha256=h.PRIOR_SNAPSHOT,scope='d1-authoritative'))
        req(sha(r)==sealed['prior_public_hashes']['release'],'HTML19 prior release identity differs')
        public={host:{**v,'release':r,'canonical':prior_c} for host,v in public.items()}
    captured,parts=h.derive_protected(ledger_raw=ledger,review_evidence_raw=evidence,receipt_raw=receipt,manifest_raw=manifest,
        prior_row=old,prior_public=public,html_observations=observed,source_sha=cap['source_sha'],run_id=sealed['run_id'],run_attempt=sealed['run_attempt'])
    seal=h.bind_apply_proof(cap,proof_raw,captured,auth,target)
    verify();req(pointer()==before and row(h.PRIOR_REV)==old,'HTML19 pointer drift before stage')
    def stage(sql):
        guard();p=Path(env['RUNNER_TEMP'])/'html19-stage.sql';artifact(p,sql.encode())
        try:
            dcfg=a.load(ROOT/'cannainsider3/wrangler.d1.json');req(dcfg['d1_databases']==cfg['d1_databases'],'HTML19 dedicated D1 binding differs')
            write_env=env.copy();write_env['CLOUDFLARE_API_TOKEN']=d1_token
            result=subprocess.run(['node',str(wrangler),'d1','execute','DB','--remote','--config',str(ROOT/'cannainsider3/wrangler.d1.json'),
                '--yes','--file',str(p)],cwd=ROOT,env=write_env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
            req(result.returncode==0,'HTML19 immutable D1 stage failed')
        finally:p.unlink(missing_ok=True)
    def switch(sql):
        guard();req(sql in (d1.recipient_pointer_sql(seal['prior_pointer'],seal['target_pointer']),
            d1.recipient_pointer_sql(seal['prior_pointer'],seal['target_pointer'],rollback=True)),'HTML19 out-of-scope D1 CAS')
        a.cf_d1_query(account,d1_token,db,sql)
    def readback(rollback=False):
        verify();p,o=public_readback(a,ledger);h.verify_readback(seal,p,o,ledger,rollback=rollback);verify()
    def trace(name,fn,*args,**kwargs):
        # Only the existing closed diagnostic stage names; never raw provider bytes or SQL.
        req(name in shared.DIAGNOSTIC_STAGES,'HTML19 unknown transition stage')
        try:result=fn(*args,**kwargs)
        except Exception:
            print(json.dumps({'event':'html19_phase','stage':name,'status':'hold'}),file=sys.stderr,flush=True);raise
        print(json.dumps({'event':'html19_phase','stage':name,'status':'pass'}),file=sys.stderr,flush=True);return result
    result=shared.transition(seal=seal,parts=parts,guard=guard,pointer=pointer,read_row=row,stage=stage,switch=switch,
        readback=readback,rollback_readback=lambda:readback(True),d1=d1,inspect_row=h.inspect_d1,trace=trace)
    verify();req(pointer()==seal['target_pointer'],'HTML19 final exact pointer differs')
    predecessor=load(receipt);out={'status':'live_readback_verified','mode':h.MODE,'runtime_version':h.PRIOR_WORKER,'runtime_revision':target,
      'runtime_module_sha256':h.PRIOR_MODULE,'runtime_snapshot_sha256':seal['target_pointer']['snapshot_sha256'],
      'registry_sha256':sealed['target_public_hashes']['registry'],'canonical_sha256':sealed['target_public_hashes']['canonical'],
      'slalom_sha256':sealed['target_public_hashes']['slalom'],'authorization_sha':auth,'source_sha':cap['source_sha'],'capsule_sha256':sha(raw),
      'baseline_sha':h.PRIOR_REV,'target_sha':target,'manifest_sha256':h.MANIFEST_SHA,'code_commit':predecessor['code_commit'],
      'editorial_overlay':predecessor['editorial_overlay'],'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'changed_metadata_records':19,'changed_documents':0,'downloaded_pdfs':0,'verified_existing_html_gets':38,'r2_writes':0,'worker_writes':0,'pdf_writes':0,
      'idempotent_noop':result=='already_live_noop','protected_review_run':sealed['run_id'],'protected_review_sha256':sha(proof_raw),
      'hosts':[{'host':'https://'+k,'registry_count':498,'verified_documents':0} for k in h.HOSTS]}
    for name,value in [('staged/legacy-public-mirror.json',manifest),('final/receipt.json',enc(out)+b'\n')]:
        p=Path(env['RUNNER_TEMP'])/name;p.parent.mkdir(mode=0o700,exist_ok=False);artifact(p,value)
    return {'status':out['status'],'mode':h.MODE,'target_sha':target,'idempotent_noop':out['idempotent_noop']}

def verify_receipt_scope(receipt,manifest,cap,raw,proof_raw):
    p=load(proof_raw)
    req(receipt.get('status')=='live_readback_verified' and receipt.get('mode')==h.MODE and receipt.get('runtime_version')==h.PRIOR_WORKER
        and receipt.get('runtime_module_sha256')==h.PRIOR_MODULE and receipt.get('baseline_sha')==h.PRIOR_REV
        and receipt.get('target_sha')==receipt.get('runtime_revision')!=h.PRIOR_REV and receipt.get('source_sha')==cap['source_sha']
        and receipt.get('capsule_sha256')==sha(raw) and receipt.get('manifest_sha256')==sha(manifest)==h.MANIFEST_SHA
        and receipt.get('runtime_snapshot_sha256')==p['target_snapshot_sha256']
        and receipt.get('canonical_sha256')==p['target_public_hashes']['canonical'] and receipt.get('registry_sha256')==p['target_public_hashes']['registry']
        and receipt.get('slalom_sha256')==p['target_public_hashes']['slalom'] and receipt.get('changed_metadata_records')==19
        and receipt.get('verified_existing_html_gets')==38 and receipt.get('changed_documents')==receipt.get('downloaded_pdfs')==receipt.get('r2_writes')==receipt.get('worker_writes')==receipt.get('pdf_writes')==0
        and receipt.get('protected_review_run')==p['run_id'] and receipt.get('protected_review_sha256')==sha(proof_raw)
        and type(receipt.get('idempotent_noop')) is bool
        and receipt.get('hosts')==[{'host':'https://'+k,'registry_count':498,'verified_documents':0} for k in h.HOSTS],'HTML19 receipt scope differs')
def verify_persisted_receipt(sync,run_id,receipt,manifest):
    shared=module('html19_history_shared',HERE/'a10-same-worker-transaction.py')
    auth=receipt['authorization_sha'];cap,raw,ledger,evidence,proof=authorized(sync,shared,auth,current=False);prior_raw,prior_manifest=prior_receipt(sync)
    verify_receipt_scope(receipt,manifest,cap,raw,proof);predecessor=load(prior_raw)
    req(receipt['code_commit']==predecessor['code_commit'] and receipt['editorial_overlay']==predecessor['editorial_overlay'] and manifest==prior_manifest,'HTML19 historical retained overlay differs')
    run=sync.run_checked(run_id,WORKFLOW);req(run.get('id')==run_id and run.get('head_sha')==auth and run.get('event')=='workflow_dispatch','HTML19 persisted receipt producer differs')
    jobs=sync.api(f'actions/runs/{run_id}/attempts/{run["run_attempt"]}/jobs?per_page=100');j={x['name']:x for x in jobs['jobs']}
    req(jobs['total_count']==len(j)==len(jobs['jobs']) and all(j.get(k,{}).get('conclusion')=='success' for k in ('verify-contract','verify-release','create-public-revision','production','final-readback'))
        and any(s['name']=='Apply exact HTML19 D1 same-Worker CAS' and s['conclusion']=='success' for s in j['production']['steps']),'HTML19 persisted receipt not actual successful protected apply')
    verify_git_revision(sync,auth,receipt['target_sha']);return True
def final_phase(sync,shared,a,env):
    auth=check_env(env,'final');cap,raw,ledger,evidence,proof_raw=authorized(sync,shared,auth);prior_raw,prior_manifest=prior_receipt(sync)
    run=positive(env,'GITHUB_RUN_ID');receipt=load(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'))
    manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    verify_receipt_scope(receipt,manifest,cap,raw,proof_raw)
    req(receipt['authorization_sha']==auth and receipt['target_sha']==env.get('PUBLIC_SHA') and manifest==prior_manifest
        and receipt['code_commit']==load(prior_raw)['code_commit'] and receipt['editorial_overlay']==load(prior_raw)['editorial_overlay'],'HTML19 retained proof differs')
    verify_git_revision(sync,auth,receipt['target_sha']);proof=load(proof_raw);seal=h.bind_apply_proof(cap,proof_raw,proof,auth,receipt['target_sha'])
    public,obs=public_readback(a,ledger);h.verify_readback(seal,public,obs,ledger);sync.direct_guard(auth,receipt['target_sha'])
    return {'status':'live_readback_verified','target_sha':receipt['target_sha'],'same_worker':True}
def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',required=True,choices=('review','verify','git','apply','final'));phase=p.parse_args().phase
    check_env(os.environ,phase)
    sync=module('html19_sync',HERE/'sync-public-mirrors.py');shared=module('html19_shared',HERE/'a10-same-worker-transaction.py');a=module('html19_activation',HERE/'activate-public-mirror.py')
    if phase=='review':result=review_phase(sync,shared,a,os.environ)
    elif phase in ('verify','git'):result=git_phase(sync,shared,a,os.environ,phase)
    elif phase=='apply':result=apply_phase(sync,shared,a,module('html19_d1',HERE/'d1-runtime-state.py'),os.environ)
    else:result=final_phase(sync,shared,a,os.environ)
    print(json.dumps(result,separators=(',',':')))
if __name__=='__main__':
    try:main()
    except Exception:
        print('HTML19 protected transaction failed closed; consult fixed phase identities.',file=sys.stderr);sys.exit(1)
