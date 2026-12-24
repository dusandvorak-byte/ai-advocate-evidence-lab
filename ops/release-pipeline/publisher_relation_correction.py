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

# Review-only A11 combined source profile: 64 rows, 108 endpoint hashes, three
# references, 14 distinct new relation pairs, and recipient evidence. It is not
# a generic patch operation; all raw ledger bytes are independently pinned.
# Important: the existing serialized Publisher still denies this source scope.
# A protected proof must bind authoritative D1 and exact receipt, and an exact
# owner authorization / runtime activation successor must be separately reviewed.
A11_COMBINED_SHA='580e7e76a930973d056fe101e5ace13ffc87bac9baf90e34516fee47908f6e05'
A11_COMBINED_RECEIPT_SHA='6d70268c01e57ac472f60b438daf4d3e015f31d8be021a9c117768efa906ba8d'
A11_COMBINED_REVIEW_RUN=51562596523
A11_COMBINED_BASE_PINS={
 'release':'ec27c971c6a060b6e1f0468b89bb8aced1285fb9aa06da6621636c94eb34cb1d',
 'canonical':'165221d9d1c800289814cbabb6a5c1ee2d0eb1e9abfff59bccc0f66d6d9eb93e',
 'registry':'d1a5f94af9979089362ac1f66fabe79d8f34e4c8f89c3c12671abb73b5e4c833',
 'slalom':'498bd8de6ad54b651f4ba6461952b548870b086251e370cefc402f922932e1a8',
 'institutions':'041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',
}
A11_FIELDS={'reference','relations','godot_relation_evidence_v1','recipients'}
A11_STATE_SEMANTICS={'DIRECT_DECISION','DIRECT_RESPONSE','DIRECT_RESPONSE_MULTI','PARTIAL_RESPONSE','PROCEDURAL_STEP','PARTIAL_ROUTING','ROUTING','PROCEDURAL_ACK','RECAPITULATION'}
A11_OWN_SEMANTICS={'PROCEDURAL_REPLY','PROCEDURAL_SUPPLEMENT','REMEDY_SUPPLEMENT','SUPERVISORY_REQUEST','FORMAL_REMEDY','JUDICIAL_CHALLENGE','PROCEDURAL_COMPLAINT','OBJECTION_TO_HANDLING','EVIDENCE_CONTEXT'}

def a11_public_anchor(ledger_raw,receipt_raw,raw):
    """Only the independently observed pre-A10 #483 public predecessor.
    After ANY release, rebind to actual protected successor receipt before
    considering a write; a matching selected row alone cannot authorize it.
    """
    req(digest(ledger_raw)==A11_COMBINED_SHA and digest(receipt_raw)==A11_COMBINED_RECEIPT_SHA,
        'A11 sealed reviewed ledger or prior receipt differs')
    req(set(raw)==set(A11_COMBINED_BASE_PINS) and all(digest(raw[k])==v for k,v in A11_COMBINED_BASE_PINS.items()),
        'A11 stale or mismatched public predecessor; exact rebind required')
    ledger,receipt=load(ledger_raw),load(receipt_raw);state=load(raw['release']);pins=ledger['predecessor']
    req(ledger['schema']=='cannainsider_a11_combined_exact_source_review_v1' and ledger['authority']=='NONE_REVIEW_ONLY'
        and pins['release_run']==A11_COMBINED_REVIEW_RUN and pins['receipt_sha256']==A11_COMBINED_RECEIPT_SHA
        and all(pins[k+'_sha256']==v for k,v in A11_COMBINED_BASE_PINS.items())
        and state['scope']=='d1-authoritative' and state['version']==pins['runtime_version']==receipt['runtime_version']
        and state['runtime_revision']==pins['runtime_revision']==receipt['target_sha']
        and state['runtime_snapshot_sha256']==pins['runtime_snapshot_sha256']
        and receipt['status']=='live_readback_verified' and receipt['changed_documents']==receipt['downloaded_pdfs']==0
        and [h['host'] for h in receipt['hosts']]==list(HOSTS)
        and all(h['registry_count']==ledger['document_count']==492 for h in receipt['hosts']),
        'A11 exact receipt/public predecessor scope differs')
    canonical,unified,slalom,inst=(load(raw[k]) for k in ('canonical','registry','slalom','institutions'))
    c,u=by_id(canonical),by_id(unified)
    req(len(c)==len(u)==492 and set(c)==set(u) and unified['counts']['total']==492
        and len(slalom['rows'])==349 and slalom['filings']==212 and slalom['projection_pending_count']==22,
        'A11 unexpected public register/Slalom identity')
    req(len(ledger['rows'])==64 and len(ledger['endpoints'])==108 and len(ledger['new_relations'])==14
        and len(ledger['references'])==3 and len(ledger['holds']['exact_reference'])==2,
        'A11 unexpected patch scope')
    return ledger,canonical,{i['id'] for i in inst['institutions']}

