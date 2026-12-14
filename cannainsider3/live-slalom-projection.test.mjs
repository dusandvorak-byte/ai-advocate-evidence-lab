import test from 'node:test';
import assert from 'node:assert/strict';
import {projectLiveSlalom,attachProjectedSlalom} from './live-slalom-projection.mjs';
const a='a'.repeat(64),b='b'.repeat(64),c='c'.repeat(64);
const doc=(id,sha,date,origin='archive')=>({id,issue_date:date,document_type:'user_submission',submission_side:'outgoing_from_user_or_alliance',user_title:'Title '+id,title_en:'EN '+id,public:{pdf:'documents/'+id+'.pdf',sha256:sha,verification_status:origin==='fastpublish'?'native_publication_registry':'published'},recipients:[{institution_id:'CZ-X',role:'primary',reference:'Ref'}]});
const docs=[doc('doc-old',a,'2026-07-02'),doc('doc-native',b,'2026-12-03','fastpublish'),doc('doc-backfill',c,'2026-10-30')];
const un={documents:docs.map(d=>({id:d.id,pdf:'/'+d.public.pdf,sha256:d.public.sha256,origin:d.id==='doc-native'?'fastpublish':'archive'}))};
const row=(d,n)=>({id:d.id+'--CZ-X',document_id:d.id,archive_number:n,recipient_order:0,date:d.issue_date,recipient_id:'CZ-X',recipient_cs:'Soud',recipient_en:'Court',role:'primary',reference:'Ref',subject_cs:d.user_title,subject_en:d.title_en,pdf:d.public.pdf,pdf_sha256:d.public.sha256,pdf_kind:'reviewed_public_copy',number:n});
const base={schema_version:'1.0',filings:2,rows:[row(docs[1],2),row(docs[0],1)],native_new_rows:1};
const inst=[{id:'CZ-X',name:'Soud',name_en:'Court'}];
const project=()=>projectLiveSlalom(base,{documents:docs},un,inst);
const markup=r=>'<tr data-slalom-id="'+r.id+'" data-row-number="'+r.number+'" data-document-id="'+r.document_id+'" data-recipient-id="'+r.recipient_id+'" data-filing-date="'+r.date+'"><td class="slalom-number">'+r.number+'</td><td><a href="/'+r.pdf+'">Historic label</a></td></tr>';
const page=rows=>'<!-- JUSTICE-SLALOM:BEGIN --><p class="justice-slalom-intro">Old</p><table><tbody>'+rows.map(markup).join('')+'</tbody></table><!-- JUSTICE-SLALOM:END --><footer>unchanged</footer>';
test('same projection for late backfill and native, no historical mutation',()=>{
 const p=project();assert.equal(p.filings,3);assert.equal(p.projection_new_rows,1);assert.deepEqual(p.rows.map(r=>r.document_id),['doc-native','doc-backfill','doc-old']);assert.deepEqual(p.rows.map(r=>r.number),[3,2,1]);assert.equal(base.rows[0].number,2);assert.equal(p.rows[1].archive_number,null);
});
test('unverified digest cannot enter projection; existing mismatch fails closed',()=>{
 const wrong=structuredClone(un);wrong.documents[2].sha256=a;assert.equal(projectLiveSlalom(base,{documents:docs},wrong,inst).rows.length,2);
 wrong.documents[0].sha256=b;assert.throws(()=>projectLiveSlalom(base,{documents:docs},wrong,inst));
});
test('home and article preserve historical markup and insert only native/backfill',()=>{
 const p=project();for(const lang of ['cs','en'])for(const rows of [base.rows,[base.rows[1]]]){
  const h=attachProjectedSlalom(page(rows),p,lang);assert.equal((h.match(/data-slalom-id=/g)||[]).length,3);assert.match(h,/Historic label/);assert.match(h,/data-row-number="3"/);assert.match(h,/data-row-number="2"/);assert.match(h,/footer>unchanged/);assert.equal(attachProjectedSlalom(h,p,lang),h);
 }
 assert.throws(()=>attachProjectedSlalom(page([base.rows[0]]),p,'cs'),/missing historical/);
 assert.throws(()=>attachProjectedSlalom(page(base.rows).replace('documents/doc-old.pdf','documents/wrong.pdf'),p,'cs'),/PDF path/);
});
