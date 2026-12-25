import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {selectDelta,verifyProduction,ChronologyContractMismatch} from '../scripts/verify-cannainsider-production.mjs';
const bytes=Buffer.from('%PDF-1.4 synthetic public fixture'),sha=createHash('sha256').update(bytes).digest('hex');
const d={id:'doc-test-one',user_title:'Zkušební listina',title_en:'Test document',issue_date:'2025-07-09',received_date:null,timeline_date:'2026-12-04',timeline_date_basis:'dated covering letter',institution_id:'CZ-MSP',reference:'test',document_type:'state_record_attachment',submission_side:'incoming_from_state_or_public_institution',public:{pdf:'documents/test/one.pdf',sha256:sha,source_original_sha256:sha,source_public_size_bytes:bytes.length,source_public_page_count:1,verification_status:'published'}};
const wrap=(...documents)=>({documents});
const version='c3f0737e-1a8b-467a-8a99-282a6b5bc5be';
const fake=({failPath,corrupt=false,missing=false,badLink=false,drift=false,badRepair=false,badRevision=false}={})=>{
 const calls=[];
 const fn=async(url,{method,redirect,cache})=>{
  const u=new URL(url);calls.push({host:u.hostname,path:u.pathname,method});assert.equal(redirect,'error');assert.equal(cache,'no-store');
  assert.ok(['cannainsider.eu','www.cannainsider.eu'].includes(u.hostname));
  const headers={'x-cannainsider-version':drift&&u.hostname.startsWith('www.')?'d3f0737e-1a8b-467a-8a99-282a6b5bc5be':version};
  const json=o=>new Response(JSON.stringify(o),{headers});
  if(u.pathname===failPath)return new Response(null,{status:404,headers});
  if(u.pathname==='/api/release')return json({version:headers['x-cannainsider-version'],runtime_revision:badRevision?'b'.repeat(40):'a'.repeat(40),runtime_snapshot_sha256:'c'.repeat(64)});
  if(u.pathname==='/api/registry')return json({counts:{total:missing?0:1},documents:missing?[]:[{id:d.id,pdf:'/'+d.public.pdf,sha256:sha,registry_sha256:sha,title_cs:d.user_title,title_en:d.title_en,date:d.timeline_date,issue_date:d.issue_date,side:d.submission_side,document_type:d.document_type,institution_id:d.institution_id}]});
  if(u.pathname==='/data/documents-2026.json')return json(wrap(badRepair?{...d,public:{...d.public,repair_history:[]}}:d));
  if(u.pathname==='/chronology/'){const lang=u.searchParams.get('lang');return new Response('<html lang="'+lang+'">'+(badLink?'':'<a href="/'+d.public.pdf+'">'+(lang==='cs'?d.user_title:d.title_en)+'</a>')+'</html>',{headers});}
  const payload=corrupt?Buffer.alloc(bytes.length):bytes;
  return new Response(method==='HEAD'?null:payload,{headers:{...headers,'content-type':'application/pdf','content-length':String(bytes.length)}});
 };
 return {fn,calls};
};
test('apex is primary, aliases follow, exact PDF and bilingual registry links pass',async()=>{
 const {fn,calls}=fake();
 const r=await verifyProduction(wrap(),wrap(d),{fetchImpl:fn});
 assert.equal(r.status,'live_readback_verified');assert.equal(r.changed_documents,1);assert.equal(r.downloaded_pdfs,1);
 assert.equal(calls[0].host,'cannainsider.eu');assert.equal(calls.filter(x=>x.method==='GET'&&x.path.endsWith('.pdf')).length,4);
 assert.equal(r.hosts.length,2);
});
test('404 or absent canonical registry cannot be reported as production success',async()=>{
 for(const options of [{failPath:'/api/registry'},{missing:true},{badLink:true},{failPath:'/documents/test/one.pdf'},{corrupt:true},{drift:true}]){
  await assert.rejects(verifyProduction(wrap(),wrap(d),{fetchImpl:fake(options).fn}));
 }
});
test('unchanged documents cause no HTTP traffic, metadata change does not redownload PDF',async()=>{
 const a=fake();
 assert.equal((await verifyProduction(wrap(d),wrap(d),{fetchImpl:a.fn})).status,'no_document_delta');assert.equal(a.calls.length,0);
 const b=fake();const prior={...d,user_title:'previous'};
 const r=await verifyProduction(wrap(prior),wrap(d),{fetchImpl:b.fn});
 assert.equal(r.downloaded_pdfs,0);assert.equal(b.calls.filter(x=>x.method==='GET'&&x.path.endsWith('.pdf')).length,0);
});
test('replacement hash is selected and wrong repair history cannot pass',async()=>{
 const repair={...d,public:{...d.public,repair_history:[{old_sha256:'a'.repeat(64),new_sha256:sha}]}};
 const prior={...d,public:{...d.public,sha256:'a'.repeat(64)}};
 assert.equal(selectDelta(wrap(prior),wrap(repair))[0].bytes,true);
 await assert.rejects(verifyProduction(wrap(prior),wrap(repair),{fetchImpl:fake({badRepair:true}).fn}),/canonical identity mismatch/);
});
test('rejects duplicate IDs, path swaps, removals and missing exact digest',()=>{
 assert.throws(()=>selectDelta(wrap(d),wrap()),/removal/);
 assert.throws(()=>selectDelta(wrap(d),wrap({...d,public:{...d.public,pdf:'documents/test/other.pdf'}})),/path changed/);
 assert.throws(()=>selectDelta(wrap(),wrap(d,d)),/Duplicate ID/);
 assert.throws(()=>selectDelta(wrap(),wrap({...d,public:{...d.public,sha256:'bad'}})));
});

