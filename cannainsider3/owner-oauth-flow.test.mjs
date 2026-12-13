import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {generateKeyPairSync,sign,createHash} from 'node:crypto';
import {createOwnerOAuthFlow,OAUTH_SCHEMA} from './owner-oauth-flow.mjs';
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const clientId='123-fixture.apps.googleusercontent.com',ownerSub='123456789';
const redirectUri='https://private.example.invalid/oauth/callback';
const sessionId='a'.repeat(64),requestBytes=Buffer.from('synthetic request');
const jwks={keys:[{...publicKey.export({format:'jwk'}),kid:'fixture',alg:'RS256',use:'sig'}]};
function fixture(t,patch={}){
 const db=new DatabaseSync(':memory:');db.exec(OAUTH_SCHEMA);t.after(()=>db.close());
 let now=1797105600000, calls=0,last;
 const encode=v=>Buffer.from(JSON.stringify(v)).toString('base64url');
 const fetcher=async(url,opts)=>{
   calls++;last={url,opts};assert.equal(url,'https://oauth2.googleapis.com/token');
   assert.equal(opts.redirect,'error');assert.equal(opts.method,'POST');
   const row=db.prepare('SELECT * FROM owner_oauth_challenges').get();
   assert.equal(row.status,'consumed');assert.equal(row.verifier,null);assert.equal(row.nonce,null);
   const p=encode({iss:'https://accounts.google.com',sub:ownerSub,aud:clientId,azp:clientId,nonce:nonce,
      iat:Math.floor(now/1000),exp:Math.floor(now/1000)+3600,auth_time:Math.floor(now/1000),amr:['pwd','mfa'],...patch.claims});
   const h=encode({typ:'JWT',alg:'RS256',kid:'fixture'}),id_token=h+'.'+p+'.'+sign('RSA-SHA256',Buffer.from(h+'.'+p),privateKey).toString('base64url');
   const res=new Response(JSON.stringify(patch.body??{id_token,access_token:'never-return-this'}),{status:patch.status??200,headers:{'content-type':'application/json'}});
   Object.defineProperty(res,'url',{value:patch.url??url});return res;
 };
 const f=createOwnerOAuthFlow({db,clientId,clientSecret:'fixture-only',redirectUri,ownerSub,lookupRoles:async()=>['publisher'],loadJwks:async()=>jwks,clock:()=>now,fetcher,...patch.config});
 const a=f.begin({sessionId,requestBytes}),params=new URL(a.authorizationUrl).searchParams,nonce=params.get('nonce'),state=params.get('state');
 const args={state,code:'synthetic-code',sessionId,requestBytes};
 return {db,f,a,params,args,get calls(){return calls},get last(){return last},advance:()=>now+=300000};
}
test('authorization URL contains exact callback, PKCE and security claims',t=>{
 const x=fixture(t),p=x.params,row=x.db.prepare('SELECT * FROM owner_oauth_challenges').get();
 assert.equal(p.get('redirect_uri'),redirectUri);assert.equal(p.get('code_challenge_method'),'S256');
 assert.equal(p.get('code_challenge'),createHash('sha256').update(row.verifier).digest('base64url'));
 assert.equal(p.get('nonce'),row.nonce);assert.equal(p.get('access_type'),'online');
 assert.deepEqual(JSON.parse(p.get('claims')),{id_token:{amr:{essential:true},auth_time:{essential:true}}});
 assert.equal(p.has('client_secret'),false);assert.equal(x.a.publicationAuthorized,false);
});
test('single-use exchange returns verified identity but never tokens or authorization',async t=>{
 const x=fixture(t);const v=await x.f.finish(x.args);
 assert.equal(v.identityVerified,true);assert.equal(v.challengeConsumed,true);assert.equal(v.publicationAuthorized,false);
 assert.equal(v.requestSha256,createHash('sha256').update(requestBytes).digest('hex'));
 assert.equal(x.last.opts.body.get('grant_type'),'authorization_code');assert.equal(x.last.opts.body.get('redirect_uri'),redirectUri);
 assert.equal(x.last.opts.body.get('client_secret'),'fixture-only');assert.equal(x.last.opts.body.get('code_verifier').length,43);
 assert.equal(JSON.stringify(v).includes('never-return-this'),false);
 await assert.rejects(()=>x.f.finish(x.args),/STATE_NOT_ELIGIBLE/);assert.equal(x.calls,1);
});
test('wrong session, state or changed request cannot consume valid challenge',async t=>{
 const x=fixture(t);for(const patch of [{sessionId:'b'.repeat(64)},{state:'c'.repeat(64)},{requestBytes:Buffer.from('changed')}])
 await assert.rejects(()=>x.f.finish({...x.args,...patch}),/STATE_NOT_ELIGIBLE/);
 assert.equal(x.calls,0);assert.equal((await x.f.finish(x.args)).identityVerified,true);
});
test('expiry blocks exchange',async t=>{const x=fixture(t);x.advance();await assert.rejects(()=>x.f.finish(x.args),/STATE_NOT_ELIGIBLE/);assert.equal(x.calls,0);});
test('concurrent callback only consumes once',async t=>{const x=fixture(t);const r=await Promise.allSettled([x.f.finish(x.args),x.f.finish(x.args)]);assert.equal(r.filter(v=>v.status==='fulfilled').length,1);assert.equal(x.calls,1);});
for(const [name,patch,err] of [
 ['wrong owner',{claims:{sub:'99'}},/WRONG_OWNER/],['missing MFA',{claims:{amr:undefined}},/MFA_REQUIRED/],
 ['wrong nonce',{claims:{nonce:'b'.repeat(64)}},/WRONG_NONCE/],['HTTP error',{status:400},/TOKEN_EXCHANGE_REJECTED/],
 ['wrong response URL',{url:'https://example.invalid'},/TOKEN_EXCHANGE_REJECTED/],
 ['missing ID token',{body:{access_token:'fixture'}},/ID_TOKEN_REQUIRED/]
])test(name+' consumes challenge but cannot authorize',async t=>{const x=fixture(t,patch);await assert.rejects(()=>x.f.finish(x.args),err);await assert.rejects(()=>x.f.finish(x.args),/STATE_NOT_ELIGIBLE/);assert.equal(x.calls,1);});
test('public callback forbidden',t=>assert.throws(()=>fixture(t,{config:{redirectUri:'https://cannainsider.eu/oauth/callback'}}),/PUBLIC_CALLBACK_FORBIDDEN/));
test('invalid code not sent',async t=>{const x=fixture(t);await assert.rejects(()=>x.f.finish({...x.args,code:'invalid code'}),/INVALID_CODE/);assert.equal(x.calls,0);});
