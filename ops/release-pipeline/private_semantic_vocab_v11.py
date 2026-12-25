"""Narrow exact R498 semantic vocabulary review; not a classifier or publisher.
Versioned six-claim scope. Existing private_semantic_review v1 and graph
semantic_identity_v2 checks remain mandatory where applicable. No citations
admitted through this route. No production authorization or raw text output.
"""
import json
from pathlib import Path

VOCAB_SHA='4f1db053d18a9089908865b220b5055382595a305d60a4a74d4e7e5af20b5bd1'
PINS_SHA='23eda0e2fa01d40eb9c17e706b04542ce3d8f9d6d000229567bc4485db35129d'
CANONICAL_SHA='093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af'
GRAPH_V2_SHA='ef0f33a5f551a0af0029849e991d9f596bed5bc4efd81b3b7270e3ca9a3903dc'
SCHEMA='spisovna-v11-exact-review/v1'
MAX_CLAIM_BYTES=65536;MAX_VOCAB_BYTES=100000;MAX_CANONICAL_BYTES=8*1024*1024;MAX_RULE_BYTES=32768;MAX_WITNESSES=16
LABELS={
 'context_related_document':('Dokumentárně souvisí','Documentary context'),
 'challenges':('Napadá rozhodnutí','Challenges decision'),
 'infoResponse:information_provision':('Poskytnutí informace','Provision of information'),
 'information_refusal_appeal':('Odvolání proti odmítnutí informace','Appeal against refusal of information'),
 'procedural_request_notice':('Výzva k procesnímu úkonu','Request for procedural action'),
 'procedural_motion':('Procesní návrh','Procedural motion'),
}

def bounded_json(raw, maxlen, v1):
    v1.req(isinstance(raw,bytes) and 0<len(raw)<=maxlen,'V11_INPUT_SIZE')
    def no_dupes(items):
        ret={}
        for k,v in items:
            v1.req(k not in ret,'V11_DUPLICATE_JSON_KEY');ret[k]=v
        return ret
    try:return json.loads(raw,object_pairs_hook=no_dupes,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('constant')))
    except (ValueError,TypeError,RecursionError) as e:raise v1.ReviewHold('V11_JSON_SHAPE') from e

def endpoint_key(e, page_count, v1):
    v1.req(v1.keys(e,'kind record_id page_from page_to') and e['kind'] in ('document','component') and isinstance(e['record_id'],str) and 0<len(e['record_id'])<=200,'V11_ENDPOINT_SHAPE')
    a,b=e['page_from'],e['page_to'];v1.req(type(a) is int and type(b) is int and type(page_count) is int and 1<=a<=b<=page_count<=v1.MAX_PAGES,'V11_COMPONENT_RANGE')
    if e['kind']=='document':v1.req(a==1 and b==page_count,'V11_DOCUMENT_RANGE')
    # Identity is record plus pages, not an arbitrary component alias. Partial
    # component scope remains future review-only; no unsupported adoption.
    return(e['record_id'],a,b)

def source_rows(canonical_raw,v1):
    v1.req(isinstance(canonical_raw,bytes) and 0<len(canonical_raw)<=MAX_CANONICAL_BYTES and v1.sha(canonical_raw)==CANONICAL_SHA,'V11_REANCHOR_REQUIRED')
    c=bounded_json(canonical_raw,MAX_CANONICAL_BYTES,v1);docs=c.get('documents') if isinstance(c,dict) else None
    v1.req(isinstance(docs,list) and len(docs)==498 and all(isinstance(d,dict) and isinstance(d.get('id'),str) for d in docs),'V11_CANONICAL_SHAPE')
    rows={d['id']:d for d in docs};v1.req(len(rows)==498,'V11_CANONICAL_DUPLICATE_ID');return rows

