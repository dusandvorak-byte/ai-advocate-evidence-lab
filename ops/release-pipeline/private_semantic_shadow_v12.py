"""V1.2 whole-claim shadow admission, one existing private review pipeline.
This code cannot authorize or publish. Trust callbacks are existing application
transport, not candidate data. No production config, writer or P2 re-admission.
"""
import hashlib,json,re
SHA=re.compile(r'[a-f0-9]{64}\Z');COMMIT=re.compile(r'[a-f0-9]{40}\Z')
ANCHOR_KEYS={'canonical_sha256','worker_version','runtime_revision','snapshot_sha256','validator_sha256','vocabulary_sha256','schema_sha256'}
MAX_BUNDLE=1024**2;MAX_LEDGER=1024**2;MAX_CLAIM=65536;MAX_CLAIMS=500;MAX_RECEIPT=16384;MAX_SOURCE=8*1024**2
# Rejection-only historical fence; existing publisher_r498_* authority is
# untouched and mandatory. This shadow gate can never activate P2.
REVOKED_P2='3bdded8c0cdf13e488c099330f4ed1e5afcfc156a6c23360a33b6b7dfb8af888'
REVOKED_PROOF_RUN=51796498910
REVOKED_PROOF_SHA='dd9be223bd9f5e816ae61d5ee99c5218b507b6677937f08b025107fd98344ea8'
REVOKED_CAPSULE_SHA='a20861c54d07056c6e13601b9ad84d797cd6a550ba78b535c1db0e8e2d55fcf6'
REVOKED_DIGESTS={REVOKED_P2,REVOKED_PROOF_SHA,REVOKED_CAPSULE_SHA}
CLAIM_STATES={'SOURCE_REVIEWED','CANDIDATE','HOLD','CONFLICT','STALE','REJECTED'}
class ShadowHold(ValueError):
 def __init__(self,status,reason):super().__init__(reason);self.status=status;self.reason=reason

