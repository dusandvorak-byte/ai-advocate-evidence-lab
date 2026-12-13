import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {createProductionAtomicPublisher} from './private-publication-bridge.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const canon=v=>Array.isArray(v)?v.map(canon):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canon(v[k])])):v;
const enc=v=>Buffer.from(JSON.stringify(canon(v)));
const version='12345678-1234-1234-1234-123456789012';
function fixture(t){
 const db=new DatabaseSync(':memory:');t.after(()=>db.close());
 db.exec('PRAGMA foreign_keys=ON;');
 for(const f of ['schema.sql','native-public-metadata.sql','native-public-metadata-dates.sql','native-release-authorization.sql'])db.exec(readFileSync(new URL(f,import.meta.url),'utf8'));
 const bytes=Buffer.from('%PDF-test-only\n%%EOF'),d={document_id:'doc-test-only',revision:1,source_sha256:sha('synthetic'),public_sha256:sha(bytes),url_path:'/documents/test-only.pdf',byte_length:bytes.length,timeline_date:'2026-12-13',title_cs:'Test',title_en:'Test EN',issue_date:'2026-12-12',received_date:null,document_type:'state_record',submission_side:'incoming_from_state_or_public_institution',institution_id:'CZ-MS-PHA',reference:'Test',archive_number:null,recipients:[]};
 const grant={request_id:'a'.repeat(32),environment:'production',contract_version:2,operation:'create',request_sha256:sha('test-only-request'),document_id:d.document_id,public_sha256:d.public_sha256,metadataBytes:enc(d),publicBytes:bytes,metadata_sha256:sha(enc(d)),fence_sha256:sha('test-only-fence'),expires_at_s:Math.floor(Date.now()/1000)+60};
 const reserve=()=>db.prepare('INSERT INTO native_release_authorizations VALUES (?,?,?,?,?,?,?,?)').run(grant.request_id,grant.request_sha256,grant.document_id,grant.public_sha256,grant.metadata_sha256,grant.fence_sha256,grant.expires_at_s,'reserved');
 const f={grant,d,db,objects:new Map(),events:[],reserve,liveFail:false,beforeBatch:null};
 const wrap=(q,args=[])=>({bind(...v){return wrap(q,v);},first:async()=>db.prepare(q).get(...args),all:async()=>({success:true,results:db.prepare(q).all(...args)}),execute:()=>db.prepare(q).run(...args)});
 const DB={prepare:q=>wrap(q),batch:async stmts=>{f.events.push('batch');if(f.beforeBatch)f.beforeBatch();db.exec('BEGIN IMMEDIATE');try{const results=stmts.map(s=>({success:true,meta:{changes:s.execute().changes}}));db.exec('COMMIT');return results;}catch(e){db.exec('ROLLBACK');throw e;}}};
 const PUBLIC_PDF={async put(k,b,o){f.events.push('put');assert.equal(o.onlyIf.get('If-None-Match'),'*');if(!f.objects.has(k))f.objects.set(k,Buffer.from(b));},async get(k){const b=f.objects.get(k);return b?{size:b.length,customMetadata:{sha256:k.slice(0,-4)},arrayBuffer:async()=>b}:null;}};
 const fetchImpl=async(u,opts)=>{
  if(f.liveFail)throw Error('network');
  const p=new URL(u),h={'x-cannainsider-version':version};assert.ok(['cannainsider.eu','www.cannainsider.eu'].includes(p.host));
  if(p.pathname===d.url_path)return new Response(opts.method==='HEAD'?null:bytes,{headers:{...h,'content-type':'application/pdf','content-length':String(bytes.length)}});
  let obj,status=200;
  if(p.pathname==='/api/chronology')obj=[{id:d.document_id,url_path:d.url_path,sha256:d.public_sha256,timeline_date:d.timeline_date,title:d[p.searchParams.get('lang')==='en'?'title_en':'title_cs']}];
  else if(p.pathname==='/api/registry')obj={counts:{total:1},documents:[{id:d.document_id,pdf:d.url_path,sha256:d.public_sha256,date:d.timeline_date,title_cs:d.title_cs,title_en:d.title_en,side:d.submission_side,document_type:d.document_type,institution_id:d.institution_id,issue_date:d.issue_date}]};
  else if(p.pathname==='/data/documents-2026.json')obj={documents:[{id:d.document_id,public:{pdf:d.url_path.slice(1),sha256:d.public_sha256},issue_date:d.issue_date,received_date:d.received_date,timeline_date:d.timeline_date,submission_side:d.submission_side,institution_id:d.institution_id,document_type:d.document_type,reference:d.reference,user_title:d.title_cs,title_en:d.title_en}]};
  else if(p.pathname==='/data/justice-slalom.json')obj={filings:d.archive_number===null?0:1,rows:d.recipients.map(r=>({...r,document_id:d.document_id,archive_number:d.archive_number,pdf:d.url_path.slice(1),pdf_sha256:d.public_sha256}))};
  else if(p.pathname==='/private/x.pdf')status=404;
  else if(p.pathname==='/index.html')status=405;
  return new Response(obj===undefined?null:JSON.stringify(obj),{status,headers:h});
 };
 f.run=()=>createProductionAtomicPublisher({DB,PUBLIC_PDF,resolveAuthorizedRelease:async()=>f.grant,expectedVersion:version,fetchImpl})(grant.request_id);
 f.count=table=>db.prepare('SELECT count(*) n FROM '+table).get().n;
 f.state=()=>db.prepare('SELECT state FROM native_release_authorizations WHERE request_id=?').get(grant.request_id)?.state;
 return f;
}
test('exact reserved identity consumes atomically with document and explicit metadata',async t=>{
 const f=fixture(t);f.reserve();const result=await f.run();
 assert.equal(result.status,'live_readback_verified');assert.equal(f.count('publications'),1);assert.equal(f.count('native_document_metadata'),1);assert.equal(f.count('native_release_commits'),1);assert.equal(f.state(),'consumed');
 assert.equal(f.db.prepare('SELECT issue_date FROM native_document_metadata').get().issue_date,f.d.issue_date);
 assert.equal(f.db.prepare('SELECT received_date FROM native_document_metadata').get().received_date,null);
 await assert.rejects(f.run);assert.equal(f.count('publications'),1);
});
test('unprovisioned authority reservation prevents R2 and database writes',async t=>{const f=fixture(t);await assert.rejects(f.run,/reservation missing/);assert.deepEqual(f.events,[]);assert.equal(f.count('publications'),0);});
test('changed metadata or wrong fence stops before R2',async t=>{
 const f=fixture(t);f.reserve();const old=f.grant.metadataBytes;f.grant.metadataBytes=enc({...f.d,issue_date:'2026-12-10'});await assert.rejects(f.run);f.grant.metadataBytes=old;f.grant.fence_sha256='0'.repeat(64);await assert.rejects(f.run,/Reservation binding mismatch/);assert.deepEqual(f.events,[]);
});
test('revocation exactly at transaction boundary rolls back publication and metadata',async t=>{
 const f=fixture(t);f.reserve();f.beforeBatch=()=>f.db.prepare("UPDATE native_release_authorizations SET state='revoked' WHERE request_id=?").run(f.grant.request_id);
 await assert.rejects(f.run,/current exact reservation/);assert.equal(f.count('publications'),0);assert.equal(f.count('native_document_metadata'),0);assert.equal(f.count('native_release_commits'),0);assert.equal(f.state(),'revoked');
});
test('metadata write failure rolls back first insert and leaves authorization reserved',async t=>{
 const f=fixture(t);f.reserve();f.db.exec("CREATE TRIGGER test_fail BEFORE INSERT ON native_document_metadata BEGIN SELECT RAISE(ABORT,'test metadata failure'); END");
 await assert.rejects(f.run,/test metadata failure/);assert.equal(f.count('publications'),0);assert.equal(f.count('native_release_commits'),0);assert.equal(f.state(),'reserved');
});
test('postcommit network failure retains exact committed row, refuses blind retry',async t=>{
 const f=fixture(t);f.reserve();f.liveFail=true;await assert.rejects(f.run,/network/);assert.equal(f.count('publications'),1);assert.equal(f.state(),'consumed');await assert.rejects(f.run);assert.equal(f.count('publications'),1);
});
test('noncanonical duplicate metadata and unsupported replacement rejected',async t=>{
 const f=fixture(t);f.grant.metadataBytes=Buffer.from(f.grant.metadataBytes.toString().replace('{','{"revision":1,'));f.grant.metadata_sha256=sha(f.grant.metadataBytes);await assert.rejects(f.run,/Canonical approved metadata required/);
 f.grant.operation='replace';await assert.rejects(f.run);assert.deepEqual(f.events,[]);
});