test('authorized web-only verifies both live D1 anchors without PDF downloads',async()=>{
 const {fn,calls}=fake();
 const options={webOnly:true,expectedRevision:'a'.repeat(40),fetchImpl:fn};
 const r=await verifyProduction(wrap(d),wrap(d),options);
 assert.equal(r.status,'live_readback_verified');assert.equal(r.changed_documents,0);assert.equal(r.downloaded_pdfs,0);
 assert.equal(r.hosts.length,2);assert.equal(calls.filter(x=>x.path==='/api/release').length,2);
 assert.equal(calls.filter(x=>x.path.endsWith('.pdf')).length,0);
 for(const invalid of [{badRevision:true},{missing:true},{drift:true}])
  await assert.rejects(verifyProduction(wrap(d),wrap(d),{...options,fetchImpl:fake(invalid).fn}));
 await assert.rejects(verifyProduction(wrap(),wrap(d),options));
});


test('prepared 10 and 30 document batches preserve all HEAD/GET checks with bounded concurrency',async()=>{
 for(const size of [10,30]){
  const docs=Array.from({length:size},(_,i)=>({...d,id:'doc-test-'+i,public:{...d.public,pdf:'documents/test/'+i+'.pdf'}}));
  const rows=docs.map(x=>({id:x.id,pdf:'/'+x.public.pdf,sha256:sha,registry_sha256:sha,title_cs:x.user_title,title_en:x.title_en,date:x.timeline_date,issue_date:x.issue_date,side:x.submission_side,document_type:x.document_type,institution_id:x.institution_id}));
  const calls=[];let active=0,peak=0;
  const fn=async(url,{method,redirect,cache})=>{
   const u=new URL(url),headers={'x-cannainsider-version':version};assert.equal(redirect,'error');assert.equal(cache,'no-store');
   if(u.pathname==='/api/registry')return new Response(JSON.stringify({counts:{total:size},documents:rows}),{headers});
   if(u.pathname==='/data/documents-2026.json')return new Response(JSON.stringify(wrap(...docs)),{headers});
   if(u.pathname==='/chronology/'){const lang=u.searchParams.get('lang');return new Response('<html lang="'+lang+'">'+docs.map(x=>'<a href="/'+x.public.pdf+'">'+(lang==='cs'?x.user_title:x.title_en)+'</a>').join('')+'</html>',{headers});}
   active++;peak=Math.max(peak,active);calls.push([u.hostname,u.pathname,method].join(' '));
   await new Promise(resolve=>setTimeout(resolve,2));active--;
   return new Response(method==='HEAD'?null:bytes,{headers:{...headers,'content-type':'application/pdf','content-length':String(bytes.length)}});
  };
  const t=performance.now();const result=await verifyProduction(wrap(),wrap(...docs),{fetchImpl:fn});
  assert.equal(result.downloaded_pdfs,size);assert.equal(calls.length,8*size);assert.equal(new Set(calls).size,calls.length);
  assert.ok(peak>1&&peak<=6);assert.equal(active,0);
  console.log('PERF synthetic batch='+size+' seconds='+((performance.now()-t)/1000).toFixed(3)+' requests='+calls.length+' peak='+peak);
 }
});

