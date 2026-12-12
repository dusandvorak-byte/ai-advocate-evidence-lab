// One-shot VONS loopback Google identity diagnostic. Never grants a role,
// issues a release signature, or accesses documents/production. Test only.
import {createServer} from 'node:http';
import {readFileSync} from 'node:fs';
import {randomBytes,createHash,timingSafeEqual} from 'node:crypto';
import {loadGoogleJwks,GOOGLE_ISSUER} from './google-owner-identity.mjs';
import {verifyOidcJwt} from '../prototype/evidence-admin/phase3/oidc-jwks.mjs';

const HOST='127.0.0.1',PORT=8765,origin='http://'+HOST+':'+PORT,redirectUri=origin+'/oauth/callback';
const cfg=JSON.parse(readFileSync(process.env.FASTPUBLISH_OAUTH_JSON,'utf8')).web;
if(cfg?.project_id!=='cannainsider-fastpublish'||!cfg.client_secret||!cfg.client_id?.endsWith('.apps.googleusercontent.com'))throw Error('INVALID_LOCAL_CONFIG');
const rand=()=>randomBytes(32).toString('hex');
const eq=(a,b)=>typeof a==='string'&&typeof b==='string'&&a.length===b.length&&timingSafeEqual(Buffer.from(a),Buffer.from(b));
const digest=x=>createHash('sha256').update(x).digest('hex');
let pending=null,result=null;
const ttl=15*60*1000;
const cookie=req=>req.headers.cookie?.split(';').map(x=>x.trim()).find(x=>x.startsWith('fp_diag='))?.slice(8);
const base={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"};
const send=(res,status,msg,extra={})=>{res.writeHead(status,{...base,'Content-Type':'text/plain; charset=utf-8',...extra});res.end(msg);};
const go=(res,path,extra={})=>{res.writeHead(303,{...base,Location:path,...extra});res.end();};
const check=(v)=>{if(!v)throw Error('DIAGNOSTIC_REJECTED');};
async function exchange(code,p){
 const u='https://oauth2.googleapis.com/token';
 const form=new URLSearchParams({code,client_id:cfg.client_id,client_secret:cfg.client_secret,redirect_uri:redirectUri,grant_type:'authorization_code',code_verifier:p.verifier});
 const r=await fetch(u,{method:'POST',body:form,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});
 check(r.ok&&r.url===u&&/^application\/json\b/i.test(r.headers.get('content-type')||''));
 const rd=r.body.getReader(), chunks=[];let n=0;
 try{for(;;){const {done,value}=await rd.read();if(done)break;n+=value.length;check(n<=65536);chunks.push(Buffer.from(value));}}
 finally{await rd.cancel();rd.releaseLock();}
 const d=JSON.parse(Buffer.concat(chunks).toString('utf8'));check(typeof d.id_token==='string');
 const now=Math.floor(Date.now()/1000);
 const c=await verifyOidcJwt(d.id_token,{issuer:GOOGLE_ISSUER,audience:cfg.client_id,jwks:await loadGoogleJwks(),nowSeconds:now});
 check(c.aud===cfg.client_id&&(!Object.hasOwn(c,'azp')||c.azp===cfg.client_id)&&eq(c.nonce,p.nonce));
 check(c.iat<=now&&now-c.iat<=300&&c.exp-c.iat<=3660);
 // Email check is diagnostic only, never stable identity enrollment/authorization.
 check(c.email_verified===true&&typeof c.email==='string'&&c.email.toLowerCase()==='openroyalacademy@gmail.com');
 return {verified:true,accountMatch:true,subjectPresent:typeof c.sub==='string'&&c.sub.length>0,subjectFingerprint:digest(c.iss+'|'+c.sub),
  mfaClaim:Array.isArray(c.amr)&&c.amr.includes('mfa'),authTimeClaim:Number.isSafeInteger(c.auth_time),publicationAuthorized:false};
}
const server=createServer(async(req,res)=>{
 if(req.headers.host!==HOST+':'+PORT||req.method!=='GET'||req.socket.remoteAddress!==HOST)return send(res,403,'Forbidden');
 try{
  const u=new URL(req.url,origin);
  if(u.pathname==='/health')return send(res,200,'FastPublish loopback diagnostic only; no publication.');
  if(u.pathname==='/'){
   if(pending||result)return send(res,409,'Diagnostic already started. Do not retry; start a fresh test if needed.');
   const p={state:rand(),nonce:rand(),session:rand(),verifier:randomBytes(32).toString('base64url'),expires:Date.now()+300000};
   pending=p;
   const q=new URLSearchParams({client_id:cfg.client_id,redirect_uri:redirectUri,response_type:'code',scope:'openid email',access_type:'online',prompt:'select_account',state:p.state,nonce:p.nonce,code_challenge:createHash('sha256').update(p.verifier).digest('base64url'),code_challenge_method:'S256',claims:JSON.stringify({id_token:{amr:{essential:true},auth_time:{essential:true}}})});
   return go(res,GOOGLE_ISSUER+'/o/oauth2/v2/auth?'+q,{'Set-Cookie':'fp_diag='+p.session+'; HttpOnly; SameSite=Lax; Path=/; Max-Age=300'});
  }
  if(u.pathname==='/oauth/callback'){
   const p=pending;check(p&&Date.now()<p.expires&&eq(cookie(req),p.session)&&u.searchParams.getAll('state').length===1&&eq(u.searchParams.get('state'),p.state));
   pending=null;const code=u.searchParams.get('code');
   try{check(!u.searchParams.has('error')&&u.searchParams.getAll('code').length===1&&code&&code.length<=4096);result={session:p.session,...await exchange(code,p)};}
   catch{result={session:p.session,verified:false,publicationAuthorized:false};}
   // No tokens, identifiers or fingerprints in stdout. Result is local only.
   console.log(JSON.stringify({diagnosticComplete:true,verified:result.verified,mfaClaim:result.mfaClaim??false,authTimeClaim:result.authTimeClaim??false,publicationAuthorized:false}));
   return go(res,'/result');
  }
  if(u.pathname==='/result'){
   check(result&&eq(cookie(req),result.session));
   const {session,...safe}=result;delete safe.subjectFingerprint;
   return send(res,200,JSON.stringify(safe,null,2)+'\nNo owner enrollment or publication authority. You may close this tab.');
  }
  return send(res,404,'Not found');
 }catch{return send(res,400,'Diagnostic rejected. No authorization issued.');}
});
server.on('error',()=>{console.log('LOOPBACK_START_FAILED');process.exitCode=1;});
server.listen(PORT,HOST,()=>console.log('LOOPBACK_READY '+redirectUri));
setTimeout(()=>{pending=null;result=null;server.closeAllConnections();server.close();},ttl).unref();