function outgoing(f){
 Object.assign(f.d,{document_type:'user_submission',submission_side:'outgoing_from_user_or_alliance',archive_number:167,recipients:[{recipient_id:'CZ-MS-PHA',recipient_order:0,recipient_cs:'Soud',recipient_en:'Court',role:'primary',reference:'Test'},{recipient_id:'CZ-CAK',recipient_order:1,recipient_cs:'Komora',recipient_en:'Bar',role:'copy',reference:'Test'}]});
 f.grant.metadataBytes=enc(f.d);f.grant.metadata_sha256=sha(f.grant.metadataBytes);
}
test('outgoing publication commits all recipients and verifies both domains',async t=>{
 const f=fixture(t);outgoing(f);f.reserve();assert.equal((await f.run()).status,'live_readback_verified');assert.equal(f.count('native_filing_recipients'),2);assert.equal(f.state(),'consumed');
});
test('last recipient failure rolls back every prior statement and preserves reservation',async t=>{
 const f=fixture(t);outgoing(f);f.reserve();f.db.exec("CREATE TRIGGER test_recipient_failure BEFORE INSERT ON native_filing_recipients WHEN NEW.recipient_order=1 BEGIN SELECT RAISE(ABORT,'test last recipient failure'); END");
 await assert.rejects(f.run,/test last recipient failure/);
 for(const table of ['publications','native_document_metadata','native_filing_recipients','native_release_commits'])assert.equal(f.count(table),0);
 assert.equal(f.state(),'reserved');
});

