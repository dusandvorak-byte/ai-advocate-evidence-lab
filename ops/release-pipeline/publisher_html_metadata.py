"""Review-only pure validator. This module cannot authorize, stage or mutate a release."""
import hashlib,json,re
from pathlib import Path
LEDGER_SHA="db61e158db31a82cbee28989b3dadbc4121595c6d48ea18ebcac3053c224a4d7"
HEX=re.compile(r'[a-f0-9]{64}\Z')
HOSTS=('cannainsider.eu','www.cannainsider.eu')
def req(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(o,stable=False):return json.dumps(o,ensure_ascii=False,separators=(',',':'),sort_keys=stable,allow_nan=False).encode()
def unique(pairs):
    out={}
    for k,v in pairs:
        req(k not in out,'duplicate JSON key');out[k]=v
    return out
def load(raw):return json.loads(raw,object_pairs_hook=unique)
def index(rows):
    req(isinstance(rows,list) and all(isinstance(x,dict) and isinstance(x.get('id'),str) for x in rows),'invalid registry rows')
    d={x['id']:x for x in rows};req(len(d)==len(rows),'duplicate document ID');return d
def validate_projection(*,ledger_raw,prior_receipt_raw,manifest_raw,prior,observations_raw):
    """Pins exact #523 PUBLIC bytes. No provider access, no claimed raw D1 snapshot."""
    req(sha(ledger_raw)==LEDGER_SHA,'review ledger digest differs')
    l=load(ledger_raw);r=load(prior_receipt_raw)
    req(l['authorization'] is False and l['schema']=='review_only_public_html_metadata_v1' and l['prior_receipt_run']==51694040563
      and sha(prior_receipt_raw)==l['prior_receipt_sha256'] and r['status']=='live_readback_verified' and r['mode']=='a11_combined_metadata_v1'
      and r['runtime_version']==l['prior_worker_version'] and r['target_sha']==l['prior_release_sha']
      and r['runtime_module_sha256']==l['prior_worker_module_sha256'] and r['runtime_snapshot_sha256']==l['prior_snapshot_sha256'],
      'prior receipt identity differs')
    req(set(prior)==set(l['prior_public_hashes']) and all(sha(v)==l['prior_public_hashes'][k] for k,v in prior.items()),'prior public bytes differ')
    req(sha(manifest_raw)==r['manifest_sha256']==l['prior_manifest_sha256'],'prior retained manifest differs')
    req(sha(observations_raw)==l['protected_readback_sha256'],'prior observations differ')
    # Public readback data is evidence, not the protected provider attestation.
    c,a,m=load(prior['canonical']),load(prior['registry']),load(manifest_raw)
    R=index(c['documents']); A=index(a['documents']); M=index([d['canonical'] for d in m['documents']])
    req(len(R)==len(A)==498 and set(R)==set(A) and len(M)==105,'registry identity changed')
    req(all({k:v for k,v in R[id].items() if k!='publication_origin'}==mrow for id,mrow in M.items()),'retained manifest source differs')
    p=index(l['rows']);req(len(p)==19 and not set(p)&set(M),'manifest membership changed')
    obs=load(observations_raw);v=load(prior['release'])
    req(len(obs)==40 and {(o['host'],o['path']) for o in obs}=={(h,u) for h in HOSTS for u in ['/api/release']+['/'+x['after_public_html'] for x in p.values()]},'readback inventory differs')
    for o in obs:
        req(o['status']=='200' and o['version']==l['prior_worker_version'],'observed response version/status differs')
        if o['path']=='/api/release':req(o['release']==v,'observed predecessor moved')
    changes={}
    for id,x in p.items():
        d=R[id];u=A[id];public=d['public']
        req(sha(enc(d,True))==x['prior_row_sha256'] and d['issue_date']==u['issue_date']==x['issue_date']
          and d.get('release_excluded') is not True and public['verification_status']==x['verification_status']
          and public['html'] is None and public['pdf'] is None and public['sha256']==x['source_sha256']
          and public.get('source_original_sha256')==x['source_original_sha256']
          and u['pdf'] is None and u['sha256'] is None and u['registry_sha256']==x['source_sha256'],
          'historical source identity differs')
        req(x['source_sha256'] is None or HEX.fullmatch(x['source_sha256']),'invalid source digest')
        req(re.fullmatch(r'doc-[a-z0-9-]+',id) and x['after_public_html']=='listiny/'+id+'.html'
          and HEX.fullmatch(x['html_body_sha256']) and x['prior_public_html'] is None and x['prior_public_pdf'] is None,
          'invalid exact public HTML correction')
        req(not any((q.get('public') or {}).get('html')==x['after_public_html'] for q in R.values()),'public HTML path already claimed')
        for q in (o for o in obs if o['path']=='/'+x['after_public_html']):
            req(q['mime']=='text/html' and q['sha']==x['html_body_sha256']==x['previous_dual_host_canonical_legacy_proof_sha256']
              and q['h1']==x['html_h1'] and bool(q['h1']),'public historical HTML bytes differ')
        changes[id]={**d,'public':{**public,'html':x['after_public_html']}}
    target={**c,'documents':[changes.get(d['id'],d) for d in c['documents']]}
    req(sha(enc(target))==l['target_public_hashes']['canonical'],'target canonical differs')
    req(all(l['target_public_hashes'][k]==sha(prior[k]) for k in ('registry','slalom','institutions')),'unrelated public transport change')
    return enc(target)
def validate_raw_d1_projection(*,ledger_raw,prior_raw,raw_slalom,actual_snapshot_sha,expected_snapshot_sha):
    """Future protected seam only: computes candidate raw bytes using actual authenticated inputs, NEVER public Slalom."""
    l=load(ledger_raw);req(sha(ledger_raw)==LEDGER_SHA,'reviewed ledger differs')
    req(actual_snapshot_sha==expected_snapshot_sha==l['prior_snapshot_sha256'] and sha(prior_raw+b'\0'+raw_slalom)==actual_snapshot_sha,'authenticated raw D1 snapshot differs')
    # #523 proved authoritative canonical equal to its public transport; if protected read contradicts, HOLD and rebind.
    req(sha(prior_raw)==l['prior_public_hashes']['canonical'],'raw D1 canonical identity differs')
    c=load(prior_raw);by=index(c['documents']);patch=index(l['rows'])
    for id,x in patch.items():
        r=by[id];req(sha(enc(r,True))==x['prior_row_sha256'] and r['public']['html'] is None and r['public']['pdf'] is None,'raw predecessor row differs')
        r['public']['html']=x['after_public_html']
    candidate=enc(c);req(sha(candidate)==l['target_public_hashes']['canonical'],'raw target canonical differs')
    return candidate,raw_slalom,sha(candidate+b'\0'+raw_slalom)

# Exact reviewed HTML-only typed capsule. Generic append/recipient/date paths never
# call this verifier; authenticated artifact retrieval and owner approval remain
# the protected Publisher's responsibility.
KIND='public_html_metadata_19_v1'
MODE='html_metadata_apply'
REVIEW_MODE='html_metadata_review'
PRIOR_RUN=51694040563
PRIOR_AUTH='02a259c54c8a6e4c5fdf748cc6e03a2d43fb28e3'
PRIOR_REV='8e8c7e4a38e73673e080b8f3de4013a3761595af'
PRIOR_WORKER='b1ad35fe-6b99-490b-a155-97a5d026af1b'
PRIOR_MODULE='c2d78381895d6b5a6a5e15822dd1d2578bffc41566aba81fc0168c33090788fb'
PRIOR_SNAPSHOT='adcc5cae16c639813bd58b965fbcace2d15a8619cbc2d36146ed2f40db4b1ac7'
MANIFEST_SHA='6c21bf952ee0debd3fe12d3057e03806ecafe3562e882bcb2a6481f3eff5161d'
PRIOR_RECEIPT_SHA='127e089fb3bb7dbb210967e9e3f10898c4954775d31a23fd4aab9804c4fdfbd4'
POINTER_FIELDS=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
D1_FIELDS=frozenset(POINTER_FIELDS)|{'canonical_json','slalom_json'}
COMMIT=re.compile(r'[a-f0-9]{40}\Z')
CAP_FIELDS={'schema_version','source_sha','prior_release_sha','prior_worker_version','documents',KIND}
AUTH_FIELDS={'schema_version','authorization_scope','authorized','authorized_target_sha','capsule_sha256'}
PROOF_FIELDS={'status','source_sha','run_id','run_attempt','ledger_sha256','prior_receipt_sha256','prior_receipt_run','prior_pointer','prior_worker_version','runtime_module_sha256','prior_public_hashes','target_public_hashes','target_snapshot_sha256','html_observations_sha256','document_count','changed_metadata_records','pdf_writes','r2_writes','worker_writes','manifest_changes','production_authority'}
def exact(obj,fields,msg):
    req(isinstance(obj,dict) and set(obj)==set(fields),msg)
def fixed_prior_pointer():
    return dict(revision=PRIOR_REV,authorization_sha=PRIOR_AUTH,manifest_sha256=MANIFEST_SHA,snapshot_sha256=PRIOR_SNAPSHOT,document_count=498)
def read_ledger(raw):
    req(sha(raw)==LEDGER_SHA,'HTML19 reviewed ledger pin differs')
    return load(raw)
def inspect_d1(row,expected):
    exact(row,D1_FIELDS,'HTML19 exact D1 row shape differs')
    exact(expected,POINTER_FIELDS,'HTML19 exact pointer fields differ')
    req(all(row[k]==expected[k] for k in POINTER_FIELDS) and type(row['document_count']) is int and row['document_count']==498
      and isinstance(row['canonical_json'],str) and isinstance(row['slalom_json'],str),'HTML19 exact D1 identity differs')
    c=row['canonical_json'].encode();s=row['slalom_json'].encode()
    req(sha(c+b'\0'+s)==row['snapshot_sha256'] and len(index(load(c)['documents']))==498 and isinstance(load(s).get('rows'),list),
        'HTML19 exact raw D1 digest/shape differs')
    return c,s
def verify_html_observations(ledger,observations):
    expected={(h,'/'+item['after_public_html']):item['html_body_sha256'] for h in HOSTS for item in ledger['rows']}
    req(isinstance(observations,list) and len(observations)==38 and len({(o['host'],o['path']) for o in observations})==38,'HTML19 scoped HTML readback inventory differs')
    for o in observations:
        exact(o,{'host','path','sha256','version','status','mime'},'HTML19 exact HTML receipt fields differ')
        req(o['sha256']==expected.get((o['host'],o['path'])) and o['version']==PRIOR_WORKER and o['status']==200
            and o['mime'].split(';')[0].strip().lower()=='text/html','HTML19 scoped HTML readback differs')
    return sha(enc(sorted(observations,key=lambda o:(o['host'],o['path'])),True))
def verify_prior_receipt(receipt_raw,manifest_raw):
    req(sha(receipt_raw)==PRIOR_RECEIPT_SHA and sha(manifest_raw)==MANIFEST_SHA,'HTML19 exact #523 receipt/manifest bytes differ')
    r=load(receipt_raw)
    req(r.get('status')=='live_readback_verified' and r.get('mode')=='a11_combined_metadata_v1' and r.get('target_sha')==PRIOR_REV
        and r.get('authorization_sha')==PRIOR_AUTH and r.get('runtime_version')==PRIOR_WORKER
        and r.get('runtime_module_sha256')==PRIOR_MODULE and r.get('runtime_snapshot_sha256')==PRIOR_SNAPSHOT
        and r.get('manifest_sha256')==MANIFEST_SHA and r.get('changed_documents')==r.get('pdf_writes')==r.get('r2_writes')==0,
        'HTML19 exact #523 receipt identity differs')
    return r
def derive_protected(*,ledger_raw,review_evidence_raw,receipt_raw,manifest_raw,prior_row,prior_public,html_observations,source_sha,run_id,run_attempt):
    """Pure review/recapture seam: caller supplies authenticated provider bytes."""
    ledger=read_ledger(ledger_raw);verify_prior_receipt(receipt_raw,manifest_raw)
    req(COMMIT.fullmatch(source_sha or '') and type(run_id) is int and run_id>0 and type(run_attempt) is int and run_attempt>0,'HTML19 protected source/run identity differs')
    c,s=inspect_d1(prior_row,fixed_prior_pointer())
    req(set(prior_public)==set(HOSTS) and prior_public[HOSTS[0]]==prior_public[HOSTS[1]],'HTML19 public host bytes differ')
    public=prior_public[HOSTS[0]]
    target_public=validate_projection(ledger_raw=ledger_raw,prior_receipt_raw=receipt_raw,manifest_raw=manifest_raw,prior=public,observations_raw=review_evidence_raw)
    target_raw,raw_slalom,snapshot=validate_raw_d1_projection(ledger_raw=ledger_raw,prior_raw=c,raw_slalom=s,actual_snapshot_sha=prior_row['snapshot_sha256'],expected_snapshot_sha=PRIOR_SNAPSHOT)
    req(target_public==target_raw and snapshot!=PRIOR_SNAPSHOT and raw_slalom==s,'HTML19 protected raw/public projection differs')
    html_hash=verify_html_observations(ledger,html_observations)
    proof={'status':'html19_protected_read_only_review','source_sha':source_sha,'run_id':run_id,'run_attempt':run_attempt,
      'ledger_sha256':LEDGER_SHA,'prior_receipt_sha256':PRIOR_RECEIPT_SHA,'prior_receipt_run':PRIOR_RUN,'prior_pointer':fixed_prior_pointer(),
      'prior_worker_version':PRIOR_WORKER,'runtime_module_sha256':PRIOR_MODULE,'prior_public_hashes':ledger['prior_public_hashes'],
      'target_public_hashes':ledger['target_public_hashes'],'target_snapshot_sha256':snapshot,'html_observations_sha256':html_hash,
      'document_count':498,'changed_metadata_records':19,'pdf_writes':0,'r2_writes':0,'worker_writes':0,'manifest_changes':0,'production_authority':False}
    return proof,{'canonical':target_raw,'slalom':raw_slalom}
def capsule_candidate(proof_raw):
    proof=load(proof_raw);exact(proof,PROOF_FIELDS,'HTML19 protected proof schema differs')
    req(proof['status']=='html19_protected_read_only_review' and proof['production_authority'] is False
        and proof['prior_pointer']==fixed_prior_pointer() and proof['ledger_sha256']==LEDGER_SHA and proof['prior_receipt_run']==PRIOR_RUN
        and proof['prior_receipt_sha256']==PRIOR_RECEIPT_SHA and proof['prior_worker_version']==PRIOR_WORKER and proof['runtime_module_sha256']==PRIOR_MODULE
        and COMMIT.fullmatch(proof['source_sha'] or '') and type(proof['run_id']) is int and proof['run_id']>0 and type(proof['run_attempt']) is int and proof['run_attempt']>0
        and HEX.fullmatch(proof['target_snapshot_sha256'] or '') and proof['target_snapshot_sha256']!=PRIOR_SNAPSHOT
        and HEX.fullmatch(proof['html_observations_sha256'] or '') and proof['document_count']==498 and proof['changed_metadata_records']==19
        and proof['pdf_writes']==proof['r2_writes']==proof['worker_writes']==proof['manifest_changes']==0,'HTML19 protected proof identity differs')
    return {'schema_version':1,'source_sha':proof['source_sha'],'prior_release_sha':PRIOR_REV,'prior_worker_version':PRIOR_WORKER,'documents':[],
        KIND:{'review_ledger_sha256':LEDGER_SHA,'protected_review_sha256':sha(proof_raw),'protected_review_run':proof['run_id'],
          'protected_review_attempt':proof['run_attempt'],'prior_receipt_run':PRIOR_RUN,'prior_receipt_sha256':PRIOR_RECEIPT_SHA,
          'prior_manifest_sha256':MANIFEST_SHA,'prior_module_sha256':PRIOR_MODULE,'prior_snapshot_sha256':PRIOR_SNAPSHOT,
          'target_snapshot_sha256':proof['target_snapshot_sha256'],'target_public_hashes':proof['target_public_hashes'],
          'html_observations_sha256':proof['html_observations_sha256']}}
def verify_capsule(raw,auth_raw,ledger_raw,proof_raw,*,scope):
    """Separate exact owner authorization; no generic publication fallback."""
    c,a=load(raw),load(auth_raw);exact(c,CAP_FIELDS,'HTML19 exclusive capsule fields differ');exact(a,AUTH_FIELDS,'HTML19 authorization fields differ')
    proof=load(proof_raw);l=read_ledger(ledger_raw)
    req(c==capsule_candidate(proof_raw) and type(c['schema_version']) is int and c['schema_version']==1
        and proof['prior_public_hashes']==l['prior_public_hashes'] and proof['target_public_hashes']==l['target_public_hashes'],
        'HTML19 capsule differs from authenticated reviewed proof')
    req(type(a['schema_version']) is int and a['schema_version']==1 and a['authorization_scope']==scope and a['authorized'] is True
        and a['authorized_target_sha']==c['source_sha'] and a['capsule_sha256']==sha(raw),'HTML19 exact owner authorization missing')
    return c
def bind_apply_proof(cap,proof_raw,recaptured_proof,auth,target_revision):
    """Re-capture must equal sealed prior+target; no stale/rebased proof."""
    proof=load(proof_raw)
    req(recaptured_proof==proof and cap==capsule_candidate(proof_raw),'HTML19 recaptured protected plan differs')
    req(COMMIT.fullmatch(auth or '') and COMMIT.fullmatch(target_revision or '') and target_revision!=PRIOR_REV,'HTML19 exact target identity differs')
    return {'prior_pointer':fixed_prior_pointer(),'target_pointer':dict(revision=target_revision,authorization_sha=auth,manifest_sha256=MANIFEST_SHA,
      snapshot_sha256=proof['target_snapshot_sha256'],document_count=498),'source_sha':cap['source_sha'],'protected_review_sha256':sha(proof_raw),
      'prior_public_hashes':proof['prior_public_hashes'],'target_public_hashes':proof['target_public_hashes'],'html_observations_sha256':proof['html_observations_sha256']}
def verify_readback(seal,public,html_observations,ledger_raw,*,rollback=False):
    l=read_ledger(ledger_raw);req(set(public)==set(HOSTS) and public[HOSTS[0]]==public[HOSTS[1]],'HTML19 readback hosts disagree')
    obs=public[HOSTS[0]];p=seal['prior_pointer'] if rollback else seal['target_pointer']; expected=seal['prior_public_hashes'] if rollback else seal['target_public_hashes']
    req(set(obs)==set(l['prior_public_hashes']) and load(obs['release'])==dict(version=PRIOR_WORKER,runtime_revision=p['revision'],runtime_snapshot_sha256=p['snapshot_sha256'],scope='d1-authoritative')
        and all(sha(obs[k])==expected[k] for k in ('canonical','registry','slalom','institutions')),'HTML19 exact readback projection differs')
    if rollback:req(sha(obs['release'])==l['prior_public_hashes']['release'],'HTML19 rollback release bytes differ')
    req(verify_html_observations(l,html_observations)==seal['html_observations_sha256'],'HTML19 sealed HTML proof changed')