test('parallel PDF verification drains started reads before rejecting a corrupt response',async()=>{
 const original=fake().fn;let active=0,peak=0;
 const fn=async(url,options)=>{
  if(!new URL(url).pathname.endsWith('.pdf'))return original(url,options);
  active++;peak=Math.max(peak,active);
  try{
   await new Promise(resolve=>setTimeout(resolve,5));
   if(options.method==='GET'&&new URL(url).hostname==='www.cannainsider.eu')return fake({corrupt:true}).fn(url,options);
   return original(url,options);
  }finally{active--;}
 };
 await assert.rejects(verifyProduction(wrap(),wrap(d),{fetchImpl:fn}),/PDF SHA-256/);
 assert.equal(active,0);assert.ok(peak>1);
});

test('OUT01 grouped chronology checks full raw membership, each exact technical part and both live marker homes',async()=>{
 const parent='doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni',original='33e5db7f0c5e21b74d8220343abe50b74293513f0ddd5ee281ebd4fb05abead4';
 const pins=[['d0dc0e3352bc59959e43feb750965e2c9a430ce97b2d34a5a69c08cd99dd836b',21],['7a56277f04c027867fc6e7fb0b45ca62068f8d946d62f9cc46fa868ceaf4dd0a',48],['b05fbba2cd61452077dc0967fe7addbee4127d47f3ad8a3aade6a206967dfcd9',63],['a4ac9b8563bb8f51ff36e1852926cfe253b5cf51dfd004691efce8a89447e463',78],['4e358291e796bbc686100ffe96a84174fc50ab95761ad43bec6b95cbcfd66349',93],['0b1c9d9c440c36353bdb6fa8e927c2b24639a96b58399295037af4e3fcc3365d',107]];
 const parts=pins.map(([hash,last],i)=>{const first=i?pins[i-1][1]+1:1,id=parent+(i?'-part-0'+(i+1):''),pdf='documents/2026-12-15/'+parent.slice(7)+'-part-0'+(i+1)+'.pdf';return {id,pdf,hash,first,last,n:i+1};});
 const docs=parts.map((p,i)=>({id:p.id,issue_date:'2026-12-15',received_date:null,reference:'29 A 93/2026',submission_side:'outgoing_from_user_or_alliance',institution_id:'CZ-KS-BRN',document_type:i?'user_submission_attachment':'alliance_submission',...(i?{annex_index:i,parent_document_id:parent,relations:[{type:'priloha_k',target_id:parent}]}:{}),public:{pdf:p.pdf,sha256:p.hash,source_original_sha256:original,source_public_page_count:p.last-p.first+1,approval_receipt:'Six consecutive parts represent one source document. Part '+p.n+'/6, source pages '+p.first+'–'+p.last+' of 107; not an independent filing or newly appended court annex.'}}));
 docs.push(d);
 const canonical=wrap(...docs),reg={counts:{total:7},documents:docs.map(x=>({id:x.id,pdf:'/'+x.public.pdf,registry_sha256:x.public.sha256}))};
 const marker='<meta name="ci-chronology-technical-parts" content="out01-v1">';
 const html=(lang)=>{
  const en=lang==='en',counts={all:2,state:1,out:1,private:0,unknown:0};
  const nav='<nav aria-label="'+(en?'Record direction':'Směr listin')+'" class="ci-chron-nav">'+Object.entries(counts).map(([k,n])=>'<a '+(k==='all'?'aria-current="page" ':'')+'href="/chronology/?lang='+lang+'&amp;side='+k+'">Filter ('+n+')</a>').join('')+'</nav>';
  const summary=en?'Showing 2 records of 2 logical entries (7 registered records). Sorted by the documented chronology date (issue date when it is the chronology date). ':'Zobrazeno 2 položek z 2 položek (7 evidenčních záznamů). Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie). ';
  const group='<details data-technical-parts><summary>'+(en?'6 technical parts · one 107-page submission':'6 technických částí · 107 stran jednoho podání')+'</summary><p>'+(en?'Not separate filings or new procedural annexes. Dispatch and delivery are not independently established.':'Nejde o samostatná podání ani nové procesní přílohy. Odeslání ani doručení není nezávisle doloženo.')+'</p>'+parts.map(p=>'<div data-technical-part-id="'+p.id+'"'+(p.n===1?'':' id="'+p.id+'"')+'><a href="/'+p.pdf+'">'+(en?'Part ':'Část ')+p.n+' · '+(en?'source pages ':'původní strany ')+p.first+'–'+p.last+' · PDF</a> · <a href="/explorer/?lang='+lang+'&amp;view=all#'+p.id+'">'+(en?'Record':'Listina')+'</a></div>').join('')+'</details>';
  const row=(x,side,extra='')=>'<li id="'+x.id+'" data-document-id="'+x.id+'" data-direction="'+side+'"><a href="/'+x.public.pdf+'">Test</a>'+extra+'</li>';
  return '<html lang="'+lang+'"><main><h1>Test</h1><p>'+summary+'</p>'+nav+'<ol>'+row(d,'state')+row(docs[0],'out',group)+'</ol></main></html>';
 };
 const fetcher=({edit=x=>x,homeMismatch=false,raw=canonical}={})=>async url=>{
  const u=new URL(url),headers={'x-cannainsider-version':version};const json=x=>new Response(JSON.stringify(x),{headers});
  if(u.pathname==='/api/release')return json({version,runtime_revision:'a'.repeat(40),runtime_snapshot_sha256:'b'.repeat(64)});
  if(u.pathname==='/data/documents-2026.json')return json(raw);
  if(u.pathname==='/api/registry')return json(reg);
  if(u.pathname==='/snapshot/index.html'||u.pathname==='/snapshot/en.html')return new Response(homeMismatch&&u.pathname.endsWith('en.html')?'':marker,{headers});
  if(u.pathname==='/chronology/')return new Response(edit(html(u.searchParams.get('lang'))),{headers});
  throw Error('unexpected path '+u.pathname);
 };
 const opts={webOnly:true,expectedRevision:'a'.repeat(40),chronologyContext:true};
 assert.equal((await verifyProduction(canonical,canonical,{...opts,fetchImpl:fetcher()})).status,'live_readback_verified');
 for(const edit of [h=>h.replace('part-02.pdf','wrong.pdf'),h=>h.replace('22–48','23–48'),h=>h.replace('data-technical-part-id=','data-incorrect-id='),h=>h.replace('data-technical-parts','wrong'),h=>h.replace(' (2)',' (7)'),h=>h.replace('7 registered records','6 registered records'),h=>h.replace('7 evidenčních záznamů','6 evidenčních záznamů'),h=>h.replace('2 logical entries (7 registered records)','2 total'),h=>h.replace('2 položek (7 evidenčních záznamů)','2 listin')])
  await assert.rejects(verifyProduction(canonical,canonical,{...opts,fetchImpl:fetcher({edit})}),ChronologyContractMismatch);
 await assert.rejects(verifyProduction(canonical,canonical,{...opts,fetchImpl:fetcher({homeMismatch:true})}),e=>!(e instanceof ChronologyContractMismatch)&&/markers differ/.test(e.message));
 const originalFetch=fetcher();
 await assert.rejects(verifyProduction(canonical,canonical,{...opts,fetchImpl:async url=>{
  if(new URL(url).pathname==='/chronology/')throw new TypeError('simulated network error');
  return originalFetch(url);
 }}),e=>!(e instanceof ChronologyContractMismatch)&&/simulated network error/.test(e.message));
 const raw=structuredClone(canonical);raw.documents[1].public.sha256='0'.repeat(64);
 await assert.rejects(verifyProduction(canonical,canonical,{...opts,fetchImpl:fetcher({raw})}),/exact public PDF identity/);
});