def a11_exact_review_projection(prior,ledger_raw,receipt_raw,public_raw):
    """Pure local/protected dry-run candidate; returns no authority, no write.
    `prior` is the authoritative registry snapshot, or public canonical for
    local tests. Compare exact selected values and all reviewed endpoint
    identities with the public anchor, preserve every raw-only field.
    """
    ledger,canonical,known=a11_public_anchor(ledger_raw,receipt_raw,public_raw)
    old,pub=by_id(prior),by_id(canonical)
    req(len(old)==len(pub)==492 and list(old)==list(pub),'A11 raw/public registry order or IDs differ')
    endpoints={}
    for e in ledger['endpoints']:
        k=e['id'];req(k in old and k not in endpoints and match(PATH,'/'+e['pdf'])
            and match(SHA,e['sha256']) and all(type(p) is int and p>0 for p in e['pages']),
            'A11 unbound or repeated endpoint')
        for r in (old[k],pub[k]):exact_pdf(r,{'pdf':'/'+e['pdf'],'sha256':e['sha256']})
        for f in ('issue_date','submission_side','document_type','institution_id'):
            req(old[k].get(f)==pub[k].get(f),'A11 raw/public endpoint context differs')
        endpoints[k]=e
    result=copy.deepcopy(prior);new=by_id(result);changes=set()
    for row in ledger['rows']:
        k=row['id'];req(k in endpoints and k not in changes and row['pdf']==endpoints[k]['pdf']
            and row['sha256']==endpoints[k]['sha256'],'A11 row identity differs');changes.add(k)
        seen=set()
        for x in row['changes']:
            f=x['field'];req(f in A11_FIELDS and f not in seen and type(x['before_present']) is bool,
                'A11 unexpected or repeated field');seen.add(f)
            for d in (old[k],pub[k]):
                req((f in d)==x['before_present'] and d.get(f)==x['before'],
                    'A11 exact predecessor field differs or already applied')
            after=copy.deepcopy(x['after']);req(after!=x['before'],'A11 non-change')
            if f=='reference':
                req(old[k]['submission_side']==IN and old[k]['institution_id'] in known and not x['before_present']
                    and isinstance(after,str) and 0<len(after)<=250,'A11 incorrect incoming reference')
            elif f=='recipients':
                req(old[k]['submission_side']==OUT and not x['before_present'] and isinstance(after,list) and after,
                    'A11 incorrect recipient scope')
                seen_actors=set()
                for r in after:
                    actor=r['institution_id'];e=r['recipient_evidence_v1']
                    req(actor in known and actor not in seen_actors and r['role'] in ('primary','copy','through','simultaneous')
                        and e['basis']=='source_page_review' and e['pdf_sha256']==row['sha256']
                        and e['page'] in endpoints[k]['pages']
                        and not any(q in r or q in e for q in ('dispatch','delivery','sent','delivered')),
                        'A11 unbound recipient or transport inference');seen_actors.add(actor)
            elif f=='relations':
                before=x['before'] or []
                req(isinstance(after,list) and len(after)>len(before) and after[:len(before)]==before,
                    'A11 must preserve all existing relations in order')
                for rel in after[len(before):]:req(set(rel)=={'type','target_id'} and rel['type'] in ('reakce_na','souvisi')
                    and rel['target_id'] in endpoints and rel['target_id']!=k,'A11 invalid new relation')
            else:
                req(old[k]['submission_side']==IN and not x['before_present'] and isinstance(after,list) and after,
                    'A11 incorrect semantic annotation scope')
                seen_pairs=set()
                for a in after:
                    related=a['related_id'];field=a['field'];w,o=a['witness'],a['other'];pair=(field,related)
                    req(related in endpoints and old[related]['submission_side']==OUT and pair not in seen_pairs
                        and a['basis']=='source_page_review' and a['semantic'] in (A11_STATE_SEMANTICS if field=='reaction' else A11_OWN_SEMANTICS if field=='remedy' else {})
                        and {w['document_id'],o['document_id']}=={k,related} and w['document_id']!=o['document_id']
                        and w['pdf_sha256']==endpoints[w['document_id']]['sha256'] and o['pdf_sha256']==endpoints[o['document_id']]['sha256']
                        and w['page'] in endpoints[w['document_id']]['pages']
                        and (a['semantic']!='JUDICIAL_CHALLENGE' or w['document_id']==related),
                        'A11 invalid semantic proof, direction, or witness');seen_pairs.add(pair)
            new[k][f]=after
    pairsets=set()
    for p in ledger['new_relations']:
        s,t=p['source']['id'],p['target']['id'];k=frozenset((s,t));req(s in endpoints and t in endpoints and s!=t and k not in pairsets,
            'A11 duplicate or inverse new relation');pairsets.add(k)
        for e in (p['source'],p['target']):
            pin=endpoints[e['id']];req(e['pdf']==pin['pdf'] and e['sha256']==pin['sha256'] and e['page'] in pin['pages'],
                'A11 missing paired source and target evidence')
        for a,b in ((s,t),(t,s)):
            req(old[a].get('relations',[])==pub[a].get('relations',[]) and not any(target(r)==b for r in old[a].get('relations',[])),
                'A11 existing or inverse relation appears in raw predecessor')
        req([r for r in new[s].get('relations',[]) if target(r)==t]==[{'type':p['type'],'target_id':t}]
            and not any(target(r)==s for r in new[t].get('relations',[])),
            'A11 exact single new relation delta differs')
    # Check all changed fields exactly and preserve every other raw and root field.
    req(len(changes)==64 and len(pairsets)==14 and list(new)==list(old),'A11 delta inventory differs')
    return result