def require(ok,reason,status='SHADOW_BLOCKED'):
 if not ok:raise ShadowHold(status,reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def no_floats(x):
 if isinstance(x,float):raise ShadowHold('SHADOW_BLOCKED','FLOAT_FORBIDDEN')
 if isinstance(x,dict):
  for k,v in x.items():no_floats(k);no_floats(v)
 elif isinstance(x,(tuple,list)):
  for v in x:no_floats(v)
def seal(x):
 no_floats(x);return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def validsha(v):return isinstance(v,str) and bool(SHA.fullmatch(v))
def closed(v,keys):return isinstance(v,dict) and set(v)==set(keys.split())
def load(raw,cap):
 require(isinstance(raw,bytes) and 0<len(raw)<=cap,'INPUT_SIZE');require(sha(raw) not in REVOKED_DIGESTS,'OWNER_REVOKED_P2')
 def pairs(seq):
  x={}
  for k,v in seq:require(k not in x,'DUPLICATE_JSON_FIELD');x[k]=v
  return x
 try:return json.loads(raw,object_pairs_hook=pairs,parse_float=lambda _:(_ for _ in ()).throw(ShadowHold('SHADOW_BLOCKED','FLOAT_FORBIDDEN')),parse_constant=lambda _:(_ for _ in ()).throw(ShadowHold('SHADOW_BLOCKED','FLOAT_FORBIDDEN')))
 except ShadowHold:raise
 except (ValueError,TypeError,RecursionError):raise ShadowHold('SHADOW_BLOCKED','INVALID_JSON')
def validanchor(a):
 return isinstance(a,dict) and set(a)==ANCHOR_KEYS and all(validsha(a[k]) for k in ANCHOR_KEYS-{'worker_version','runtime_revision'}) and isinstance(a['worker_version'],str) and bool(re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',a['worker_version'])) and isinstance(a['runtime_revision'],str) and bool(COMMIT.fullmatch(a['runtime_revision']))
def locator_ok(l):
 return closed(l,'schema run_id run_attempt source_commit artifact_id artifact_zip_sha256 ledger_sha256') and l['schema']=='spisovna-v12-review-locator/v1' and all(type(l[k]) is int and l[k]>0 for k in ('run_id','run_attempt','artifact_id')) and isinstance(l['source_commit'],str) and bool(COMMIT.fullmatch(l['source_commit'])) and all(validsha(l[k]) for k in ('artifact_zip_sha256','ledger_sha256'))
def result(status,reason=None,counts=None):
 r={'status':status,'production_authorized':False,'publication_capsule_issued':False,'canonical_mutation':False,'p2_authority':False}
 if reason:r['reason']=reason
 if counts is not None:r['counts']=counts
 return r

def shadow(bundle_raw,*,stage,locator,source_lookup,review_lookup,structural_lookup,fixture_only=False):
 """All-or-nothing diagnostic. No untrusted receipt/anchor argument.
 Source lookup returns authenticated current main/release data & exact source
 bytes; review lookup returns independently verified artifact ledger+reviewer
 receipts (not candidate digest). Structural checker is pinned application code,
 not fixture-uploaded executable; no default. Synthetic tests only may request
 fixture_only. Neither mode can create any production authority.
 """
 try:
  require(stage=='shadow_only','PRODUCTION_STAGE_DENIED');require(locator_ok(locator),'INVALID_LOCATOR','HOLD_REVIEW_GATE');require(locator['run_id']!=REVOKED_PROOF_RUN and locator['ledger_sha256'] not in REVOKED_DIGESTS and locator['artifact_zip_sha256'] not in REVOKED_DIGESTS,'OWNER_REVOKED_P2')
  require(all(callable(f) for f in (source_lookup,review_lookup,structural_lookup)),'TRUSTED_TRANSPORT_MISSING','HOLD_REVIEW_GATE')
  bundle=load(bundle_raw,MAX_BUNDLE);require(closed(bundle,'schema production_authorized owner_approval entries') and bundle['schema']=='spisovna-review-claims/v1.1' and bundle['production_authorized'] is False and bundle['owner_approval'] is None,'V11_BUNDLE_SCOPE')
  entries=bundle['entries'];require(isinstance(entries,list) and 0<len(entries)<=MAX_CLAIMS,'CLAIM_COUNT')
  by={}
  for e in entries:
   require(isinstance(e,dict) and isinstance(e.get('id'),str) and 0<len(e['id'])<=200 and e['id'] not in by,'CLAIM_ID_SET')
   require(len(seal(e))<=MAX_CLAIM and e.get('review_state') in CLAIM_STATES and e.get('production_authorized') is False and e.get('owner_approval') is None,'CLAIM_SCOPE')
   by[e['id']]=e
  source=source_lookup();no_floats(source);require(closed(source,'anchor canonical_raw validator_raw vocabulary_raw schema_raw mode') and validanchor(source['anchor']),'SOURCE_AUTHENTICATION_MISSING','HOLD_REVIEW_GATE')
  mode='fixture_only' if fixture_only else 'protected_private_review';require(source['mode']==mode,'SOURCE_MODE_MISMATCH','HOLD_REVIEW_GATE');a=dict(source['anchor'])
  for field,key in [('canonical_raw','canonical_sha256'),('validator_raw','validator_sha256'),('vocabulary_raw','vocabulary_sha256'),('schema_raw','schema_sha256')]:
   raw=source[field];require(isinstance(raw,bytes) and 0<len(raw)<=MAX_SOURCE and sha(raw)==a[key],'TRUSTED_SOURCE_PIN_MISMATCH','HOLD_SOURCE_CHANGED')
  # Entries keep their source anchor; append-only newer release is still stale.
  require(all(e.get('canonical_sha256')==a['canonical_sha256'] and e.get('runtime_revision')==a['runtime_revision'] for e in entries),'CLAIM_SOURCE_CHANGED','HOLD_SOURCE_CHANGED')
  tr=review_lookup(dict(locator));no_floats(tr);require(closed(tr,'locator mode ledger_raw decision_receipts reviewer_authorities authority_receipts') and tr['locator']==locator and tr['mode']==mode,'REVIEW_ARTIFACT_AUTHENTICATION','HOLD_REVIEW_GATE')
  raw=tr['ledger_raw'];require(isinstance(raw,bytes) and sha(raw)==locator['ledger_sha256'],'REVIEW_LEDGER_DIGEST','HOLD_REVIEW_GATE');ledger=load(raw,MAX_LEDGER)
  require(closed(ledger,'schema stage anchor bundle_sha256 entries production_authorized publication_capsule_issued') and ledger['schema']=='spisovna-independent-claims-ledger/v1.2' and ledger['stage']=='shadow_only' and ledger['production_authorized'] is False and ledger['publication_capsule_issued'] is False,'LEDGER_SCOPE');require(ledger['anchor']==a,'LEDGER_SOURCE_CHANGED','HOLD_SOURCE_CHANGED');require(ledger['bundle_sha256']==sha(bundle_raw),'BUNDLE_WHOLE_HASH')
  le=ledger['entries'];require(isinstance(le,list) and len(le)==len(entries),'EXACT_CLAIM_SET');lb={}
  for l in le:
   require(closed(l,'id claim_sha256 disposition reviewer_id receipt_sha256') and isinstance(l['id'],str) and l['id'] not in lb and validsha(l['claim_sha256']) and validsha(l['receipt_sha256']) and l['disposition'] in ('SOURCE_REVIEWED','HOLD','REJECTED') and isinstance(l['reviewer_id'],str) and 0<len(l['reviewer_id'])<=100,'LEDGER_ENTRY_SHAPE');lb[l['id']]=l
  require(set(lb)==set(by),'EXACT_CLAIM_SET')
  require(all(lb[k]['claim_sha256']==sha(seal(by[k])) for k in by),'WHOLE_CLAIM_HASH')
  rr=tr['decision_receipts'];auth=tr['reviewer_authorities'];ar=tr['authority_receipts'];require(isinstance(rr,dict) and set(rr)==set(by) and isinstance(auth,dict) and isinstance(ar,dict) and set(auth)==set(ar)=={l['reviewer_id'] for l in le},'INDEPENDENT_RECEIPT_SET','HOLD_REVIEW_GATE')
  # Run pinned structural checker only after exact source, artifact and ledger
  # set verification. It returns result for every original claim, not a filter.
  structures=structural_lookup(bundle_raw,{**source,'anchor':dict(a)});no_floats(structures);require(closed(structures,'validator_sha256 vocabulary_sha256 schema_sha256 results') and all(structures[k]==a[k] for k in ('validator_sha256','vocabulary_sha256','schema_sha256')) and isinstance(structures['results'],dict) and set(structures['results'])==set(by),'STRUCTURAL_CHECKER_BINDING','HOLD_REVIEW_GATE')
  counts={'SOURCE_REVIEWED':0,'HOLD':0,'REJECTED':0}
  for k,e in by.items():
   l=lb[k];h=sha(seal(e));require(l['claim_sha256']==h,'WHOLE_CLAIM_HASH');rid=l['reviewer_id'];authority=auth.get(rid);require(closed(authority,'reviewer_id authority_sha256 role independent_from_claim_author mode') and authority['reviewer_id']==rid and validsha(authority['authority_sha256']) and authority['role']=='independent_source_review' and authority['independent_from_claim_author'] is True and authority['mode']==mode,'REVIEWER_NOT_INDEPENDENT','HOLD_REVIEW_GATE')
   authority_raw=ar[rid];require(isinstance(authority_raw,bytes) and sha(authority_raw)==authority['authority_sha256'],'REVIEWER_AUTHORITY_RECEIPT_DIGEST','HOLD_REVIEW_GATE');adr=load(authority_raw,MAX_RECEIPT);require(closed(adr,'schema reviewer_id anchor role independent_from_claim_author mode production_authorized') and adr['schema']=='spisovna-independent-reviewer-authority/v1.2' and adr['reviewer_id']==rid and adr['anchor']==a and adr['role']=='independent_source_review' and adr['independent_from_claim_author'] is True and adr['mode']==mode and adr['production_authorized'] is False,'REVIEWER_AUTHORITY_RECEIPT_BINDING','HOLD_REVIEW_GATE')
   receipt_raw=rr[k];require(isinstance(receipt_raw,bytes) and sha(receipt_raw)==l['receipt_sha256'],'DECISION_RECEIPT_DIGEST','HOLD_REVIEW_GATE');r=load(receipt_raw,MAX_RECEIPT)
   require(closed(r,'schema id claim_sha256 anchor disposition reviewer_id authority_sha256 decision_scope production_authorized') and r['schema']=='spisovna-independent-claim-decision/v1.2' and r['id']==k and r['claim_sha256']==h and r['anchor']==a and r['disposition']==l['disposition'] and r['reviewer_id']==rid and r['authority_sha256']==authority['authority_sha256'] and r['decision_scope']=='private_evidence_meaning_review_only' and r['production_authorized'] is False,'DECISION_RECEIPT_BINDING','HOLD_REVIEW_GATE')
   d=l['disposition'];state=e['review_state'];struct=structures['results'][k]
   require((d=='SOURCE_REVIEWED' and state=='SOURCE_REVIEWED' and struct=='STRUCTURALLY_ADMISSIBLE_REVIEW_ONLY') or (d=='HOLD' and state in ('CANDIDATE','HOLD','CONFLICT','STALE') and struct=='NOT_PROMOTABLE_REVIEW_STATE') or (d=='REJECTED' and state=='REJECTED' and struct in ('INVALID','NOT_PROMOTABLE_REVIEW_STATE')),'DISPOSITION_OR_STRUCTURAL_CONFLICT');counts[d]+=1
  return result('SHADOW_PASS_FIXTURE_ONLY' if fixture_only else 'SHADOW_PASS_PROTECTED_REVIEW_ONLY',counts=counts)
 except ShadowHold as e:return result(e.status,e.reason)
 except Exception:return result('HOLD_REVIEW_GATE','TRUSTED_DEPENDENCY_FAILED')
