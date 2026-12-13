// Candidate private Google OIDC adapter. Never imported by public Worker.
// Does not issue a signing assertion, persist challenges or authorize publication.
import {createHash,timingSafeEqual} from 'node:crypto';
import {authenticateOidc,requireRole} from '../prototype/evidence-admin/phase3/identity.mjs';
import {verifyOidcJwt} from '../prototype/evidence-admin/phase3/oidc-jwks.mjs';

export const GOOGLE_ISSUER='https://accounts.google.com';
export const GOOGLE_DISCOVERY=GOOGLE_ISSUER+'/.well-known/openid-configuration';
export const GOOGLE_JWKS='https://www.googleapis.com/oauth2/v3/certs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,code)=>{if(!v)throw new Error(code);};
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/.test(s);
const eq=(a,b)=>typeof a==='string'&&typeof b==='string'&&Buffer.byteLength(a)===Buffer.byteLength(b)&&timingSafeEqual(Buffer.from(a),Buffer.from(b));

async function fetchJson(url,fetcher){
 const res=await fetcher(url,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000),headers:{accept:'application/json'}});
 check(res.ok&&res.url===url,'PROVIDER_HTTP_OR_REDIRECT');
 check(/^application\/json\b/i.test(res.headers.get('content-type')||''),'PROVIDER_CONTENT_TYPE');
 const reader=res.body.getReader(), chunks=[];let total=0;
 try{for(;;){const {done,value}=await reader.read();if(done)break;total+=value.length;check(total<=131072,'PROVIDER_RESPONSE_TOO_LARGE');chunks.push(Buffer.from(value));}}
 finally{await reader.cancel();reader.releaseLock();}
 return JSON.parse(Buffer.concat(chunks).toString('utf8'));
}
// Pin discovery and JWKS URLs; token never determines a network destination.
export async function inspectGoogleProvider(fetcher=fetch){
 const d=await fetchJson(GOOGLE_DISCOVERY,fetcher);
 check(d.issuer===GOOGLE_ISSUER&&d.jwks_uri===GOOGLE_JWKS&&d.authorization_endpoint===GOOGLE_ISSUER+'/o/oauth2/v2/auth'&&d.token_endpoint==='https://oauth2.googleapis.com/token','PROVIDER_DISCOVERY_MISMATCH');
 check(d.id_token_signing_alg_values_supported?.includes('RS256')&&d.code_challenge_methods_supported?.includes('S256'),'PROVIDER_CAPABILITY_MISSING');
 return Object.freeze({issuer:GOOGLE_ISSUER,jwksUri:GOOGLE_JWKS,rs256:true,pkceS256:true});
}
export async function loadGoogleJwks(fetcher=fetch){
 const jwks=await fetchJson(GOOGLE_JWKS,fetcher);
 check(Array.isArray(jwks.keys)&&jwks.keys.length>0&&jwks.keys.length<=32,'INVALID_PROVIDER_KEYS');
 return jwks;
}
export function createGoogleOwnerIdentity({clientId,ownerSub,lookupRoles,loadJwks=loadGoogleJwks,clock=Date.now}){
 check(typeof clientId==='string'&&/^[a-zA-Z0-9-]+\.apps\.googleusercontent\.com$/.test(clientId),'GOOGLE_CLIENT_NOT_CONFIGURED');
 check(typeof ownerSub==='string'&&/^[0-9]{1,255}$/.test(ownerSub),'OWNER_SUBJECT_NOT_CONFIGURED');
 check(typeof lookupRoles==='function'&&typeof loadJwks==='function'&&typeof clock==='function','TRUST_NOT_CONFIGURED');
 return async ({authorization,requestBytes,challenge})=>{
   // challenge MUST be a trusted private DB record, not caller-supplied JSON.
   // The eventual service must atomically consume it before issuing an assertion.
   const nowMs=clock(),nowSeconds=Math.floor(nowMs/1000);
   check(Number.isSafeInteger(nowMs)&&nowMs>0,'INVALID_CLOCK');
   check(Buffer.isBuffer(requestBytes)&&requestBytes.length>0&&requestBytes.length<=16384,'INVALID_REQUEST');
   check(challenge&&challenge.state==='pending'&&hex(challenge.nonce,64)&&hex(challenge.requestSha256,64)&&challenge.requestSha256===sha(requestBytes),'CHALLENGE_BINDING');
   check(Number.isSafeInteger(challenge.issuedMs)&&Number.isSafeInteger(challenge.expiresMs)&&challenge.issuedMs<=nowMs&&nowMs<challenge.expiresMs&&challenge.expiresMs-challenge.issuedMs<=300000,'CHALLENGE_EXPIRED');
   let verified;
   const identity=await authenticateOidc({authorization,issuer:GOOGLE_ISSUER,audience:clientId,nowSeconds,lookupRoles,
     verifyJwt:async(token,opts)=>{
       const c=await verifyOidcJwt(token,{...opts,jwks:await loadJwks(),nowSeconds});
       // Google web ID tokens can live for one hour, but approval uses a fresh
       // authentication event and challenge-bound token, not mere token freshness.
       check(c.sub===ownerSub,'WRONG_OWNER');
       check(c.aud===clientId&&(!Object.hasOwn(c,'azp')||c.azp===clientId),'WRONG_AUTHORIZED_PARTY');
       check(eq(c.nonce,challenge.nonce),'WRONG_NONCE');
       check(c.iat<=nowSeconds&&nowSeconds-c.iat<=300&&c.exp-c.iat<=3660,'TOKEN_NOT_FRESH');
       check(Number.isSafeInteger(c.auth_time)&&c.auth_time<=c.iat&&c.auth_time>=Math.floor(challenge.issuedMs/1000)&&nowSeconds-c.auth_time<=300,'AUTHENTICATION_NOT_FRESH');
       check(Array.isArray(c.amr)&&c.amr.includes('mfa'),'MFA_REQUIRED');
       verified=c;return c;
     }});
   requireRole(identity,'publisher');
   return Object.freeze({scope:'google-owner-identity-candidate',actor:identity.actor,requestSha256:challenge.requestSha256,
     authenticationTime:verified.auth_time,identityVerified:true,challengeConsumptionRequired:true,
     independentEvidenceVerified:false,publicationAuthorized:false});
 };
}
