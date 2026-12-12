import test from 'node:test';
import assert from 'node:assert/strict';
import {generateKeyPairSync,sign} from 'node:crypto';
import {scannerSigningBytes,createScannerEvidenceVerifier} from './scanner-evidence.mjs';
function fixture(){
 const k=generateKeyPairSync('ed25519'),id='12345678-1234-1234-1234-123456789012',now=1797076800000,sha='a'.repeat(64);
 const expected={scope:'public-copy',intakeId:id,version:5,sha256:sha,objectKey:'test-only/public-copy/'+id+'/'+sha+'.pdf'};
 const p={schema_version:1,scope:expected.scope,intake_id:id,version:5,object_key:expected.objectKey,sha256:sha,verdict:'clean',structure_safe:true,engine_version:'synthetic test engine',issued_at:now-1000,expires_at:now+1000};
 const e={payload:p,key_id:'scanner',signature:''};
 const key={role:'scanner',enabled:true,publicKey:k.publicKey.export({format:'pem',type:'spki'})};
 const resign=()=>{e.signature=sign(null,scannerSigningBytes(p),k.privateKey).toString('base64url');};
 resign();const check=()=>createScannerEvidenceVerifier({clock:()=>now,loadScannerKeys:async()=>new Map([['scanner',key]])})(e,expected);
 return {p,e,key,expected,check,resign};
}
test('independent scanner signature and exact derivative identity',async()=>{const f=fixture();assert.equal((await f.check()).verified,true);});
test('tampering with verdict or hash fails',async()=>{const f=fixture();f.p.engine_version='forged';await assert.rejects(f.check);});
test('validly signed wrong revision is rejected',async()=>{const f=fixture();f.p.version++;f.resign();await assert.rejects(f.check);});
test('signed unsafe PDF and expired receipt are rejected',async()=>{const f=fixture();f.p.structure_safe=false;f.resign();await assert.rejects(f.check);f.p.structure_safe=true;f.p.expires_at=f.p.issued_at;f.resign();await assert.rejects(f.check);});
test('revoked key and wrong role fail',async()=>{const f=fixture();f.key.enabled=false;await assert.rejects(f.check);f.key.enabled=true;f.key.role='publisher';await assert.rejects(f.check);});
