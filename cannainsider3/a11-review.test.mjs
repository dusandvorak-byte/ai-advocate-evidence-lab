import test from 'node:test';
import assert from 'node:assert/strict';
import {buildA11Candidate,prepareA11Review} from './a11-review.mjs';
import {attachLiveGodot,reviewedGodotSemantic,projectGodot} from './runtime-godot.mjs';
import {attachProjectedSlalom,projectLiveSlalom} from './runtime-live-slalom-projection.mjs';
import {reviewedRecipientEvidence} from './runtime-justice-slalom-projection.mjs';
const IN='incoming_from_state_or_public_institution',OUT='outgoing_from_user_or_alliance';
const scope={documents:6,godot:2,pairs:2,classified:1,hold:1,missing:1,missingHolds:1,roles:2,roleDocs:1,slalomRows:2,slalomFilings:2,slalomPending:2};
const opts={scope,semanticOverrides:{},missingSemantics:{'NEW-1':'PROCEDURAL_REPLY'}};
function fixture(){
 const mk=(id,side,date,ch)=>({id:'doc-'+id,issue_date:date,institution_id:'CZ-ORG',user_title:'Synthetic '+id,title_en:'Synthetic '+id,document_type:side===IN?'state_record':'user_submission',submission_side:side,public:{pdf:'documents/'+id+'.pdf',sha256:ch.repeat(64),verification_status:'published',source_public_page_count:2},relations:[]});
 const sa=mk('state-a',IN,'2026-12-10','a'),sb=mk('state-b',IN,'2026-12-11','b'),oa=mk('out-a',OUT,'2026-11-01','c'),ob=mk('out-b',OUT,'2026-11-02','d'),oc=mk('out-c',OUT,'2026-12-13','e'),od=mk('out-d',OUT,'2026-12-14','f');
 sa.relations=[{type:'reakce_na',target_id:oa.id}];ob.relations=[{type:'reakce_na',target_id:sa.id}];
 const documents=[sa,sb,oa,ob,oc,od],canonical={documents},unified={documents:documents.map(d=>({id:d.id,pdf:'/'+d.public.pdf,sha256:d.public.sha256,issue_date:d.issue_date,origin:'archive'})),counts:{total:6}};
 const institutions={institutions:[{id:'CZ-ORG',name_cs:'Orgán',name_en:'Authority'},{id:'CZ-ANOTHER',name_cs:'Jiný orgán',name_en:'Other authority'}]};
 const oldRow=(d,n,ref)=>({id:d.id+'--CZ-ORG',document_id:d.id,recipient_id:'CZ-ORG',role:'primary',reference:ref,date:d.issue_date,pdf:d.public.pdf,pdf_sha256:d.public.sha256,pdf_kind:'redacted_public_copy',archive_number:null,recipient_order:0,recipient_cs:'Orgán',recipient_en:'Authority',subject_cs:d.user_title,subject_en:d.title_en,projection_only:true,date_basis:'issue_date',number:n});
 const slalom={filings:2,rows:[oldRow(ob,2,'OTHER'),oldRow(oa,1,'OLD-ADMIN')],projection_pending_count:2};
 const wp=d=>({id:d.id,pdf:d.public.pdf,sha256:d.public.sha256,page:1});
 const op=d=>({id:d.id,pdf:d.public.pdf,registry_sha256:d.public.sha256});
 const pairs=[{id:'PAIR-1',godot_row:sa.id,current_field:'reaction',target:oa.id,state:'SOURCE_PAGE_REVIEW_CANDIDATE',proposed_semantic:'DIRECT_DECISION',witness:wp(sa),other_endpoint:op(oa),publish:false},{id:'PAIR-2',godot_row:sa.id,current_field:'remedy',target:ob.id,state:'HOLD_TARGET_IDENTITY',publish:false}];
 const newProof=d=>({id:d.id,url:'https://cannainsider.eu/'+d.public.pdf,sha256:d.public.sha256,page:1});
 const newPair=(id,source,target,status)=>({id,source:source.id,target:target.id,source_evidence:newProof(source),target_evidence:newProof(target),current_types:[],candidate_type:'reakce_na',status,publish:false,a10_duplicate:false,latest_dual_host_readback:true});
 const missing=[newPair('NEW-1',oc,sb,'OWNER_REVIEW_REQUIRED'),newPair('NEW-2',od,sb,'HOLD_EXACT_REFERENCE')];
 const role=(i,inst,role)=>({document_id:oc.id,recipient_order:i,institution_id:inst,role,reference:'',subject_cs:'Synthetic',subject_en:'Synthetic',date:oc.issue_date,pdf:oc.public.pdf,pdf_sha256:oc.public.sha256,source_page:1,provenance:'public_source_page_review',dispatch:'not independently verified',delivery:'not independently verified',publish:false});
 const roles=[role(0,'CZ-ORG','primary'),role(1,'CZ-ANOTHER','copy')];
 const legacy={existing_rows:2,canonical_role_reference_matches:1,legacy_projection_only:{id:oa.id+'--CZ-ORG',document_id:oa.id,recipient_id:'CZ-ORG',role:'primary',reference:'OLD-ADMIN',source_pdf:oa.public.pdf,sha256:oa.public.sha256,page:1,publish:false}};
 return {canonical,unified,institutions,slalom,pairs,roles,missing,legacy};
}
function run(input=fixture(),options=opts){return buildA11Candidate(input,options)}
test('local candidate retains raw membership, leaves input untouched and preserves all precedent rows',()=>{
 const f=fixture(),before=JSON.stringify(f),a=run(f);
 assert.equal(JSON.stringify(f),before);assert.equal(a.production_authorized,false);
 assert.equal(a.canonical.documents.length,6);assert.equal(a.godot.rows.length,2);
 assert.deepEqual(a.counts,{classifications:1,unknown:1,newPairs:1,roles:2,roleDocs:1,legacyRoles:1,missingHolds:1});
 assert.equal(a.slalom.filings,3);assert.equal(a.slalom.rows.length,4);assert.equal(a.slalom.projection_pending_count,1);
 assert.equal(a.slalom.rows.find(r=>r.id==='doc-out-a--CZ-ORG').reference,'');
 assert.equal(a.slalom.rows.find(r=>r.id==='doc-out-a--CZ-ORG').related_reference,'OLD-ADMIN');
 assert.equal(a.slalom.rows.filter(r=>r.document_id==='doc-out-c').length,2);
 assert(!a.canonical.documents.find(d=>d.id==='doc-out-d').relations.length);
 const old=a.godot.rows.find(r=>r.doc.id==='doc-state-a'),fresh=a.godot.rows.find(r=>r.doc.id==='doc-state-b');
 assert.equal(reviewedGodotSemantic(old.doc,old.sources[0],'reaction').semantic,'DIRECT_DECISION');
 assert.equal(reviewedGodotSemantic(old.doc,old.remedies[0],'remedy').group,'unknown');
 assert.equal(reviewedGodotSemantic(fresh.doc,fresh.remedies[0],'remedy').semantic,'PROCEDURAL_REPLY');
});
test('both language renderers preserve IDs, label unknown and correct references without alleging delivery',()=>{
 const f=fixture(),a=run(f);
 const slRows=f.slalom.rows.map(r=>'<tr id="'+r.document_id+'" data-slalom-id="'+r.id+'" data-row-number="'+r.number+'" data-document-id="'+r.document_id+'" data-recipient-id="'+r.recipient_id+'" data-filing-date="'+r.date+'"><td class="slalom-number">'+r.number+'</td><td>date</td><td>name</td><td>'+r.reference+'</td><td><a href="/'+r.pdf+'">PDF</a></td></tr>').join('');
 for(const en of [false,true]){
  const lang=en?'en':'cs',id=en?'en-chronology-list':'chronologie-seznam',headers=en?['What the authority responded to','Objection / remedy']:['Na co orgán reaguje','Námitka / opravný prostředek'];
  const attr=en?'data-document-id':'data-state-love-id';
  const r=(d,a,b)=>'<tr id="'+(en?'en-':'')+d+'" '+attr+'="'+d+'"><td>1</td><td>date</td><td>org</td><td>ref</td><td>text</td><td>'+a+'</td><td>'+b+'</td></tr>';
  const rel=d=>'<span data-related-document-id="'+d+'">old text · <a href="/documents/'+d.slice(4)+'.pdf">PDF</a></span>';
  const h='<table id="'+id+'"><thead><tr><th scope="col">'+headers[0]+'</th><th scope="col">'+headers[1]+'</th></tr></thead><tbody>'+r('doc-state-b','','')+r('doc-state-a',rel('doc-out-a'),rel('doc-out-b'))+'</tbody></table>';
  const v=attachLiveGodot(h,a.canonical,f.unified,f.institutions.institutions,lang);
  assert.equal((v.match(/data-relation-group=/g)||[]).length,3);assert.equal((v.match(/data-relation-group="unknown"/g)||[]).length,1);
  assert(v.includes(en?'Meaning not established':'Význam vazby nedoložen'));
  assert(v.includes(en?'Procedural reply':'Procesní vyjádření'));
  assert(v.includes(en?'Evidence: authority document, p. 1':'Důkaz: listina orgánu, str. 1'));
  assert(!v.includes('<th scope="col">'+headers[1]+'</th>'));
  const v2=attachLiveGodot(v,a.canonical,f.unified,f.institutions.institutions,lang);
  assert.equal((v2.match(/class="state-love-semantic"/g)||[]).length,3);assert(!v.includes('#page='));
  const sh='<!-- JUSTICE-SLALOM:BEGIN --><p class="justice-slalom-intro">intro</p><table><tbody>'+slRows+'</tbody></table><!-- JUSTICE-SLALOM:END -->';
  const s=attachProjectedSlalom(sh,a.slalom,lang);assert.equal((s.match(/data-slalom-id=/g)||[]).length,4);
  assert.equal((s.match(/data-slalom-id="doc-out-a--CZ-ORG"/g)||[]).length,1);
  assert(s.includes(en?'Related administrative references: OLD-ADMIN':'Související správní č. j.: OLD-ADMIN'));
  assert(s.includes(en?'Dispatch and delivery not independently verified':'Odeslání a doručení nezávisle neověřeno'));
 }
});
test('stale or invalid semantics degrade to unknown while raw pair remains',()=>{
 const f=fixture(),a=run(f),row=a.godot.rows.find(r=>r.doc.id==='doc-state-a'),d=row.doc,e=row.sources[0];
 for(const mutate of [x=>x.witness.pdf_sha256='0'.repeat(64),x=>x.witness.page=3,x=>x.semantic='FORMAL_REMEDY',x=>x.basis='guess',x=>x.other.document_id=x.witness.document_id]){
  const copy=structuredClone(d);mutate(copy.godot_relation_evidence_v1[0]);assert.equal(reviewedGodotSemantic(copy,e,'reaction').group,'unknown')
 }
 const copy=structuredClone(d);copy.godot_relation_evidence_v1.push(copy.godot_relation_evidence_v1[0]);assert.equal(reviewedGodotSemantic(copy,e,'reaction').group,'unknown');
 const p=projectGodot(f.canonical,f.unified,f.institutions.institutions);assert.equal(p.rows.find(r=>r.doc.id==='doc-state-a').remedies.length,1);
});
test('stale recipient evidence never asserts dispatch or delivery',()=>{
 const a=run(),d=a.canonical.documents.find(d=>d.id==='doc-out-c'),r=d.recipients[0];
 assert.equal(reviewedRecipientEvidence(d,r).recipient_delivery,'not_independently_verified');
 for(const mutate of [r=>r.recipient_evidence_v1.pdf_sha256='0'.repeat(64),r=>r.recipient_evidence_v1.page=0,r=>r.recipient_evidence_v1.page=3,r=>r.recipient_evidence_v1.basis='guessed']){
  const x=structuredClone(r);mutate(x);assert.equal(reviewedRecipientEvidence(d,x),null);
 }
});
for(const [name,mutate] of [
 ['missing raw pair',f=>f.pairs.pop()],['duplicate pair',f=>f.pairs[1]=f.pairs[0]],['unauthorized pair',f=>f.pairs[0].publish=true],['bad witness digest',f=>f.pairs[0].witness.sha256='0'.repeat(64)],
 ['missing witness page',f=>f.pairs[0].witness.page=0],['wrong counterpart digest',f=>f.pairs[0].other_endpoint.registry_sha256='0'.repeat(64)],['unknown semantic',f=>f.pairs[0].proposed_semantic='GUESS'],['wrong semantic direction',f=>f.pairs[0].proposed_semantic='FORMAL_REMEDY'],
 ['new relation raw duplicate',f=>f.canonical.documents.find(d=>d.id==='doc-out-c').relations.push({type:'souvisi',target_id:'doc-state-b'})],['unauthorized new link',f=>f.missing[0].publish=true],
 ['hold promoted',f=>f.missing[1].status='OWNER_REVIEW_REQUIRED'],['new pair incorrect SHA',f=>f.missing[0].source_evidence.sha256='0'.repeat(64)],
 ['copy duplicate actor',f=>f.roles[1].institution_id=f.roles[0].institution_id],['unknown actor',f=>f.roles[1].institution_id='CZ-UNKNOWN'],['false delivery',f=>f.roles[0].delivery='yes'],
 ['false dispatch',f=>f.roles[0].dispatch='yes'],['role date mismatch',f=>f.roles[0].date='2026-12-31'],['role PDF SHA mismatch',f=>f.roles[0].pdf_sha256='0'.repeat(64)],
 ['legacy reference mismatch',f=>f.legacy.legacy_projection_only.reference='other'],['legacy role mismatch',f=>f.legacy.legacy_projection_only.role='copy'],
 ['existing unrelated Slalom order changed',f=>f.slalom.rows.reverse()]
])test('reject '+name,()=>{const f=fixture();mutate(f);assert.throws(()=>run(f))});
test('sealed real review gate rejects synthetic and extra fields',()=>{assert.throws(()=>prepareA11Review({canonical:Buffer.from('{}')}));const names=['canonical','unified','slalom','institutions','pairs','roles','missing','legacy'];assert.throws(()=>prepareA11Review(Object.fromEntries(names.map(k=>[k,Buffer.from('{}')]))),/sealed canonical differs/)});
test('Explorer accepts only exact source links, shows same neutral meanings and verified role evidence',async()=>{
 const {godotRows,renderThematic,slalomRows}=await import('../web/explorer/thematic.mjs');
 const f=fixture(),a=run(f);
 const docs=a.canonical.documents.map(d=>({id:d.id,url:'/'+d.public.pdf,publicSha:d.public.sha256,date:d.issue_date,kind:d.document_type,submissionSide:d.submission_side,registerLinks:d.relations.map(r=>({type:r.type,target:r.target_id}))}));
 const c=(text,links=[])=>({textContent:text,querySelectorAll:s=>s==='a[href]'?links.map(url=>({getAttribute:()=>url,textContent:'PDF'})):[]});
 const cells=(r,bad=false)=>[c('1'),c(r.doc.issue_date),c('Authority'),c('ref'),c('record',['/'+r.doc.public.pdf]),c('Reakce',[...r.sources.map(d=>'/'+d.public.pdf),...(bad?['/documents/out-d.pdf']:[])]),c('Význam vazby nedoložen',r.remedies.map(d=>'/'+d.public.pdf))];
 const parser=bad=>class{parseFromString(){return{querySelector:()=>null,querySelectorAll:()=>[{querySelectorAll:()=>a.godot.rows.map((r,i)=>({getAttribute:()=>r.doc.id,querySelectorAll:()=>cells(r,bad&&i===0)}))}]}}};
 const g=godotRows('',docs,parser(false));assert.equal(g.length,2);assert.equal(g.complete,true);
 assert.throws(()=>godotRows('',docs,parser(true)),/doložené vazbě/);
 const sl=slalomRows({...a.slalom,schema_version:'1'},docs,a.slalom.rows);
 assert.equal(sl.length,4);assert.equal(sl.pendingCount,1);
 for(const lang of ['cs','en']){
  globalThis.location={search:'?lang='+lang};
  try{
   const ghtml=renderThematic('godot',g),sh=renderThematic('slalom',sl);
   assert(ghtml.includes(lang==='en'?'Related filings (filing → authority)':'Navazující podání (podání → orgán)'));
   assert(sh.includes(lang==='en'?'Related administrative references: OLD-ADMIN':'Související správní č. j.: OLD-ADMIN'));
   assert(sh.includes(lang==='en'?'Dispatch and delivery not independently verified':'Odeslání a doručení nezávisle neověřeno'));
  }finally{delete globalThis.location}
 }
});
test('existing runtime still admits independent appeals and never turns attachments into roles',()=>{
 const f=fixture(),d=f.canonical.documents.find(x=>x.id==='doc-out-c');d.document_type='appeal';assert.equal(run(f).slalom.rows.length,4);
 d.document_type='user_submission_attachment';assert.throws(()=>run(f),/reviewed filing/);
});
test('same canonical semantic evidence reaches Explorer drawer/graph without promoting raw response to a remedy',async()=>{
 const {project}=await import('../web/explorer/registry.mjs');
 const {relationEvidenceLabel,evidenceRelations,graphProjection}=await import('../web/explorer/document-evidence.mjs');
 const f=fixture(),a=run(f);
 const unified=structuredClone(f.unified);
 for(const u of unified.documents){const d=f.canonical.documents.find(x=>x.id===u.id);Object.assign(u,{institution_id:d.institution_id,document_type:d.document_type,side:d.submission_side,title_cs:d.user_title,title_en:d.title_en})}
 const docs=project(unified,a.canonical,f.institutions);
 const source=docs.find(d=>d.id==='doc-out-c'),target=docs.find(d=>d.id==='doc-state-b');
 assert.match(relationEvidenceLabel(source,'reakce_na',target,'cs'),/^Procesní vyjádření/);
 assert.match(relationEvidenceLabel(source,'reakce_na',target,'en'),/^Procedural reply/);
 assert.match(evidenceRelations(source,docs).outgoing.find(r=>r.target.id===target.id).kind,/Procesní vyjádření/);
 assert.match(graphProjection(source,docs).items.find(x=>x.doc.id===target.id).edges[0].label,/Procesní vyjádření/);
 const held=docs.find(d=>d.id==='doc-out-d');assert(!held.registerLinks.some(x=>x.target===target.id));
 const invalid=structuredClone(target);invalid.godotRelationEvidence[0].witness.pdf_sha256='0'.repeat(64);
 assert.match(relationEvidenceLabel(source,'reakce_na',invalid,'cs'),/význam nedoložen/);
});
test('judicial challenge is not labeled an administrative remedy and requires pleading witness',async()=>{
 const {project}=await import('../web/explorer/registry.mjs');
 const {relationEvidenceLabel,evidenceRelations,graphProjection}=await import('../web/explorer/document-evidence.mjs');
 const f=fixture(),a=run(f),unified=structuredClone(f.unified);
 for(const u of unified.documents){const d=f.canonical.documents.find(x=>x.id===u.id);Object.assign(u,{institution_id:d.institution_id,document_type:d.document_type,side:d.submission_side,title_cs:d.user_title,title_en:d.title_en})}
 const target=a.canonical.documents.find(d=>d.id==='doc-state-b'),source=a.canonical.documents.find(d=>d.id==='doc-out-c');
 const annotation=target.godot_relation_evidence_v1[0];annotation.semantic='JUDICIAL_CHALLENGE';
 for(const lang of ['cs','en']){
  const docs=project(unified,a.canonical,f.institutions),s=docs.find(d=>d.id===source.id),t=docs.find(d=>d.id===target.id);
  assert.equal(reviewedGodotSemantic(target,source,'remedy').semantic,'JUDICIAL_CHALLENGE');
  const label=lang==='cs'?'Žaloba proti rozhodnutí':'Action challenging a decision';
  assert(relationEvidenceLabel(s,'reakce_na',t,lang).startsWith(label));
  if(lang==='cs'){
   assert(evidenceRelations(s,docs).outgoing.find(r=>r.target.id===t.id).kind.startsWith(label));
   assert(graphProjection(s,docs).items.find(x=>x.doc.id===t.id).edges[0].label.includes(label));
  }
  const stale=structuredClone(t),sw=stale.godotRelationEvidence[0];[sw.witness,sw.other]=[{...sw.other,page:1},{document_id:sw.witness.document_id,pdf_sha256:sw.witness.pdf_sha256}];
  assert.match(relationEvidenceLabel(s,'reakce_na',stale,lang),lang==='cs'?/význam nedoložen/:/meaning not established/);
 }
 const invalid=structuredClone(target),sw=invalid.godot_relation_evidence_v1[0];[sw.witness,sw.other]=[{...sw.other,page:1},{document_id:sw.witness.document_id,pdf_sha256:sw.witness.pdf_sha256}];
 assert.equal(reviewedGodotSemantic(invalid,source,'remedy').group,'unknown');assert.equal(reviewedGodotSemantic(target,source,'reaction').group,'unknown');
});
test('new explicit recipient proof invalidates entire affected filing, not unrelated legacy/history',()=>{
 const f=fixture(),a=run(f),target=a.canonical.documents.find(d=>d.id==='doc-out-c');
 const projected=(c)=>projectLiveSlalom(f.slalom,c,f.unified,f.institutions.institutions);
 const original=projected(a.canonical),baselineIDs=new Set(f.slalom.rows.map(r=>r.id));assert.equal(original.rows.length,4);
 const legacy=a.canonical.documents.find(d=>d.id==='doc-out-a');
 for(const mutate of [r=>r.recipient_evidence_v1.pdf_sha256='0'.repeat(64),r=>r.recipient_evidence_v1.page=0,r=>r.recipient_evidence_v1.page=3,r=>r.recipient_evidence_v1.basis='guess',r=>r.recipient_evidence_v1=null]){
  const c=structuredClone(a.canonical),d=c.documents.find(x=>x.id===target.id);mutate(d.recipients[1]);
  const p=projected(c);assert.equal(p.rows.length,2);assert.equal(p.filings,2);assert.equal(p.projection_pending_count,2);assert.equal(p.projection_pending_summary.recipient_evidence_invalid,1);
  assert(!p.rows.some(r=>r.document_id===d.id));assert.equal(p.rows.filter(r=>baselineIDs.has(r.id)).length,2);assert.equal(new Set(p.rows.map(r=>r.id)).size,p.rows.length);
  const slRows=f.slalom.rows.map(r=>'<tr id="'+r.document_id+'" data-slalom-id="'+r.id+'" data-row-number="'+r.number+'" data-document-id="'+r.document_id+'" data-filing-date="'+r.date+'" data-recipient-id="'+r.recipient_id+'"><td class="slalom-number">'+r.number+'</td><td>date</td><td>name</td><td>'+r.reference+'</td><td><a href="/'+r.pdf+'">PDF</a></td></tr>').join('');
  const html='<!-- JUSTICE-SLALOM:BEGIN --><p class="justice-slalom-intro">intro</p><table><tbody>'+slRows+'</tbody></table><!-- JUSTICE-SLALOM:END -->';
  for(const lang of ['cs','en']){const result=attachProjectedSlalom(html,p,lang);assert(result.includes(lang==='cs'?'1 s vadným důkazem adresáta':'1 with invalid source-page addressee evidence'));assert.equal((result.match(/data-slalom-id=/g)||[]).length,2);assert(!result.includes('doc-out-c--'));}
 }
 // An already historical row with a newly invalid reconciliation annotation
 // preserves original metadata, exact identity and previous administrative ref.
 const c=structuredClone(a.canonical),l=c.documents.find(d=>d.id===legacy.id);l.recipients[0].recipient_evidence_v1.pdf_sha256='0'.repeat(64);
 const p=projected(c),historic=p.rows.find(r=>r.document_id===legacy.id);assert.equal(historic.reference,'OLD-ADMIN');assert(!Object.hasOwn(historic,'related_reference'));assert.equal(p.rows.length,4);
 // Standalone legitimate legacy recipient metadata with absent evidence still projects.
 for(const x of c.documents.find(d=>d.id===target.id).recipients)delete x.recipient_evidence_v1;
 assert.equal(projected(c).rows.filter(r=>r.document_id===target.id).length,2);
});
test('oversized canonical semantic arrays remain unknown rather than increasing confidence',()=>{
 const f=fixture(),a=run(f),d=a.canonical.documents.find(x=>x.id==='doc-state-a'),other=a.canonical.documents.find(x=>x.id==='doc-out-a');
 assert.equal(reviewedGodotSemantic(d,other,'reaction').semantic,'DIRECT_DECISION');
 d.godot_relation_evidence_v1.push(...Array(200).fill({basis:'invalid',field:'other',related_id:'doc-not-this-pair'}));
 assert.equal(reviewedGodotSemantic(d,other,'reaction').group,'unknown');assert.equal(projectGodot(a.canonical,f.unified,f.institutions.institutions).rows.length,2);
});
