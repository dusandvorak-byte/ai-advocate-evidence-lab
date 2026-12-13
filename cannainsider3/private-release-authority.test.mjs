import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import {createPrivateReleaseAuthority,retireReleaseAuthorityEpoch} from './private-release-authority.mjs';
const rsa=generateKeyPairSync('rsa',{modulusLength:2048}),ed=generateKeyPairSync('ed25519');
const sha=b=>createHash('sha256').update(b).digest('hex');
const canon=v=>Array.isArray(v)?v.map(canon):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canon(v[k])])):v;
const enc=v=>Buffer.from(JSON.stringify(canon(v)));
const iso=n=>new Date(Math.floor(n/1000)*1000).toISOString().replace('.000Z','Z');
function fixture(t){
 const db=new DatabaseSync(':memory:');t.after(()=>db.close());
 db.exec('PRAGMA foreign_keys=ON;');
 for(const f of ['schema.sql','native-public-metadata.sql','native-public-metadata-dates.sql','native-release-authorization.sql','native-release-authority-fence.sql'])db.exec(readFileSync(new URL(f,import.meta.url),'utf8'));
 const now=Date.now(),source=Buffer.from('%PDF-synthetic source'),pdf=Buffer.from('%PDF-synthetic\n%%EOF'),version='12345678-1234-1234-1234-123456789012';
 const d={document_id:'doc-authority-test',revision:1,source_sha256:sha(source),public_sha256:sha(pdf),url_path:'/documents/authority-test.pdf',byte_length:pdf.length,timeline_date:'2026-12-13',title_cs:'Test',title_en:'Test EN',issue_date:'2026-12-12',received_date:null,document_type:'state_record',submission_side:'incoming_from_state_or_public_institution',institution_id:'CZ-MS-PHA',reference:'Test',archive_number:null,recipients:[]};
 const trust={environment:'production',effectiveProduction:true,contractVersion:2,authorityEpoch:sha('epoch-1'),issuer:'https://synthetic.invalid',audience:'test-private',subject:'test-owner',keyId:'test-ed',requiredAssurance:'mfa',policySha256:sha('test-policy'),maxPdfBytes:20000,maxRequestLifetimeMs:300000,maxAssertionLifetimeMs:60000,publicKeyPem:ed.publicKey.export({type:'spki',format:'pem'})};
 db.prepare("INSERT INTO native_release_authority_epochs VALUES (?,?,?,'active')").run(trust.authorityEpoch,trust.policySha256,sha(trust.publicKeyPem));
 const r={schema_version:2,environment:'production',action:'publish',request_id:'a'.repeat(32),document_id:d.document_id,revision:1,source_sha256:d.source_sha256,source_byte_length:source.length,public_sha256:d.public_sha256,public_byte_length:pdf.length,metadata_sha256:sha(enc(d)),policy_sha256:trust.policySha256,review_sha256:sha('review'),structure_evidence_sha256:sha('structure'),privacy_evidence_sha256:sha('privacy'),review_mode:'owner-with-documented-privacy-checks',malware_scan_status:'not-performed',operation:'create',expected_previous_revision:null,expected_previous_public_sha256:null,issued_at:iso(now-1000),expires_at:iso(now+120000)};
 const f={db,d,r,trust,source,pdf,objects:new Map(),events:[],roles:['publisher'],badEvidence:false,mutate:false,failLive:false,beforeBatch:null,beforePut:null,beforeRoleLookup:null};
 const wrap=(q,args=[])=>({sql:q,bind(...v){return wrap(q,v)},first:async()=>db.prepare(q).get(...args),all:async()=>({success:true,results:db.prepare(q).all(...args)}),run:async()=>({success:true,meta:{changes:db.prepare(q).run(...args).changes}}),execute:()=>db.prepare(q).run(...args)});
 const DB={prepare:q=>wrap(q),batch:async stmts=>{if(stmts.some(s=>s.sql.startsWith('INSERT INTO publications '))){f.events.push('batch');if(f.beforeBatch)await f.beforeBatch();}db.exec('BEGIN IMMEDIATE');try{const results=stmts.map(s=>({success:true,meta:{changes:s.execute().changes}}));db.exec('COMMIT');return results;}catch(e){db.exec('ROLLBACK');throw e;}}};
 const PUBLIC_PDF={async put(k,b,o){f.events.push('put');if(f.beforePut)await f.beforePut();assert.equal(o.onlyIf.get('If-None-Match'),'*');if(!f.objects.has(k))f.objects.set(k,Buffer.from(b));},async get(k){const b=f.objects.get(k);return b?{size:b.length,customMetadata:{sha256:k.slice(0,-4)},arrayBuffer:async()=>b}:null;}};
 const fetchImpl=async(u,opts)=>{
  if(f.failLive)throw Error('network');
  const p=new URL(u),h={'x-cannainsider-version':version};assert.ok(['cannainsider.eu','www.cannainsider.eu'].includes(p.host));
  if(p.pathname===d.url_path)return new Response(opts.method==='HEAD'?null:pdf,{headers:{...h,'content-type':'application/pdf','content-length':String(pdf.length)}});
  let obj,status=200;
  if(p.pathname==='/api/chronology')obj=[{id:d.document_id,url_path:d.url_path,sha256:d.public_sha256,timeline_date:d.timeline_date,title:d[p.searchParams.get('lang')==='en'?'title_en':'title_cs']}];
  else if(p.pathname==='/api/registry')obj={counts:{total:1},documents:[{id:d.document_id,pdf:d.url_path,sha256:d.public_sha256,date:d.timeline_date,title_cs:d.title_cs,title_en:d.title_en,side:d.submission_side,document_type:d.document_type,institution_id:d.institution_id,issue_date:d.issue_date}]};
  else if(p.pathname==='/data/documents-2026.json')obj={documents:[{id:d.document_id,public:{pdf:d.url_path.slice(1),sha256:d.public_sha256},issue_date:d.issue_date,received_date:d.received_date,timeline_date:d.timeline_date,submission_side:d.submission_side,institution_id:d.institution_id,document_type:d.document_type,reference:d.reference,user_title:d.title_cs,title_en:d.title_en}]};
  else if(p.pathname==='/data/justice-slalom.json')obj={filings:0,rows:[]};
  else if(p.pathname==='/private/x.pdf')status=404;
  else if(p.pathname==='/index.html')status=405;
  return new Response(obj===undefined?null:JSON.stringify(obj),{status,headers:h});
 };
 const base={DB,PUBLIC_PDF,loadTrust:async()=>f.trust,loadJwks:async()=>({keys:[{...rsa.publicKey.export({format:'jwk'}),kid:'test-rsa',alg:'RS256'}]}),lookupRoles:async()=>{if(f.beforeRoleLookup)await f.beforeRoleLookup();return f.roles;},
  loadRequest:async()=>({requestBytes:enc(f.r),sourceBytes:f.source,publicBytes:f.mutate?Buffer.from('changed'):f.pdf,metadataBytes:enc(f.d)}),
  verifyEvidence:async x=>({status:f.badEvidence?'blocked':'verified-effective-v2',authorityEpoch:f.trust.authorityEpoch,requestSha256:x.requestSha256,policySha256:x.policySha256,sourceSha256:sha(x.sourceBytes),publicSha256:sha(x.publicBytes),metadataSha256:sha(x.metadataBytes),reviewSha256:r.review_sha256,structureEvidenceSha256:r.structure_evidence_sha256,privacyEvidenceSha256:r.privacy_evidence_sha256,malwareScanStatus:'not-performed',unresolvedFindings:0}),
  signOwnerAssertion:async b=>{f.events.push('sign');return sign(null,b,ed.privateKey)},expectedVersion:version,clock:()=>now,fetchImpl};
 f.service=createPrivateReleaseAuthority(base);f.retire=()=>retireReleaseAuthorityEpoch({DB,epochSha256:trust.authorityEpoch});
 f.auth=(override={})=>{
  const head=Buffer.from(JSON.stringify({alg:'RS256',typ:'JWT',kid:'test-rsa'})).toString('base64url');
  const claims=Buffer.from(JSON.stringify({iss:trust.issuer,sub:trust.subject,aud:trust.audience,iat:Math.floor(now/1000)-10,auth_time:Math.floor(now/1000)-15,exp:Math.floor(now/1000)+60,amr:['mfa'],...override})).toString('base64url');
  return 'Bearer '+head+'.'+claims+'.'+sign('RSA-SHA256',Buffer.from(head+'.'+claims),rsa.privateKey).toString('base64url');
 };
 f.request=()=>({requestId:r.request_id,requestSha256:sha(enc(f.r))});
 f.run=(authorization=f.auth(),request=f.request())=>f.service.approveAndPublish({authorization,request});
 f.count=table=>db.prepare('SELECT count(*) n FROM '+table).get().n;
 f.state=()=>db.prepare('SELECT state FROM native_release_authorizations WHERE request_id=?').get(r.request_id)?.state;
 return f;
}
test('real signed owner session and pinned evidence reserve and atomically publish exactly once',async t=>{
 const f=fixture(t);assert.equal((await f.run()).status,'live_readback_verified');assert.equal(f.count('publications'),1);assert.equal(f.state(),'consumed');await assert.rejects(f.run);assert.equal(f.count('publications'),1);
});
test('inactive effective policy cannot issue or publish',async t=>{const f=fixture(t);f.trust.effectiveProduction=false;await assert.rejects(f.run);assert.deepEqual(f.events,[]);assert.equal(f.count('native_release_authorizations'),0);});
test('wrong owner, missing MFA, role or stale session fail before writes',async t=>{
 const f=fixture(t);for(const claims of [{sub:'other'},{amr:[]},{iat:Math.floor(Date.now()/1000)-400},{auth_time:Math.floor(Date.now()/1000)-86400},{auth_time:undefined},{auth_time:Math.floor(Date.now()/1000)+30}])await assert.rejects(f.run(f.auth(claims)));f.roles=['viewer'];await assert.rejects(f.run);assert.deepEqual(f.events,[]);assert.equal(f.count('native_release_authorizations'),0);
});
test('approval digest and private bytes are exact and evidence must be verified',async t=>{
 const f=fixture(t);await assert.rejects(f.run(f.auth(),{...f.request(),requestSha256:'0'.repeat(64)}));f.mutate=true;await assert.rejects(f.run);f.mutate=false;f.badEvidence=true;await assert.rejects(f.run);assert.deepEqual(f.events,[]);assert.equal(f.count('native_release_authorizations'),0);
});
test('metadata source hash must match approved original even when metadata digest matches',async t=>{
 const f=fixture(t);f.d.source_sha256=sha('other');f.r.metadata_sha256=sha(enc(f.d));await assert.rejects(f.run);assert.deepEqual(f.events,[]);
});
test('authenticated revocation at commit boundary aborts all publication writes',async t=>{
 const f=fixture(t);f.beforeBatch=()=>f.service.revoke({authorization:f.auth(),request:f.request()});await assert.rejects(f.run,/current exact reservation/);assert.equal(f.state(),'revoked');assert.equal(f.count('publications'),0);assert.equal(f.count('native_release_commits'),0);
});
test('network uncertainty after commit must not create duplicates',async t=>{
 const f=fixture(t);f.failLive=true;await assert.rejects(f.run,/network/);assert.equal(f.state(),'consumed');await assert.rejects(f.run);assert.equal(f.count('publications'),1);
});

