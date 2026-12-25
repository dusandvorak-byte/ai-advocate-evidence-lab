"""One exact #544 successor review. No provider, Git or release writes.
Only the pinned public reviewed P1 edges and verified purpose components.
A separate protected Worker-first apply is required for retained mirror changes.
"""
import copy, hashlib, json, re
PRIOR_RUN=51769016622
PRIOR_RECEIPT_SHA='3ef24cf2f5a9e64c8e34f5f8e2a3d09b4ae0ce8d8569494091d1a28a78435751'
PRIOR_MANIFEST_SHA='5919fc3c9a5005d7c4a60bc9a39eccb8b0cee723e892fdd1994fca8f90753b00'
PRIOR_WORKER='e6359bcf-dc24-40ce-b877-db2375b28ca0'
PRIOR_REV='161bdd9a73cfc43ffcd6f575e403f58a97647ca7'
PRIOR_MODULE='e1aa7f98bf04a0f775c1282cb55066bcfb09e2640a7ce197127758961ede9832'
PRIOR_SNAPSHOT='52c4456af04034fd7b2ff2f18d417ce856a4fdb940f88ce55e6722f579b8bdeb'
# #544 is Worker-only: D1 still refers to #540 historical authorization/manifest.
D1_AUTH='1877c57fae64b549cf6f3444156391c464d81ec3'
D1_MANIFEST='6c21bf952ee0debd3fe12d3057e03806ecafe3562e882bcb2a6481f3eff5161d'
CORE_SHA='2d8fc2f25102defa0eb2fbf175bd07217d0d6321f9f9c79d852398b60a23a3ea'
PURPOSE_SHA='862c5c7af7d4f3ecae04015d0b9d01f59233b6cf6db8fd57e414f9313c7c1298'
CITATION_SHA='3bdded8c0cdf13e488c099330f4ed1e5afcfc156a6c23360a33b6b7dfb8af888'
PUBLIC_HASHES=dict(release='aa6aea9b7c13a1b8d57fff92cdf2faaca0dff7fbb9cd2eccc7063377a047967a',canonical='bb0a6cb5a2385b50efc87a94a0035e7dbe8b0caad324ff4278748f7d1e52055e',registry='386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed',slalom='20ef01d9e3a4065e4c1b9e39012b858952e713f4e98a6503a8d37c9dd451ce23',institutions='041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65')
HOSTS=('https://cannainsider.eu','https://www.cannainsider.eu')
OUT='outgoing_from_user_or_alliance';INC='incoming_from_state_or_public_institution'
SHA=re.compile(r'[a-f0-9]{64}\Z')
OWN={'PROCEDURAL_REPLY','PROCEDURAL_SUPPLEMENT','REMEDY_SUPPLEMENT','SUPERVISORY_REQUEST','FORMAL_REMEDY','JUDICIAL_CHALLENGE','PROCEDURAL_COMPLAINT','OBJECTION_TO_HANDLING','EVIDENCE_CONTEXT'}
STATE={'DIRECT_DECISION','DIRECT_RESPONSE','DIRECT_RESPONSE_MULTI','PARTIAL_RESPONSE','PROCEDURAL_STEP','PARTIAL_ROUTING','ROUTING','PROCEDURAL_ACK','RECAPITULATION'}
def req(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(a):return json.dumps(a,ensure_ascii=False,separators=(',',':')).encode()
def unique(pairs):
    out={}
    for k,v in pairs:
        req(k not in out,'duplicate JSON key');out[k]=v
    return out
def load(raw):return json.loads(raw,object_pairs_hook=unique)
def index(a):
    rows=a['documents'];d={x['id']:x for x in rows};req(len(d)==len(rows)==498,'canonical identity');return d
def ids(a):
    rows=a;d={x['id']:x for x in rows};req(len(d)==len(rows),'duplicate identity');return d
def target(r):return r.get('target_id') or r.get('target')
def check_endpoint(d,p):
    req(d.get('release_excluded') is not True and d['id']==p['id'] and
        d['public']['pdf']==p['pdf'] and d['public']['sha256']==p['sha256'] and
        isinstance(p['sha256'],str) and SHA.fullmatch(p['sha256']) and
        d.get('submission_side')==p['submission_side'] and d['document_type']==p['document_type'] and
        d.get('issue_date')==p['issue_date'] and type(p['pages']) is int and p['pages']>0,'endpoint identity changed')
    actual=d['public'].get('source_public_page_count')
    req(actual is None or actual==p['pages'],'endpoint page count changed')

def relation_projection(prior,ledger_raw,stage='core'):
    """Both stages are evidence projections. Citation stage is *never* admitted by protected P1."""
    pin,stage_name,count,endpoint_count,changed_count,annotations=(
        (CORE_SHA,'P1_CORE',58,85,72,36) if stage=='core' else
        (CITATION_SHA,'P2_DOCUMENTARY_CITATION_REVIEW_ONLY',438,229,154,0) if stage=='citation' else
        (None,None,None,None,None,None))
    req(pin is not None and sha(ledger_raw)==pin,'ledger exact digest differs')
    l=load(ledger_raw);req(l['authority']=='NONE_REVIEW_ONLY' and l['stage']==stage_name
      and l['prior_run']==PRIOR_RUN and l['prior_receipt_sha256']==PRIOR_RECEIPT_SHA
      and l['prior_canonical_sha256']==PUBLIC_HASHES['canonical'] and l['prior_worker_version']==PRIOR_WORKER
      and l['prior_runtime_revision']==PRIOR_REV and l['prior_snapshot_sha256']==PRIOR_SNAPSHOT and l['prior_manifest_sha256']==PRIOR_MANIFEST_SHA,
      'ledger predecessor differs')
    before=index(prior);result=copy.deepcopy(prior);out=index(result)
    endpoints=ids(l['endpoints']);req(len(endpoints)==endpoint_count and len(l['edges'])==count,'exact edge scope')
    for k,p in endpoints.items():req(k in before,'missing endpoint');check_endpoint(before[k],p)
    pairs=set();changed=set();annotation_count=0
    for edge in l['edges']:
        s,t,typ=edge['source'],edge['target'],edge['type']
        req(s in endpoints and t in endpoints and s!=t and (s,t) not in pairs and (t,s) not in pairs,'duplicate or inverse proposal');pairs.add((s,t))
        for a,b in ((s,t),(t,s)):
            req(not any(target(r)==b for r in out[a].get('relations',[])),'existing or inverse edge')
        ev={}
        for e in edge['evidence']:
            k=e['id'];req(k in (s,t),'unexpected witness identity');ev.setdefault(k,e)
            p=endpoints[k];req(e['pdf']==p['pdf'] and e['sha256']==p['sha256'] and type(e['page']) is int and 1<=e['page']<=p['pages'],'source page pin')
        req(set(ev)=={s,t},'paired source evidence')
        req(typ in ({'reakce_na','navazuje_na'} if stage=='core' else {'odkazuje_na'}),'wrong relation type')
        out[s].setdefault('relations',[]).append({'type':typ,'target_id':t});changed.add(s)
        g=edge['godot']
        if stage=='citation':
            req(g is None,'citation cannot be a reply/remedy')
            # Review-only compact explicit proof for the future citation UI.
            # No free-text excerpt is exposed; both endpoint hashes are pinned.
            out[s].setdefault('document_relation_evidence_v1',[]).append({'target_id':t,'type':typ,'basis':'source_page_review','source_page':ev[s]['page'],'target_page':ev[t]['page'],'source_sha256':ev[s]['sha256'],'target_sha256':ev[t]['sha256']})
        if g is None:
            req(typ!='reakce_na','response missing typed annotation');continue
        req(stage=='core' and typ=='reakce_na','untyped cross-side edge')
        k,v=g['state_id'],g['value'];own=t if k==s else s
        req(k in (s,t) and out[k]['submission_side']==INC and out[own]['submission_side']==OUT and out[k]['document_type']=='state_record'
            and v['basis']=='source_page_review' and v['related_id']==own and v['field']==('reaction' if k==s else 'remedy')
            and v['semantic'] in (STATE if v['field']=='reaction' else OWN),'cross-side semantics')
        w,o=v['witness'],v['other']
        req(w=={'document_id':s,'pdf_sha256':ev[s]['sha256'],'page':ev[s]['page']} and o=={'document_id':t,'pdf_sha256':ev[t]['sha256']},'annotation witness direction')
        old=out[k].setdefault('godot_relation_evidence_v1',[])
        req(len(old)<200 and not any(a['field']==v['field'] and a['related_id']==own for a in old),'existing typed annotation')
        old.append(copy.deepcopy(v));changed.add(k);annotation_count+=1
    req(len(changed)==changed_count and annotation_count==annotations and list(out)==list(before),'exact delta inventory')
    fields={'relations','godot_relation_evidence_v1'} if stage=='core' else {'relations','document_relation_evidence_v1'}
    require_delta(prior,result,changed,fields)
    return result,changed

def require_delta(before,after,changed,fields):
    old,new=index(before),index(after)
    req(list(old)==list(new) and {k:v for k,v in before.items() if k!='documents'}=={k:v for k,v in after.items() if k!='documents'},'root or order drift')
    req({k for k in old if old[k]!=new[k]}==changed,'unrelated record drift')
    for k in changed:
        req({f:v for f,v in old[k].items() if f not in fields}=={f:v for f,v in new[k].items() if f not in fields},'unrelated metadata drift')

def purpose_projection(prior,ledger_raw):
    req(sha(ledger_raw)==PURPOSE_SHA,'purpose ledger digest differs')
    l=load(ledger_raw);req(l['authorization'] is False and l['prior_run']==PRIOR_RUN and l['prior_worker_version']==PRIOR_WORKER and
        l['prior_runtime_revision']==PRIOR_REV and l['prior_canonical_sha256']==PUBLIC_HASHES['canonical'],'purpose predecessor differs')
    old=index(prior);out=copy.deepcopy(prior);new=index(out);seen=set();count=0
    hold={x['id'] for x in l['holds']};req(len(hold)==4,'purpose hold inventory')
    for row in l['changes']:
        k=row['id'];d=old[k];v=row['value']
        req(k not in seen and k not in hold and row['expected_absent']=='purpose_evidence_v1' and 'purpose_evidence_v1' not in d and d.get('release_excluded') is not True and
            d['document_type']==row['document_type'] and d['public']['pdf']==row['public_pdf'] and d['public']['sha256']==row['pdf_sha256']==v['pdf_sha256'] and v['basis']=='source_page_review','purpose exact identity')
        c=v['components'];req(isinstance(c,list) and 1<=len(c)<=12,'purpose components')
        for q in c:
            req(set(q)=={'type','subtype','label_cs','page'} and all(isinstance(q[a],str) and 0<len(q[a])<=250 for a in ('type','subtype','label_cs'))
              and type(q['page']) is int and q['page']>0 and (d['public'].get('source_public_page_count') is None or q['page']<=d['public']['source_public_page_count']),'purpose source page')
        new[k]['purpose_evidence_v1']=copy.deepcopy(v);count+=len(c);seen.add(k)
    req(len(seen)==123 and count==174,'exact purpose inventory')
    require_delta(prior,out,seen,{'purpose_evidence_v1'})
    return out,seen

def manifest_projection(prior,after,manifest_raw,changed):
    req(sha(manifest_raw)==PRIOR_MANIFEST_SHA,'exact retained manifest differs')
    m=load(manifest_raw);output=copy.deepcopy(m);old,new=index(prior),index(after)
    entries=ids([x['canonical'] for x in m['documents']]);req(len(entries)==105,'retained inventory')
    def strip(d):return {k:v for k,v in d.items() if k!='publication_origin'}
    req(all(strip(old[k])==d for k,d in entries.items()),'retained source drift')
    for original,item in zip(m['documents'],output['documents']):
        k=item['canonical']['id']
        if k in changed:item['canonical']=strip(new[k])
        req({f:v for f,v in original.items() if f!='canonical'}=={f:v for f,v in item.items() if f!='canonical'} and original['canonical']['public']==item['canonical']['public'],'retained PDF/object identity changed')
    req({k:v for k,v in m.items() if k!='documents'}=={k:v for k,v in output.items() if k!='documents'},'manifest root drift')
    return (json.dumps(output,ensure_ascii=False,indent=2)+'\n').encode(),len(changed&set(entries))

def project(core,purpose,canonical_raw,manifest_raw):
    req(sha(canonical_raw)==PUBLIC_HASHES['canonical'],'exact canonical predecessor differs')
    prior=load(canonical_raw);a,rs=relation_projection(prior,core);b,ps=purpose_projection(a,purpose)
    changed=rs|ps;req(len(changed)==169 and len(rs&ps)==26,'combined changed row inventory')
    require_delta(prior,b,changed,{'relations','godot_relation_evidence_v1','purpose_evidence_v1'})
    m,n=manifest_projection(prior,b,manifest_raw,changed);req(n==30,'exact retained impact differs')
    return enc(b),m,changed,n

def protected_review(*,receipt_raw,manifest_raw,prior_row,public,core,purpose):
    req(sha(receipt_raw)==PRIOR_RECEIPT_SHA,'verified #544 receipt bytes differ');r=load(receipt_raw)
    req(r['status']=='live_readback_verified' and r['runtime_version']==PRIOR_WORKER and r['target_sha']==PRIOR_REV and r['runtime_module_sha256']==PRIOR_MODULE and r['manifest_sha256']==PRIOR_MANIFEST_SHA and r['changed_documents']==0,'#544 receipt metadata differs')
    req(set(public)==set(HOSTS) and public[HOSTS[0]]==public[HOSTS[1]],'bilateral public drift')
    obs=public[HOSTS[0]];req(set(obs)==set(PUBLIC_HASHES) and all(sha(obs[k])==v for k,v in PUBLIC_HASHES.items()),'public predecessor bytes differ')
    expected={'revision':PRIOR_REV,'authorization_sha':D1_AUTH,'manifest_sha256':D1_MANIFEST,'snapshot_sha256':PRIOR_SNAPSHOT,'document_count':498}
    req(set(prior_row)==set(expected)|{'canonical_json','slalom_json'} and all(prior_row[k]==v for k,v in expected.items()),'D1 exact pointer differs')
    c=prior_row['canonical_json'].encode();s=prior_row['slalom_json'].encode()
    req(sha(c+b'\0'+s)==PRIOR_SNAPSHOT and c==obs['canonical'],'raw D1 exact snapshot or public projection differs')
    canonical,manifest,changed,n=project(core,purpose,c,manifest_raw)
    return {'status':'r498_read_only_review_verified','production_authority':False,'prior_run':PRIOR_RUN,'prior_worker_version':PRIOR_WORKER,'prior_snapshot_sha256':PRIOR_SNAPSHOT,
      'prior_receipt_sha256':PRIOR_RECEIPT_SHA,'prior_manifest_sha256':PRIOR_MANIFEST_SHA,'core_ledger_sha256':CORE_SHA,'purpose_ledger_sha256':PURPOSE_SHA,
      'target_snapshot_sha256':sha(canonical+b'\0'+s),'target_canonical_sha256':sha(canonical),'target_manifest_sha256':sha(manifest),'target_manifest_size':len(manifest),
      'document_count':498,'relations':58,'godot_annotations':36,'purpose_records':123,'purpose_components':174,'changed_records':len(changed),'retained_changed_records':n,
      'worker_first_required':True,'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0},manifest
