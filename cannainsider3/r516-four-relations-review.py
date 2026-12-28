"""Exact R516 four-row-pair review in the existing Publisher read-only job.
No capsule or production authority. No provider writes. No raw D1 artifact.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent; HERE=ROOT/'cannainsider3'
REPO='dusandvorak-byte/ai-advocate-evidence-lab'
BASE_MAIN='d8e5b85ac58f609b49f0e4d6859e5cf7b8dfeec7'
PRIOR_RUN=51896684738
PRIOR_RECEIPT_SHA='b5a4a0a71436169a52100c3fbde4fbf7cca2962887a038c897afd8636908ecb2'
PRIOR_MANIFEST_SHA='25bac73a9135f86258b33647c854b317f71ec041204d307e737b49ae688cf97d'
PRIOR_WORKER='1b5f72b1-90d4-47b9-846f-76e2b4f6df39'
PRIOR_REV='5d822176a6482975859ffe9429dd652909401f7c'
PRIOR_MODULE='96857fb765bf7a0166ffef9a25e73eec30fea83cd0f5818824cb67c18a040cd2'
PRIOR_SNAPSHOT='88da1f0c36ac5ce017d15d64a0d58820daa82c4bf2862e83f2a52060713303b3'
LEDGER='.release/cannainsider-source/r516-four-relations-review.json'
LEDGER_SHA='387a7a6e221063c01a379ace22193a2b515ffbe826c3a70cd212b1f09c7d00fb'
SOURCE_FILES={LEDGER,'cannainsider3/r516-four-relations-review.py','cannainsider3/test_r516_four_relations_review.py','.github/workflows/cannainsider-publish.yml'}
HOSTS=('https://cannainsider.eu','https://www.cannainsider.eu')
PATHS={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
PUBLIC_HASHES=dict(release='076788c46c73399443cf6d523a6105615a8388a681cb2d52d4280474937716b1',registry='738855c87552fca4632e0556a512fd36a0cd86800754ec9f3e357d86fb291e70',canonical='e7e2526ca7e9d6ad4b11faf9dd71e2d7a56146d4455bc7ab3b86a17422156355',slalom='84b5e2bcc252ab7bb44b3d4489c64368d6c78f661ce136ce9ac53f35bb203d7d',institutions='1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55')
OUT='outgoing_from_user_or_alliance'; INC='incoming_from_state_or_public_institution'
SHA=re.compile(r'[a-f0-9]{64}\Z'); DOC=re.compile(r'doc-[a-z0-9-]+\Z')
PDF=re.compile(r'documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+[.]pdf\Z')
SEMANTICS={'FORMAL_REMEDY':2,'PROCEDURAL_COMPLAINT':1,'REMEDY_SUPPLEMENT':1}

def req(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def unique(pairs):
    out={}
    for k,v in pairs:req(k not in out,'duplicate JSON key');out[k]=v
    return out
def bad_constant(s):raise ValueError('nonfinite JSON')
def load(raw):return json.loads(raw,object_pairs_hook=unique,parse_constant=bad_constant)
def index(v):
    rows=v['documents'];d={x['id']:x for x in rows}
    req(len(d)==len(rows)==516 and all(DOC.fullmatch(k) for k in d),'exact 516 registry identity');return d
def target(r):
    a,b=r.get('target_id'),r.get('target');req(not a or not b or a==b,'ambiguous existing target');return a or b

def verify_endpoint(w,d):
    p=d['public'];req(w['id']==d['id'] and w['url']=='https://cannainsider.eu/'+p['pdf']
      and PDF.fullmatch(p['pdf']) and all(x not in ('.','..') for x in p['pdf'].split('/'))
      and SHA.fullmatch(w['sha256']) and w['sha256']==p['sha256'] and d.get('release_excluded') is not True
      and type(w['page']) is int and w['page']==1
      and w['both_hosts_exact'] is True and isinstance(w['verbatim_quote'],str) and 1<=len(w['verbatim_quote'])<=300,
      'endpoint source-page identity differs')
    req(p.get('source_public_page_count',1) is None or p.get('source_public_page_count',1)>=w['page'],'endpoint page outside PDF')

def reviewed_projection(prior,canonical,ledger_raw):
    req(sha(ledger_raw)==LEDGER_SHA,'review ledger exact digest differs')
    ledger=load(ledger_raw)
    req(ledger['status']=='REVIEW_ONLY_NOT_APPROVED_FOR_WRITE' and ledger['source_sha']==BASE_MAIN
        and ledger['receipt_run']==PRIOR_RUN and ledger['receipt_sha256']==PRIOR_RECEIPT_SHA and ledger['canonical_sha256']==PUBLIC_HASHES['canonical']
        and ledger['document_count']==ledger['unchanged_pdf_fields']==516 and ledger['changed_rows']==8,'review ledger predecessor differs')
    old,pub=index(prior),index(canonical)
    req(list(old)==list(pub),'authoritative/public identity order differs')
    out=copy.deepcopy(prior);new=index(out);ids=set();pairs=set();sem={}
    req(len(ledger['proposals'])==4,'exact four-pair scope')
    for p in ledger['proposals']:
        s,t=p['source_id'],p['target_id'];semantic=p['semantic'];sem[semantic]=sem.get(semantic,0)+1
        req(s in old and t in old and s!=t and not ({s,t}&ids),'duplicate endpoint or pair');ids.update((s,t));pairs.add((s,t))
        req(old[s]['submission_side']==pub[s]['submission_side']==OUT and old[t]['submission_side']==pub[t]['submission_side']==INC
            and old[s]['document_type']==pub[s]['document_type'] in ('user_submission','appeal')
            and old[t]['document_type']==pub[t]['document_type']=='state_record','endpoint side/type differs')
        req(semantic in SEMANTICS and len(p['evidence'])==2 and len(p['changes'])==2,'exact witness or changes scope')
        for k,w in zip((s,t),p['evidence']):
            for d in (old[k],pub[k]):verify_endpoint(w,d)
            req(all(old[k].get(f)==pub[k].get(f) for f in ('issue_date','submission_side','document_type','institution_id','reference')),'endpoint context differs')
        for a,b in ((s,t),(t,s)):
            req(old[a].get('relations',[])==pub[a].get('relations',[]) and not any(target(r)==b for r in old[a].get('relations',[])),'existing or inverse edge')
        ann={'field':'remedy','related_id':s,'semantic':semantic,'basis':'source_page_review','witness':{'document_id':s,'pdf_sha256':old[s]['public']['sha256'],'page':1},'other':{'document_id':t,'pdf_sha256':old[t]['public']['sha256']}}
        for row,k,field,value in zip(p['changes'],(s,t),('relations','godot_relation_evidence_v1'),({'type':'reakce_na','target_id':t},ann)):
            req(set(row)=={'id','field','before','append'} and row['id']==k and row['field']==field and row['append']==value,'unexpected typed field delta')
            before=old[k].get(field,[]);req((field in old[k])==(field in pub[k]) and isinstance(before,list) and before==pub[k].get(field,[])==row['before'],'predecessor metadata differs')
            if field=='godot_relation_evidence_v1':req(len(before)<200 and not any(a['field']=='remedy' and a['related_id']==s for a in before),'existing typed annotation')
            new[k][field]=copy.deepcopy(before)+[value]
    req(sem==SEMANTICS and len(pairs)==4 and len(ids)==8 and list(new)==list(old),'exact delta inventory differs')
    req({k for k in old if old[k]!=new[k]}==ids,'unexpected changed rows')
    req({k:v for k,v in prior.items() if k!='documents'}=={k:v for k,v in out.items() if k!='documents'},'root drift')
    for k in ids:
        field='relations' if any(s==k for s,t in pairs) else 'godot_relation_evidence_v1'
        req({f:v for f,v in old[k].items() if f!=field}=={f:v for f,v in new[k].items() if f!=field},'unrelated row drift')
    req(all(old[k]['public']==new[k]['public'] for k in old),'PDF identity drift')
    return out,ids

def manifest_projection(prior,candidate,manifest_raw,changed):
    req(sha(manifest_raw)==PRIOR_MANIFEST_SHA,'exact retained mirror manifest differs')
    m=load(manifest_raw);out=copy.deepcopy(m);old,new=index(prior),index(candidate);members=set();affected=set()
    strip=lambda d:{k:v for k,v in d.items() if k!='publication_origin'}
    req(len(m['documents'])==123,'exact retained mirror membership')
    for a,b in zip(m['documents'],out['documents']):
        k=a['canonical']['id'];req(k in old and k not in members and strip(old[k])==a['canonical'],'retained mirror prior drift');members.add(k)
        if k in changed:b['canonical']=strip(new[k]);affected.add(k)
        else:req(a==b,'unrelated mirror drift')
        req({f:v for f,v in a.items() if f!='canonical'}=={f:v for f,v in b.items() if f!='canonical'} and a['canonical']['public']==b['canonical']['public'],'retained object or PDF identity changed')
    req(len(affected)==2 and affected==members&changed,'exact two retained rows differ')
    req({k:v for k,v in m.items() if k!='documents'}=={k:v for k,v in out.items() if k!='documents'},'manifest root drift')
    return (json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode(),affected

def validate_public(public):
    req(set(public)==set(HOSTS) and public[HOSTS[0]]==public[HOSTS[1]],'bilateral public drift')
    obs=public[HOSTS[0]];req(set(obs)==set(PUBLIC_HASHES) and all(sha(obs[k])==v for k,v in PUBLIC_HASHES.items()),'public predecessor bytes differ')
    req(load(obs['release'])=={'version':PRIOR_WORKER,'runtime_revision':PRIOR_REV,'runtime_snapshot_sha256':PRIOR_SNAPSHOT,'scope':'d1-authoritative'},'active predecessor differs')
    canonical=load(obs['canonical']);api=load(obs['registry']);req(set(index(canonical))==set(index(api)) and api['counts']['total']==516,'public ID projection differs')
    return canonical

def protected_review(*,receipt_raw,manifest_raw,prior_row,public,ledger_raw):
    req(sha(receipt_raw)==PRIOR_RECEIPT_SHA,'verified #604 receipt bytes differ');r=load(receipt_raw)
    req(r['status']=='live_readback_verified' and r['runtime_version']==PRIOR_WORKER and r['target_sha']==PRIOR_REV and r['runtime_module_sha256']==PRIOR_MODULE and r['manifest_sha256']==PRIOR_MANIFEST_SHA and r['authorization_sha']==BASE_MAIN and r['changed_documents']==1 and r['downloaded_pdfs']==1 and r['hosts']==[{'host':h,'registry_count':516,'verified_documents':1} for h in HOSTS],'receipt scope differs')
    canonical=validate_public(public)
    expected={'revision':PRIOR_REV,'authorization_sha':BASE_MAIN,'manifest_sha256':PRIOR_MANIFEST_SHA,'snapshot_sha256':PRIOR_SNAPSHOT,'document_count':516}
    req(set(prior_row)==set(expected)|{'canonical_json','slalom_json'} and all(prior_row[k]==v for k,v in expected.items()),'D1 exact pointer differs')
    c=prior_row['canonical_json'].encode();s=prior_row['slalom_json'].encode()
    # Public Slalom is a dynamic projection, not the raw D1 storage string.
    # Require the authenticated raw snapshot digest, never substitute the public Slalom bytes.
    req(sha(c+b'\0'+s)==PRIOR_SNAPSHOT,'raw D1 snapshot digest differs')
    prior=load(c);req(prior==canonical,'raw/public canonical semantic drift; new review required')
    req(isinstance(load(s).get('rows'),list),'raw Slalom shape differs')
    projected,changed=reviewed_projection(prior,canonical,ledger_raw)
    raw=enc(projected);manifest,retained=manifest_projection(prior,projected,manifest_raw,changed)
    return {'status':'r516_four_relations_readonly_verified','production_authority':False,'publication_capsule_issued':False,'prior_run':PRIOR_RUN,'prior_receipt_sha256':PRIOR_RECEIPT_SHA,'prior_worker_version':PRIOR_WORKER,'prior_snapshot_sha256':PRIOR_SNAPSHOT,'review_ledger_sha256':LEDGER_SHA,'target_snapshot_sha256':sha(raw+b'\0'+s),'target_canonical_sha256':sha(raw),'target_manifest_sha256':sha(manifest),'target_manifest_size':len(manifest),'document_count':516,'relations':4,'godot_annotations':4,'changed_records':len(changed),'retained_changed_records':len(retained),'worker_first_required':True,'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0},manifest

def descriptor(head):return {'schema':'r516_four_relations_read_only_request_v1','source_sha':head,'prior_run':PRIOR_RUN,'prior_receipt_sha256':PRIOR_RECEIPT_SHA,'review_ledger_sha256':LEDGER_SHA,'production_authority':False}
def check_env(e):
    h=e.get('AUTH_SHA','');req(e.get('GITHUB_ACTIONS')=='true' and e.get('GITHUB_REPOSITORY')==REPO and e.get('GITHUB_REF')=='refs/heads/main' and e.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and e.get('GITHUB_JOB')=='relation-review' and e.get('PUBLISH_OPERATION')=='relation_review_readonly' and re.fullmatch(r'[a-f0-9]{40}',h) and h==e.get('GITHUB_SHA'),'protected exact review only')
    req(e.get('PRIOR_RECEIPT_RUN')==str(PRIOR_RUN) and e.get('PRIOR_RECEIPT_SHA')==PRIOR_RECEIPT_SHA and e.get('RELATION_REVIEW_SHA')==LEDGER_SHA and e.get('RELATION_CAPSULE_SHA')==sha(enc(descriptor(h))),'exact read-only review request differs')
    for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT'):req(re.fullmatch(r'[1-9][0-9]*',e.get(k,'')),'invalid producer identity')
    return h

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def run():
    env=os.environ;head=check_env(env);a=module('activation',HERE/'activate-public-mirror.py');sync=a.sync
    def guard():req(sync.branch('main')==head,'protected main changed')
    guard()
    source=sync.api('git/commits/'+head);parents=source['parents'];req(len(parents)==1 and parents[0]['sha']==BASE_MAIN,'exact isolated source successor required')
    diff=sync.api('compare/'+BASE_MAIN+'...'+head);req(diff.get('status')=='ahead' and diff.get('total_commits')==1 and {f['filename'] for f in diff['files']}==SOURCE_FILES,'exact source change scope differs')
    ledger=sync.raw(LEDGER,head);req(ledger==(ROOT/LEDGER).read_bytes() and sha(ledger)==LEDGER_SHA,'ledger checkout differs')
    receipt=sync.receipt_for(PRIOR_RUN,evidence=True).raw;prior=load(receipt);manifest=sync.prior_manifest_bytes(PRIOR_RUN,prior,None)
    args=argparse.Namespace(config=HERE/'wrangler.production.json',checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,query,account,token=a.recipient_provider_inputs(args,guard)
    def version_check():
        guard();req(active()==latest()==PRIOR_WORKER,'active/latest predecessor changed')
        return a.verify_provider_worker_module(details(PRIOR_WORKER),PRIOR_WORKER,PRIOR_MODULE)
    v=version_check();before=query(a.RECIPIENT_D1_READ);req(len(before)==1,'one fixed D1 state required')
    row=a.recipient_read_d1_release(account,env['CLOUDFLARE_D1_API_TOKEN'],cfg['d1_databases'][0]['database_id'],PRIOR_REV)
    req(before[0]=={k:row[k] for k in before[0]},'D1 pointer and exact row differ')
    public={h:{k:a.read_public(h,path,PRIOR_WORKER)[0] for k,path in PATHS.items()} for h in HOSTS}
    # Reverify every reviewed endpoint byte on each host in the existing public GET path.
    for p in load(ledger)['proposals']:
        for w in p['evidence']:
            path=w['url'][len(HOSTS[0]):]
            for h in HOSTS:
                pdf,headers=a.read_public(h,path,PRIOR_WORKER)
                req(sha(pdf)==w['sha256'] and headers.get('Content-Type','').split(';',1)[0].strip().lower()=='application/pdf','fresh endpoint PDF hash or media type differs')
    proof,new_manifest=protected_review(receipt_raw=receipt,manifest_raw=manifest,prior_row=row,public=public,ledger_raw=ledger)
    overlay=a.editorial_payload.retain_overlay_from_verified_receipt(prior,PRIOR_WORKER,v,PRIOR_WORKER,PRIOR_WORKER,a.git_file)
    old_bundle=a.build_original_worker(ROOT,args.wrangler,cfg,manifest,prior['code_commit'],prior['authorization_sha'],editorial_module=overlay)
    a.verify_provider_worker_module(details(PRIOR_WORKER),PRIOR_WORKER,PRIOR_MODULE,expected_bundle=old_bundle)
    candidate=a.build_original_worker(ROOT,args.wrangler,cfg,new_manifest,prior['code_commit'],prior['authorization_sha'],editorial_module=overlay)
    req(candidate!=old_bundle,'manifest successor is a no-op')
    proof.update(source_sha=head,run_id=int(env['GITHUB_RUN_ID']),run_attempt=int(env['GITHUB_RUN_ATTEMPT']),prior_runtime_module_sha256=sha(old_bundle),metadata_only_runtime_module_sha256=sha(candidate),metadata_only_runtime_module_bytes=len(candidate),fresh_endpoint_pdf_reads=16)
    version_check();req(query(a.RECIPIENT_D1_READ)==before,'protected D1 pointer moved during review')
    for h in HOSTS:req(a.read_public(h,PATHS['release'],PRIOR_WORKER)[0]==public[h]['release'],'live release moved during review')
    out=Path(env['RUNNER_TEMP'])/'relation-readonly-proof.json';req(not out.exists() and not out.is_symlink(),'proof path already exists')
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(enc(proof)+b'\n')
    print(json.dumps({'status':proof['status'],'proof_sha256':sha(out.read_bytes()),'changed_metadata_records':8,'production_authority':False}))

if __name__=='__main__':run()