test('trust or evidence invalidated during object staging is rechecked before publication',async t=>{
 for(const kind of ['trust','evidence']){
  const f=fixture(t);
  f.beforePut=()=>{if(kind==='trust')f.trust.effectiveProduction=false;else f.badEvidence=true;};
  await assert.rejects(f.run);
  assert.equal(f.count('publications'),0);assert.equal(f.count('native_release_commits'),0);
 }
});
test('durable authority retirement after final JS check wins over publication commit',async t=>{
 const f=fixture(t);f.beforeBatch=()=>f.retire();
 await assert.rejects(f.run,/current effective authority epoch|current exact reservation/);
 assert.equal(f.state(),'revoked');assert.equal(f.count('publications'),0);assert.equal(f.count('native_release_commits'),0);
 assert.throws(()=>f.db.prepare("INSERT OR REPLACE INTO native_release_authority_epochs VALUES (?,?,?,'active')").run(f.trust.authorityEpoch,f.trust.policySha256,sha(f.trust.publicKeyPem)),/fresh authority epoch/);
 assert.throws(()=>f.db.prepare("UPDATE native_release_authority_epochs SET state='active' WHERE epoch_sha256=?").run(f.trust.authorityEpoch),/only be retired/);
});
test('retirement during object staging invalidates current trust and revokes reservation',async t=>{
 const f=fixture(t);f.beforePut=()=>f.retire();await assert.rejects(f.run,/epoch inactive/);
 assert.equal(f.count('publications'),0);assert.equal(f.state(),'revoked');
});
test('revocation request is snapshotted before asynchronous owner authentication',async t=>{
 const f=fixture(t);f.beforeBatch=async()=>{
  const request=f.request();
  f.beforeRoleLookup=()=>{request.requestId='b'.repeat(32);request.requestSha256='0'.repeat(64);};
  const result=await f.service.revoke({authorization:f.auth(),request});
  assert.equal(result.requestId,f.r.request_id);
 };
 await assert.rejects(f.run,/current exact reservation/);assert.equal(f.state(),'revoked');assert.equal(f.count('publications'),0);
});

test('owner role removed during object staging is rechecked before publication',async t=>{
 const f=fixture(t);f.beforePut=()=>{f.roles=['viewer'];};
 await assert.rejects(f.run);assert.equal(f.count('publications'),0);assert.equal(f.count('native_release_commits'),0);
});