def review_exact(claim_raw,canonical_raw,vocab_raw,extractions,*,v1,local_review=False,trusted=None):
    """Local candidate: selected visual evidence only, not qualified whole PDF.
    Protected use: trusted binding and full v1 page_extraction mandatory for
    each endpoint, with pins issued externally from isolated existing transport.
    Not callable by a publication route as authorization. Unsupported terms HOLD.
    """
    v1.req(isinstance(vocab_raw,bytes) and 0<len(vocab_raw)<=MAX_VOCAB_BYTES and v1.sha(vocab_raw)==VOCAB_SHA,'V11_VOCABULARY_PIN')
    vocabulary=bounded_json(vocab_raw,MAX_VOCAB_BYTES,v1)
    v1.req(vocabulary.get('schema')=='spisovna-vocabulary/v1.1-review' and vocabulary.get('production_authorized') is False,'V11_VOCABULARY_SHAPE')
    rows=source_rows(canonical_raw,v1);claim=bounded_json(claim_raw,MAX_CLAIM_BYTES,v1)
    v1.req(v1.keys(claim,'schema id kind code source target witnesses meaning dispatch delivery legal_effect actor_capacity production_authorized') and claim['schema']==SCHEMA and isinstance(claim['id'],str) and claim['production_authorized'] is False,'V11_CLAIM_SHAPE')
    v1.req(claim['meaning']=='document_content_review_only' and claim['dispatch']==claim['delivery']==claim['legal_effect']=='unknown' and claim['actor_capacity']=='not_independently_proven','V11_UNPROVED_EFFECT_OR_ROLE')
    pinraw=(Path(__file__).parent/'private-semantic-v11-pins.json').read_bytes();v1.req(v1.sha(pinraw)==PINS_SHA,'V11_RULE_PIN');rules=bounded_json(pinraw,MAX_RULE_BYTES,v1)
    r=rules.get(claim['id']);v1.req(r is not None,'V11_TERM_OR_CLAIM_NOT_REVIEWED')
    v1.req(all(claim[k]==r[k] for k in ('kind','code','source','target')) and claim['code'] in LABELS,'V11_WRONG_CLAIM_ENDPOINT_OR_TYPE')
    # No generic/citation path. Existing graph v2 validator must be used under
    # the separate protected citation route; its exact code pin is unchanged.
    v1.req(claim['code']!='cites','V11_USE_EXISTING_GRAPH_V2')
    endpoints=[claim['source']]+([claim['target']] if claim['target'] is not None else [])
    v1.req(isinstance(extractions,dict) and set(extractions)=={e['record_id'] for e in endpoints},'V11_EXTRACTION_ENDPOINT_SCOPE')
    ids=[];states={};unreviewed=0
    if local_review:
        v1.req(trusted is None,'V11_LOCAL_NO_TRUST_CLAIM')
    else:
        v1.req(v1.keys(trusted,'receipt receipt_sha256 extraction_sha256') and v1.sha(v1.seal(trusted['receipt']))==trusted['receipt_sha256'],'V11_INDEPENDENT_RECEIPT_REQUIRED')
        receipt=trusted['receipt']
        v1.req(v1.keys(receipt,'schema claim_sha256 canonical_sha256 vocabulary_sha256 rules_sha256 extraction_sha256 reviewer decision privacy publication_authorized') and receipt['schema']=='spisovna-v11-protected-review/v1' and receipt['claim_sha256']==v1.sha(v1.seal(claim)) and receipt['canonical_sha256']==CANONICAL_SHA and receipt['vocabulary_sha256']==VOCAB_SHA and receipt['rules_sha256']==PINS_SHA and receipt['extraction_sha256']==trusted['extraction_sha256'] and receipt['decision']=='independent_source_and_target_meaning_reviewed' and receipt['privacy']=='private_receipt_only' and receipt['publication_authorized'] is False and isinstance(receipt['reviewer'],str) and 0<len(receipt['reviewer'])<=100,'V11_INDEPENDENT_REVIEW_BINDING')
    for e in endpoints:
        rid=e['record_id'];row=rows.get(rid,{});pub=row.get('public') or {};x=extractions[rid]
        v1.req(v1.keys(x,'schema pdf_sha256 page_count normalization extractor pages') and x['schema']==v1.EXTRACTION and x['normalization']==v1.NORMALIZATION and x['pdf_sha256']==pub.get('sha256') and pub.get('pdf') and (pub.get('verification_status')=='published' or (rid=='doc-cz-2026-11-29-selected-nsz-sin55-51' and pub.get('sha256')=='60a3eada741385999a778f2879e17e45512623ffe7bca7a262992772d2691d6e' and pub.get('verification_status')=='published; publication_policy_hardened')) and not row.get('release_excluded') and isinstance(x['pages'],list) and type(x['page_count']) is int and len(x['pages'])==x['page_count']<=v1.MAX_PAGES,'V11_PDF_OR_EXTRACTION_IDENTITY')
        if pub.get('source_public_page_count') is not None:v1.req(pub['source_public_page_count']==x['page_count'],'V11_PAGE_COUNT_MISMATCH')
        key=endpoint_key(e,x['page_count'],v1);ids.append(key)
        v1.req(e['kind']=='document','V11_TYPED_COMPONENT_ADAPTER_REQUIRED')
        if not local_review:
            v1.req(rid in trusted['extraction_sha256'],'V11_EXTRACTION_PIN_MISSING');states[rid]=v1.page_extraction(x['pdf_sha256'],x['page_count'],x,trusted['extraction_sha256'][rid])
        else:
            qualified=[];total=0
            for i,pg in enumerate(x['pages'],1):
                v1.req(v1.keys(pg,'page render_sha256 text text_sha256 method visual_review quality') and type(pg['page']) is int and pg['page']==i and isinstance(pg['text'],str) and len(pg['text'])<=v1.MAX_PAGE_TEXT and v1.sha(pg['text'].encode())==pg['text_sha256'] and v1.SHA.fullmatch(pg['render_sha256']) and pg['quality']==v1.native_quality(pg['text']),'V11_PAGE_ARTIFACT_MISMATCH')
                total+=len(pg['text']);v1.req(total<=v1.MAX_TEXT,'V11_TEXT_BUDGET')
                ok=pg['method'] in ('native','ocr','visual_transcription') and pg['visual_review']=='confirmed' and pg['quality']['screen_pass'];qualified.append(ok);unreviewed+=not ok
            states[rid]={'pages':x['pages'],'qualified':qualified}
    v1.req(len(set(ids))==len(ids),'V11_SELF_EDGE')
    ws=claim['witnesses'];v1.req(isinstance(ws,list) and 0<len(ws)<=MAX_WITNESSES and all(v1.keys(w,'id record_id role witness') and isinstance(w['id'],str) for w in ws),'V11_WITNESS_SHAPE')
    by={w['id']:w for w in ws};v1.req(len(by)==len(ws) and set(by)==set(r['witnesses']),'V11_WITNESS_COVERAGE')
    for k,w in by.items():
        expected=r['witnesses'][k];v1.req(w['record_id']==expected['record_id'] and w['role']==expected['role'] and w['record_id'] in states and isinstance(w['witness'],dict) and w['witness'].get('page')==expected['page'] and w['witness'].get('quote_sha256')==expected['quote_sha256'],'V11_SOURCE_SPECIFIC_WITNESS_MISMATCH')
        v1.quote_witness(w['witness'],states[w['record_id']])
    source=rows[claim['source']['record_id']];disposition='GENRE_ANNOTATION_ONLY'
    if claim['kind']=='relation':
        t=claim['target']['record_id'];existing=[x for x in source.get('relations',[]) if x.get('target_id')==t and x.get('type')==r['raw_edge']];v1.req(len(existing)==1,'V11_EXISTING_EDGE_REVIEW_REQUIRED');disposition='EXISTING_EDGE_LABEL_ONLY_NO_NEW_EDGE'
    elif claim['kind']=='purpose':
        a=(source.get('purpose_evidence_v1') or {});v1.req(a.get('pdf_sha256')==source['public']['sha256'] and sum(x['type']+':'+x['subtype']==claim['code'] for x in a.get('components',[]))==1,'V11_PURPOSE_REVIEW_REQUIRED');disposition='EXISTING_PURPOSE_NO_DUPLICATE'
    return {'id':claim['id'],'status':'LOCAL_SOURCE_SPANS_REVIEW_ONLY' if local_review else 'BOUND_PRIVATE_REVIEW_ONLY','label_cs':LABELS[claim['code']][0],'label_en':LABELS[claim['code']][1],'disposition':disposition,'unqualified_page_count':unreviewed,'publication_authorized':False,'canonical_mutation':False,'legal_effect':'unknown'}
