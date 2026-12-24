"""Pure local candidate for the existing Publisher's relation metadata lane.

No protected authorization is granted here. Production verify_capsule rejects
this candidate until source evidence + authoritative dry-run are approved.
"""
import copy
import hashlib
import json
import re
from urllib.parse import urlparse

REVIEW_SHA='048358cc9271d530405c7ce8be5977b198e5c88ae251bb442160016c6a4209c2'
RECEIPT_SHA='991b2e717274308b2fcf2bd36c80d039b11548e629d972c7576f40357103b6eb'
STATE_RECEIPT_SHA='49ad93182010d0180af6434d3033b9e4d8ca79d357ce94918c50ff2695e4b8c4'
STATE_RECEIPT_RUN=51230787311
BASE_COUNT=462
RECEIPT_RUN=51234190200
REVIEW_STATUS='SOURCE_PAGE_PROOFS_REVIEWED_HOLD_PROTECTED_D1_AND_OWNER_APPROVAL'
HOSTS=('https://cannainsider.eu','https://www.cannainsider.eu')
ID=re.compile(r'doc-[a-z0-9-]+')
SHA=re.compile(r'[0-9a-f]{64}')
COMMIT=re.compile(r'[0-9a-f]{40}')
VERSION=re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
PATH=re.compile(r'/documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+[.]pdf')
TYPES={'reakce_na','reacts_to','souvisi'}
BASE_KEYS={'schema_version','source_sha','prior_release_sha','prior_worker_version','documents','relation_corrections'}

def req(ok, why):
    if not ok: raise ValueError(why)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def match(rx,x):return isinstance(x,str) and rx.fullmatch(x) is not None
def unique(pairs):
    out={}
    for k,v in pairs:
        req(k not in out,'duplicate JSON key');out[k]=v
    return out
def load(raw):
    req(isinstance(raw,bytes) and 0<len(raw)<=32*1024*1024,'invalid proof bytes')
    return json.loads(raw,object_pairs_hook=unique)