def verify_a11_exact_review_delta(prior,candidate,ledger_raw,receipt_raw,public_raw):
    req(a11_exact_review_projection(prior,ledger_raw,receipt_raw,public_raw)==candidate,
        'A11 unexpected unrelated or source-proof delta')
    return 'a11_combined_exact_source_review_only'

A11_COMBINED_PRIOR_MANIFEST_SHA='bbc934e756f04aac7f78abf34c63d8d7ad3fb39d89fc0de5a9b8b1a808688ed9'

def a11_retained_manifest_review(prior,corrected,manifest_raw,ledger_raw,receipt_raw,public_raw):
    """Derive exact retained mirror candidate for a future NEW Worker.
    19 of 64 rows exist in the Worker retained manifest; same-Worker staging
    would silently desynchronize future retire/append checks. Preserve all PDF
    paths, sizes, object keys, prior manifest members, provenance and root keys.
    """
    req(digest(manifest_raw)==A11_COMBINED_PRIOR_MANIFEST_SHA,'stale A11 retained manifest')
    ledger,_,_=a11_public_anchor(ledger_raw,receipt_raw,public_raw)
    verify_a11_exact_review_delta(prior,corrected,ledger_raw,receipt_raw,public_raw)
    prev,new=by_id(prior),by_id(corrected);approved={r['id'] for r in ledger['rows']}
    manifest=load(manifest_raw);output=copy.deepcopy(manifest);ids=set();changed=set()
    strip_origin=lambda r:{k:v for k,v in r.items() if k!='publication_origin'}
    req(len(manifest['documents'])==99,'unexpected A11 retained manifest membership')
    for old_entry,entry in zip(manifest['documents'],output['documents']):
        k=entry['canonical']['id'];req(k in prev and k not in ids and strip_origin(prev[k])==old_entry['canonical'],
            'retained A11 manifest differs from authoritative prior: '+k);ids.add(k)
        if k in approved:
            entry['canonical']=strip_origin(new[k]);changed.add(k)
        else:req(entry==old_entry,'unexpected unrelated manifest change')
        req({f:v for f,v in entry.items() if f!='canonical'}=={f:v for f,v in old_entry.items() if f!='canonical'}
            and entry['canonical']['public']==old_entry['canonical']['public'],
            'A11 manifest object or PDF identity changed')
    req(len(changed)==19 and changed==ids&approved,'A11 exact 19 retained mirror delta differs')
    return output
