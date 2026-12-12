import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const m=JSON.parse(await readFile(process.argv[2],'utf8'));
assert.equal(m.selection_approved,true);assert.equal(m.documents.length,36);
const r=await fetch('https://cannainsider.eu/api/registry',{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(15000)});
assert.equal(r.status,200);assert.equal(r.headers.get('x-cannainsider-version'),'42293591-4be2-44a6-b5fa-c7f66af47532');
const reg=await r.json();assert.equal(reg.documents.length,393);
const bySha=new Map();
for(const d of reg.documents){if(d.sha256){const a=bySha.get(d.sha256)||[];a.push(d.id);bySha.set(d.sha256,a);}}
const result=m.documents.map(d=>({selection_id:d.id,status:d.status,source_exact_matches:bySha.get(d.source_sha256)||[],reviewed_copy_matches:d.public_sha256?bySha.get(d.public_sha256)||[]:[]}));
console.log(JSON.stringify({scope:'PR375 approved selection only; exact-byte comparison, no identity inference for altered redacted copies',selection:36,reviewed:result.filter(x=>x.status==='reviewed').length,pending:result.filter(x=>x.status==='pending_privacy_review').length,source_exact_matches:result.filter(x=>x.source_exact_matches.length).map(x=>x.selection_id),reviewed_copy_matches:result.filter(x=>x.reviewed_copy_matches.length).map(x=>x.selection_id),pending_with_no_exact_source_match:result.filter(x=>x.status==='pending_privacy_review'&&!x.source_exact_matches.length).length,results:result}));