test('revoked authorization cannot be resurrected with INSERT OR REPLACE even without recursive triggers',async t=>{
 const f=fixture(t);f.db.exec('PRAGMA recursive_triggers=OFF');f.reserve();
 f.db.prepare("UPDATE native_release_authorizations SET state='revoked' WHERE request_id=?").run(f.grant.request_id);
 const replace=f.db.prepare('INSERT OR REPLACE INTO native_release_authorizations VALUES (?,?,?,?,?,?,?,?)');
 const g=f.grant,values=[g.request_id,g.request_sha256,g.document_id,g.public_sha256,g.metadata_sha256,g.fence_sha256,g.expires_at_s,'reserved'];
 assert.throws(()=>replace.run(...values),/fresh reservation required/);
 for(const [index,other] of [[0,'b'.repeat(32)],[1,sha('other request')],[5,sha('other fence')]]){
  const copy=[...values];copy[index]=other;
  assert.throws(()=>replace.run(...copy),/fresh reservation required/);
 }
 assert.equal(f.state(),'revoked');await assert.rejects(f.run);assert.equal(f.count('publications'),0);assert.deepEqual(f.events,[]);
});
test('replacement cannot evict an active reservation for the same document',t=>{
 const f=fixture(t);f.db.exec('PRAGMA recursive_triggers=OFF');f.reserve();const g=f.grant;
 assert.throws(()=>f.db.prepare('INSERT OR REPLACE INTO native_release_authorizations VALUES (?,?,?,?,?,?,?,?)').run('b'.repeat(32),sha('other request'),g.document_id,g.public_sha256,g.metadata_sha256,sha('other fence'),g.expires_at_s,'reserved'),/fresh reservation required/);
 assert.equal(f.state(),'reserved');assert.equal(f.count('native_release_authorizations'),1);
});
test('revoked document may receive a new reservation with genuinely new identities',t=>{
 const f=fixture(t);f.reserve();const g=f.grant;
 f.db.prepare("UPDATE native_release_authorizations SET state='revoked' WHERE request_id=?").run(g.request_id);
 f.db.prepare('INSERT INTO native_release_authorizations VALUES (?,?,?,?,?,?,?,?)').run('b'.repeat(32),sha('other request'),g.document_id,g.public_sha256,g.metadata_sha256,sha('other fence'),g.expires_at_s,'reserved');
 assert.equal(f.state(),'revoked');assert.equal(f.count('native_release_authorizations'),2);
});
test('commit replacement cannot rewrite immutable history',async t=>{
 const f=fixture(t);f.db.exec('PRAGMA recursive_triggers=OFF');f.reserve();await f.run();
 assert.throws(()=>f.db.exec('INSERT OR REPLACE INTO native_release_commits SELECT * FROM native_release_commits'),/current exact reservation/);
 assert.equal(f.count('native_release_commits'),1);assert.equal(f.state(),'consumed');
});