def encode(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
def by_id(c):
    req(isinstance(c,dict) and isinstance(c.get('documents'),list),'invalid canonical registry')
    out={}
    for x in c['documents']:
        k=x.get('id');req(match(ID,k) and k not in out,'invalid duplicate document ID');out[k]=x
    return out
def target(rel):
    req(isinstance(rel,dict),'invalid predecessor relation')
    left,right=rel.get('target_id'),rel.get('target')
    req(not left or not right or left==right,'ambiguous existing relation target')
    return left or right
def exact_pdf(d,p):
    x=d.get('public');req(isinstance(x,dict) and d.get('release_excluded') is not True
       and x.get('pdf')==p['pdf'][1:] and x.get('sha256')==p['sha256'],'exact endpoint identity differs')

OUT='outgoing_from_user_or_alliance'
IN='incoming_from_state_or_public_institution'
# Exact reviewed semantic combinations, not a general inference rule.
ALLOWED={
 ('responds_to','reakce_na',OUT,IN),
 ('responds_to','reacts_to',IN,OUT),
 ('refers_to','souvisi',OUT,OUT),
 ('challenges','reakce_na',OUT,IN),
}
def validate_classification(ledger, public_prior, raw_prior=None):
 """Check eight typed reviewed directions against actual submission_side.
 Never derive actor identity from institution_id, never infer case membership,
 delivery, event occurrence, or new relations from text search."""
 public=by_id(public_prior);raw=by_id(raw_prior) if raw_prior is not None else public
 req(set(public)==set(raw),'raw/public document identities differ')
 req(ledger['scope']['append']==7 and ledger['scope']['replace']==1
         and len(ledger['proposals'])==8,'not the reviewed eight relations')
 results=[];seen=set()
 for p in ledger['proposals']:
  s,t=p['source_id'],p['target_id'];r=p['canonical_relation'];semantic=p['semantic_v11']
  req(s in public and t in public and s!=t and r.get('target_id')==t,
          'exact target identity differs')
  req((s,t) not in seen and (t,s) not in seen,'duplicate or inverse reviewed relation')
  seen.add((s,t));ss,ts=(public[k].get('submission_side') for k in (s,t))
  req((semantic,r['type'],ss,ts) in ALLOWED,'citation/response/direction conflict')
  for k,side in ((s,ss),(t,ts)):
   req(raw[k].get('submission_side')==side,'raw/public direction conflict')
  for name,side in [('source_direction',ss),('target_direction',ts)]:
   # R81-02 originally omitted these ledger fields. They are emitted in the
   # review result from exact canonical metadata, not guessed from a court name.
   req(name not in p or p[name]==side,'review direction disagrees with canonical metadata')
  req(p.get('authorization')=='REVIEW_ONLY_NOT_APPROVED_FOR_WRITE','review is not publication authorization')
  req(len(p['evidence'])==2,'missing source/target proof')
  for k,e in zip((s,t),p['evidence']):
   pdf=public[k].get('public') or {};raw_pdf=raw[k].get('public') or {}
   req(e.get('id')==k and e.get('url')=='https://cannainsider.eu/'+(pdf.get('pdf') or '')
       and pdf.get('pdf') and e.get('sha256')==pdf.get('sha256')==raw_pdf.get('sha256')
       and pdf.get('pdf')==raw_pdf.get('pdf') and e.get('both_hosts_exact') is True
       and type(e.get('page')) is int and e['page']>0 and e.get('verbatim_quote')
       and e.get('quote_status') in ('EXACT_TEXT_VERIFIED','VISUALLY_VERIFIED_BY_INDEPENDENT_REVIEWER'),
       'missing/conflicting PDF, page, or unverified OCR')
  # A textual statement that a complaint was filed, fee paid, or addressed is
  # not itself independent proof of event occurrence. These are relation claims
  # only, not a derived event, person, membership, or submission receipt.
  results.append({'proposal_id':p['proposal_id'],'source_id':s,'target_id':t,
     'source_direction':ss,'target_direction':ts,'canonical_type':r['type'],'semantic_v11':semantic,
     'evidence_status':'verified_source_page','editorial_status':'reviewed_proposal',
     'owner_authorization_status':'not_granted','publication_status':'not_published_by_this_review',
     'assertion_scope':(
       'participant_reference_not_court_filing_proof' if semantic=='refers_to' else
       'document_identifies_challenged_decision_not_procedural_receipt' if semantic=='challenges' else
       'institution_document_response_only' if ss==IN else
       'participant_document_response_not_independent_event_proof'),
     'event_delivery_case_role_inference':False})
 return results


def reviewed_corrections(ledger_raw,receipt_raw):
    req(digest(ledger_raw)==REVIEW_SHA and digest(receipt_raw)==RECEIPT_SHA,'sealed review or receipt differs')
    ledger,receipt=map(load,(ledger_raw,receipt_raw));pins=ledger['pins']
    req(ledger['status']==REVIEW_STATUS and ledger['authority']=='NONE_REVIEW_ONLY'
        and pins['receipt_sha256']==RECEIPT_SHA and receipt['status']=='live_readback_verified'
        and pins['receipt_run']==RECEIPT_RUN and pins['state_receipt_sha256']==STATE_RECEIPT_SHA
        and pins['state_receipt_run']==STATE_RECEIPT_RUN and receipt['baseline_sha']==receipt['target_sha']
        and receipt['changed_documents']==receipt['downloaded_pdfs']==0
        and receipt['runtime_version']==pins['worker'] and receipt['target_sha']==pins['revision']
        and [h['host'] for h in receipt['hosts']]==list(HOSTS)
        and all(h['registry_count']==ledger['scope']['documents']==BASE_COUNT for h in receipt['hosts']),
        'review anchor differs')
    by_source={};proofs={};seen=set();count={'append':0,'replace':0}
    for p in ledger['proposals']:
        s,t=p['source_id'],p['target_id'];op=p['operation'];rel=p['canonical_relation']
        req(match(ID,s) and match(ID,t) and s!=t and (s,t) not in seen and (t,s) not in seen
            and op in count and rel=={'type':rel.get('type'),'target_id':t}
            and rel['type'] in TYPES and p['authorization']=='REVIEW_ONLY_NOT_APPROVED_FOR_WRITE',
            'invalid directed operation')
        seen.add((s,t));count[op]+=1;entry={'operation':op,'relation':rel}
        if op=='replace':
            req(p['prior_relation']=={'type':'souvisí','target_id':t} and rel['type']=='reakce_na',
                'invalid type replacement');entry['prior_relation']=p['prior_relation']
        by_source.setdefault(s,[]).append(entry)
        req(len(p['evidence'])==2,'missing endpoint proof')
        for k,e in zip((s,t),p['evidence']):
            u=urlparse(e['url']);path=u.path
            pages=e.get('pages',[e.get('page')])
            req(k==e['id'] and u.scheme=='https' and u.netloc=='cannainsider.eu' and not u.params
                and not u.query and not u.fragment and match(PATH,path)
                and all(part not in ('.','..') for part in path.split('/'))
                and match(SHA,e['sha256']) and isinstance(pages,list) and pages
                and all(type(n) is int and n>0 for n in pages)
                and e.get('both_hosts_exact') is True and e.get('fresh_readback_sha256')==pins['fresh_pdf_readback_sha256']
                and e.get('quote_status') in {'EXACT_TEXT_VERIFIED','VISUALLY_VERIFIED_BY_INDEPENDENT_REVIEWER'}
                and isinstance(e.get('verbatim_quote'),str) and 0<len(e['verbatim_quote'])<=300,'invalid exact endpoint proof')
            item={'id':k,'pdf':path,'sha256':e['sha256']}
            req(k not in proofs or proofs[k]==item,'conflicting endpoint proofs');proofs[k]=item
    req(count=={'append':7,'replace':1} and len(by_source)==5,'unexpected reviewed operation count')
    return {'relation_review_sha256':REVIEW_SHA,'prior_receipt_sha256':RECEIPT_SHA,
            'state_receipt_sha256':STATE_RECEIPT_SHA,'state_receipt_run':STATE_RECEIPT_RUN,
            'base_canonical_sha256':pins['canonical_sha256'],'base_registry_sha256':pins['api_sha256'],
            'base_slalom_sha256':pins['slalom_sha256'],'base_release_sha256':pins['release_body_sha256'],
            'base_snapshot_sha256':pins['snapshot_sha256'],'source_readback_sha256':pins['fresh_pdf_readback_sha256'],
            'document_count':BASE_COUNT,'corrections':[{**proofs[k],'operations':v} for k,v in by_source.items()],
            'endpoint_proofs':sorted(proofs.values(),key=lambda x:x['id']),'review_only':True}

def validate_state_receipt(ledger_raw,receipt_raw,state_receipt_raw):
    """Web-only #420 authentic receipt binds active Worker; #418 authentic
    receipt binds the unchanged authoritative D1 snapshot. Neither is edited."""
    rec=reviewed_corrections(ledger_raw,receipt_raw);latest=load(receipt_raw);state=load(state_receipt_raw)
    req(digest(state_receipt_raw)==STATE_RECEIPT_SHA==rec['state_receipt_sha256']
        and state['status']=='live_readback_verified'
        and state['target_sha']==latest['baseline_sha']==latest['target_sha']
        and state['runtime_snapshot_sha256']==rec['base_snapshot_sha256']
        and state['registry_sha256']==rec['base_registry_sha256']
        and [h['host'] for h in state['hosts']]==list(HOSTS)
        and all(h['registry_count']==rec['document_count'] for h in state['hosts']),
        'exact authentic state receipt chain differs')
    return state

def validate_preview_capsule(cap,ledger_raw,receipt_raw):
    rec=reviewed_corrections(ledger_raw,receipt_raw);receipt=load(receipt_raw)
    req(type(cap) is dict and set(cap)==BASE_KEYS and type(cap['schema_version']) is int
        and cap['schema_version']==1 and cap['documents']==[] and match(COMMIT,cap['source_sha'])
        and cap['prior_release_sha']==receipt['target_sha'] and cap['prior_worker_version']==receipt['runtime_version']
        and cap['relation_corrections']==rec,'mixed, stale, or unreviewed relation capsule')
    return rec

def capsule_for_review(source_sha,ledger_raw,receipt_raw):
    receipt=load(receipt_raw)
    cap={'schema_version':1,'source_sha':source_sha,'prior_release_sha':receipt['target_sha'],
        'prior_worker_version':receipt['runtime_version'],'documents':[],
        'relation_corrections':reviewed_corrections(ledger_raw,receipt_raw)}
    validate_preview_capsule(cap,ledger_raw,receipt_raw);return cap

def public_anchor(cap,registry_raw,canonical_raw,ledger_raw,receipt_raw):
    rec=validate_preview_capsule(cap,ledger_raw,receipt_raw)
    req(digest(registry_raw)==rec['base_registry_sha256'] and digest(canonical_raw)==rec['base_canonical_sha256'],
        'stale public anchor; exact review must be rebased')
    return load(canonical_raw)

def corrected_registry(cap,prior,public_prior,ledger_raw,receipt_raw):
    """Project a raw authoritative snapshot or public canonical from the exact
    reviewed public predecessor; selected raw relations must exactly agree.
    Other fields, including raw-only origin metadata, remain untouched."""
    rec=validate_preview_capsule(cap,ledger_raw,receipt_raw);old=by_id(prior);pub=by_id(public_prior)
    req(len(old)==len(pub)==rec['document_count'] and set(old)==set(pub),'registry identities differ')
    for ep in rec['endpoint_proofs']:
        k=ep['id'];req(k in old,'endpoint missing');exact_pdf(old[k],ep);exact_pdf(pub[k],ep)
    validate_classification(load(ledger_raw),public_prior,prior)
    result=copy.deepcopy(prior);new=by_id(result)
    for patch in rec['corrections']:
        k=patch['id'];req(('relations' in old[k])==('relations' in pub[k])
            and old[k].get('relations',[])==pub[k].get('relations',[]),'raw/public predecessor relation differs')
        cur=copy.deepcopy(old[k].get('relations',[]));req(isinstance(cur,list),'relations not list')
        for op in patch['operations']:
            rel=op['relation'];t=rel['target_id'];hits=[i for i,x in enumerate(cur) if target(x)==t]
            req(not any(target(x)==k for x in old[t].get('relations',[])),'reverse pair already exists')
            if op['operation']=='replace':
                req(len(hits)==1 and cur[hits[0]]==op['prior_relation'],'exact predecessor relation missing')
                cur[hits[0]]=rel
            else:
                req(not hits,'duplicate existing pair');cur.append(rel)
        new[k]['relations']=cur
    return result

def verify_exact_delta(cap,prior,target_registry,public_prior,ledger_raw,receipt_raw):
    req(corrected_registry(cap,prior,public_prior,ledger_raw,receipt_raw)==target_registry,
        'unexpected relation-only registry delta')
    return 'relation_metadata_review_only'
