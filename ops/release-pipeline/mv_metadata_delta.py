"""Review-only one-record MV transform; no write, no new Publisher.
Protected caller must authenticate source, raw D1, current provider and owner capsule.
"""
import json, hashlib, copy
ID='doc-cz-mv-2026-07-15-mv-108890-3-tp-2026'
LEDGER_SHA='fdfd27133dd5b1631d7efe74c833a504fcd3c7d1b279764caadd1d89907a5de2'
CANONICAL_SHA='093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af'
RECEIPT_SHA='7828e1f0ba99b9e1653e9515a50669609582a189b39808d2e7aef7d052d30655'
FIELDS={'author_cs','author_en','document_type','evidence_note','institution_id','purpose_evidence_v1','recipients','reference','submission_side','submission_side_basis','title_en','user_title'}
def sha(v):return hashlib.sha256(v).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def load(v):
    def pairs(xs):
        d=dict(xs);require(len(d)==len(xs),'duplicate JSON field');return d
    require(len(v)<=16*1024*1024,'input limit')
    return json.loads(v,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
def enc(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def derive(ledger,prior,receipt):
    require(sha(ledger)==LEDGER_SHA and sha(prior)==CANONICAL_SHA and sha(receipt)==RECEIPT_SHA,'exact precedent required')
    d=load(ledger); c=load(prior); r=load(receipt)
    require(d['authorization'] is False and d['document_id']==ID and r['canonical_sha256']==sha(prior) and d['anchor_p1_receipt_sha256']==sha(receipt),'review and production anchor')
    before,after=d['before'],d['proposed_after']
    require(set(d['changed_fields'])==FIELDS=={k for k in before.keys()|after.keys() if (k in before)!=(k in after) or before.get(k)!=after.get(k)},'exact one-row field allowlist')
    require(before['public']==after['public'] and before['id']==after['id']==ID and before['issue_date']==after['issue_date']=='2026-07-15' and after['reference'] is None,'unchanged identity and own reference')
    docs=c['documents']; require(len(docs)==len({x['id'] for x in docs})==498,'exact registry identity')
    i=next(i for i,x in enumerate(docs) if x['id']==ID);require(docs[i]==before,'exact prior MV')
    require(c['live_projection']['counts']=={'total':498,'incoming':255,'outgoing':234,'unclassified':9},'exact predecessor counts')
    out=copy.deepcopy(c);out['documents'][i]=after;out['live_projection']['counts'].update(incoming=254,outgoing=235)
    require(c['documents'][:i]+c['documents'][i+1:]==out['documents'][:i]+out['documents'][i+1:],'unrelated row changed')
    return enc(out)
def derive_protected(ledger,prior_row,receipt,manifest):
    """Pure proof of exact raw predecessor, no caller mutation. Use inside existing review adapter only."""
    r=load(receipt); require(sha(receipt)==RECEIPT_SHA and sha(manifest)==r['manifest_sha256'],'exact protected manifest/receipt')
    old={'revision':r['runtime_revision'],'authorization_sha':r['authorization_sha'],'manifest_sha256':r['manifest_sha256'],'snapshot_sha256':r['runtime_snapshot_sha256'],'document_count':498}
    require(set(prior_row)==set(old)|{'canonical_json','slalom_json'} and all(prior_row[k]==v for k,v in old.items()),'authenticated #553 raw D1 pointer')
    c=prior_row['canonical_json'].encode();s=prior_row['slalom_json'].encode();require(sha(c+b'\0'+s)==old['snapshot_sha256'],'raw D1 bytes pin')
    require(not any(x['document_id']==ID for x in load(s)['rows']),'MV cannot be frozen/native Slalom row')
    require(not any(x['canonical']['id']==ID for x in load(manifest)['documents']),'MV cannot mutate protected public PDF manifest')
    target=derive(ledger,c,receipt)
    return {'canonical':target,'slalom':s,'manifest':manifest},sha(target+b'\0'+s)
GIT_PRIOR_SHA='be76a45de0a629ba6231fa17552f17ec52f4491ac1f08329c4399b46d9859138'
GIT_PRIOR_BLOB='8f9ba429a2d2e89210df845b4cdc161c98f61919'
GIT_PATHS=('data/documents-2026.json','web/data/documents-2026.json')
def git_blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def git_project(ledger,prior,receipt,aliases):
    require(set(aliases)==set(GIT_PATHS),'exact Git alias inventory')
    graw=aliases[GIT_PATHS[0]]
    require(graw==aliases[GIT_PATHS[1]] and sha(graw)==GIT_PRIOR_SHA and git_blob(graw)==GIT_PRIOR_BLOB,'exact prior mirror aliases')
    target=load(derive(ledger,prior,receipt)); before=load(prior);g=load(graw)
    docs=g['documents'];i=next(i for i,d in enumerate(docs) if d['id']==ID)
    require(len(docs)==len({d['id'] for d in docs})==498 and set(d['id'] for d in docs)==set(d['id'] for d in before['documents']),'mirror ID parity')
    require(docs[i]==next(d for d in before['documents'] if d['id']==ID),'mirror exact prior MV')
    docs[i]=next(d for d in target['documents'] if d['id']==ID)
    return json.dumps(g,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n'
