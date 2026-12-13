import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generateKeyPairSync,sign,createHash} from 'node:crypto';
import {createGoogleOwnerIdentity,inspectGoogleProvider,loadGoogleJwks,GOOGLE_ISSUER,GOOGLE_DISCOVERY,GOOGLE_JWKS} from './google-owner-identity.mjs';
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const jwks={keys:[{...publicKey.export({format:'jwk'}),kid:'fixture',alg:'RS256',use:'sig'}]};
const clientId='123-fixture.apps.googleusercontent.com',ownerSub='123456789';
const now=1797105600000,s=Math.floor(now/1000);
const requestBytes=Buffer.from('synthetic immutable request');
const challenge={state:'pending',nonce:'a'.repeat(64),requestSha256:createHash('sha256').update(requestBytes).digest('hex'),issuedMs:now-60000,expiresMs:now+60000};
const b64=o=>Buffer.from(JSON.stringify(o)).toString('base64url');
function token(patch={},header={}){
 const h=b64({alg:'RS256',typ:'JWT',kid:'fixture',...header});
 const p=b64({iss:GOOGLE_ISSUER,sub:ownerSub,aud:clientId,azp:clientId,nonce:challenge.nonce,iat:s-5,exp:s+3595,auth_time:s-10,amr:['pwd','mfa'],...patch});
 return h+'.'+p+'.'+sign('RSA-SHA256',Buffer.from(h+'.'+p),privateKey).toString('base64url');
}
const make=(patch={})=>createGoogleOwnerIdentity({clientId,ownerSub,lookupRoles:async()=>['publisher'],loadJwks:async()=>jwks,clock:()=>now,...patch});
const run=(patch={},c=challenge,r=requestBytes,header={})=>make()({authorization:'Bearer '+token(patch,header),challenge:c,requestBytes:r});
test('exact signed identity with MFA and challenge, not publication authorization',async()=>{
 const v=await run();assert.equal(v.identityVerified,true);assert.equal(v.challengeConsumptionRequired,true);assert.equal(v.publicationAuthorized,false);
});
for(const [name,patch,err] of [
 ['owner',{sub:'999'},/WRONG_OWNER/],['audience',{aud:'other'},/Invalid OIDC claims/],
 ['authorized party',{azp:'other'},/WRONG_AUTHORIZED_PARTY/],['multiple audiences',{aud:[clientId,'other']},/WRONG_AUTHORIZED_PARTY/],
 ['nonce',{nonce:'b'.repeat(64)},/WRONG_NONCE/],['missing MFA',{amr:undefined},/MFA_REQUIRED/],
 ['missing authentication time',{auth_time:undefined},/AUTHENTICATION_NOT_FRESH/],
 ['stale authentication',{auth_time:s-61},/AUTHENTICATION_NOT_FRESH/],
 ['stale token',{iat:s-301,auth_time:s-302},/TOKEN_NOT_FRESH/],
 ['future token',{iat:s+1},/TOKEN_NOT_FRESH/],['expired token',{exp:s},/Invalid OIDC claims/],
 ['wrong issuer',{iss:'https://example.invalid'},/Invalid OIDC claims/],
])test(name,async()=>assert.rejects(()=>run(patch),err));
test('expired or consumed challenge',async()=>{
 await assert.rejects(()=>run({}, {...challenge,expiresMs:now}),/CHALLENGE_EXPIRED/);
 await assert.rejects(()=>run({}, {...challenge,state:'consumed'}),/CHALLENGE_BINDING/);
});
test('changed request',async()=>assert.rejects(()=>run({},challenge,Buffer.from('changed')),/CHALLENGE_BINDING/));
test('unknown key',async()=>assert.rejects(()=>run({},challenge,requestBytes,{kid:'unknown'}),/Unknown or ambiguous/));
test('server role required',async()=>assert.rejects(()=>make({lookupRoles:async()=>['viewer']})({authorization:'Bearer '+token(),challenge,requestBytes}),/Forbidden/));
test('no client or owner configured',()=>{assert.throws(()=>make({clientId:''}),/GOOGLE_CLIENT_NOT_CONFIGURED/);assert.throws(()=>make({ownerSub:''}),/OWNER_SUBJECT_NOT_CONFIGURED/);});
test('pinned provider discovery and keys',async()=>{
 const seen=[];const fake=async(url,opts)=>{seen.push(url);assert.equal(opts.redirect,'error');const body=url===GOOGLE_DISCOVERY?{issuer:GOOGLE_ISSUER,jwks_uri:GOOGLE_JWKS,authorization_endpoint:GOOGLE_ISSUER+'/o/oauth2/v2/auth',token_endpoint:'https://oauth2.googleapis.com/token',id_token_signing_alg_values_supported:['RS256'],code_challenge_methods_supported:['S256']}:jwks;const res=new Response(JSON.stringify(body),{headers:{'content-type':'application/json'}});Object.defineProperty(res,'url',{value:url});return res;};
 assert.equal((await inspectGoogleProvider(fake)).pkceS256,true);assert.equal((await loadGoogleJwks(fake)).keys.length,1);assert.deepEqual(seen,[GOOGLE_DISCOVERY,GOOGLE_JWKS]);
});
test('reject discovery redirect or changed key URL',async()=>{
 const fake=async()=>{const r=new Response('{}',{headers:{'content-type':'application/json'}});Object.defineProperty(r,'url',{value:'https://other.invalid'});return r;};
 await assert.rejects(()=>inspectGoogleProvider(fake),/PROVIDER_HTTP_OR_REDIRECT/);
});
