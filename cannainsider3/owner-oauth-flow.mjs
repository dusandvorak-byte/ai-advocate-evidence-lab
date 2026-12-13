// Private OAuth code-flow candidate. No listener, publication or signing authority.
// DB must be private, persistent and inaccessible to the public Worker.
import {createHash,randomBytes} from 'node:crypto';
import {GOOGLE_ISSUER,createGoogleOwnerIdentity} from './google-owner-identity.mjs';
const hash=b=>createHash('sha256').update(b).digest('hex');
const check=(v,code)=>{if(!v)throw new Error(code);};
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
export const OAUTH_SCHEMA=`
CREATE TABLE IF NOT EXISTS owner_oauth_challenges (
 state_hash TEXT PRIMARY KEY NOT NULL, session_hash TEXT NOT NULL, request_sha256 TEXT NOT NULL,
 nonce TEXT, verifier TEXT, issued_ms INTEGER NOT NULL, expires_ms INTEGER NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('pending','consumed')),
 CHECK(expires_ms>issued_ms),
 CHECK((status='pending' AND nonce IS NOT NULL AND verifier IS NOT NULL) OR
       (status='consumed' AND nonce IS NULL AND verifier IS NULL))
) STRICT;`;
export function createOwnerOAuthFlow({db,clientId,clientSecret,redirectUri,ownerSub,lookupRoles,loadJwks,clock=Date.now,fetcher=fetch}){
 const url=new URL(redirectUri);
 check(url.protocol==='https:'&&!url.username&&!url.password&&!url.search&&!url.hash&&url.href===redirectUri,'INVALID_PRIVATE_CALLBACK');
 check(!['cannainsider.eu','www.cannainsider.eu','cannainsider-3-production.openroyalacademy.workers.dev'].includes(url.hostname),'PUBLIC_CALLBACK_FORBIDDEN');
 check(typeof clientSecret==='string'&&clientSecret.length>0&&clientSecret.length<=1024,'CLIENT_SECRET_REQUIRED');
 const verifyIdentity=createGoogleOwnerIdentity({clientId,ownerSub,lookupRoles,loadJwks,clock});
 const sessionHash=s=>{check(hex(s,64),'PRIVATE_SESSION_REQUIRED');return hash(s);};
 const requestHash=b=>{check(Buffer.isBuffer(b)&&b.length>0&&b.length<=16384,'INVALID_REQUEST');return hash(b);};
 const now=()=>{const t=clock();check(Number.isSafeInteger(t)&&t>0,'INVALID_CLOCK');return t;};
 function begin({sessionId,requestBytes}){
   const session=sessionHash(sessionId),digest=requestHash(requestBytes),issued=now(),expires=issued+300000;
   const state=randomBytes(32).toString('hex'),nonce=randomBytes(32).toString('hex'),verifier=randomBytes(32).toString('base64url');
   db.prepare("INSERT INTO owner_oauth_challenges VALUES(?,?,?,?,?,?,?,'pending')").run(hash(state),session,digest,nonce,verifier,issued,expires);
   const p=new URLSearchParams({client_id:clientId,redirect_uri:redirectUri,response_type:'code',scope:'openid email',access_type:'online',
     state,nonce,code_challenge:createHash('sha256').update(verifier).digest('base64url'),code_challenge_method:'S256',
     claims:JSON.stringify({id_token:{amr:{essential:true},auth_time:{essential:true}}})});
   return Object.freeze({authorizationUrl:GOOGLE_ISSUER+'/o/oauth2/v2/auth?'+p,expiresMs:expires,publicationAuthorized:false});
 }
 function consume({state,sessionId,requestBytes}){
   check(hex(state,64),'INVALID_STATE');
   const session=sessionHash(sessionId),digest=requestHash(requestBytes),t=now();
   db.exec('BEGIN IMMEDIATE');
   try{
     const row=db.prepare("SELECT * FROM owner_oauth_challenges WHERE state_hash=? AND session_hash=? AND request_sha256=? AND status='pending' AND issued_ms<=? AND expires_ms>?").get(hash(state),session,digest,t,t);
     check(row,'STATE_NOT_ELIGIBLE');
     const n=db.prepare("UPDATE owner_oauth_challenges SET status='consumed',nonce=NULL,verifier=NULL WHERE state_hash=? AND status='pending'").run(hash(state)).changes;
     check(n===1,'STATE_CONSUMPTION_FAILED');db.exec('COMMIT');return row;
   }catch(e){db.exec('ROLLBACK');throw e;}
 }
 async function finish({state,code,sessionId,requestBytes}){
   check(typeof code==='string'&&code.length>0&&code.length<=4096&&!/[\s\x00-\x1f]/.test(code),'INVALID_CODE');
   // Consume before the external call: uncertain or failed exchange needs a new challenge.
   const row=consume({state,sessionId,requestBytes});
   const endpoint='https://oauth2.googleapis.com/token';
   const form=new URLSearchParams({code,client_id:clientId,client_secret:clientSecret,redirect_uri:redirectUri,grant_type:'authorization_code',code_verifier:row.verifier});
   let res;try{res=await fetcher(endpoint,{method:'POST',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000),body:form});}
   catch{throw new Error('TOKEN_EXCHANGE_FAILED');}
   check(res.ok&&res.url===endpoint&&/^application\/json\b/i.test(res.headers.get('content-type')||''),'TOKEN_EXCHANGE_REJECTED');
   const reader=res.body.getReader(),chunks=[];let total=0;
   try{for(;;){const {done,value}=await reader.read();if(done)break;total+=value.length;check(total<=65536,'TOKEN_RESPONSE_TOO_LARGE');chunks.push(Buffer.from(value));}}
   finally{await reader.cancel();reader.releaseLock();}
   let data;try{data=JSON.parse(Buffer.concat(chunks).toString('utf8'));}catch{throw new Error('INVALID_TOKEN_RESPONSE');}
   check(typeof data?.id_token==='string'&&data.id_token.length<=24000&&!data.error,'ID_TOKEN_REQUIRED');
   // A private consumed row is used for this one verification only; never return tokens.
   const identity=await verifyIdentity({authorization:'Bearer '+data.id_token,requestBytes,
     challenge:{state:'pending',nonce:row.nonce,requestSha256:row.request_sha256,issuedMs:row.issued_ms,expiresMs:row.expires_ms}});
   return Object.freeze({scope:'private-oauth-candidate',actor:identity.actor,requestSha256:identity.requestSha256,
     authenticationTime:identity.authenticationTime,identityVerified:true,challengeConsumed:true,publicationAuthorized:false});
 }
 return Object.freeze({begin,finish});
}
