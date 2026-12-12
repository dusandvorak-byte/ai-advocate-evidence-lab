// Read-only release identity; does not change archive bytes or publish documents.
import app from './unified-preview-worker.mjs';
import {withProductionIndexing} from './production-indexing.mjs';
import {rewriteLegacyHtml} from './legacy-link-rewrite.mjs';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export function withReleaseIdentity(handler){
 return {async fetch(request,env,ctx){
  const version=env.CF_VERSION_METADATA?.id;
  const valid=typeof version==='string'&&uuid.test(version);
  const u=new URL(request.url);
  if(u.pathname==='/api/release'){
   if(!['GET','HEAD'].includes(request.method))return new Response(null,{status:405,headers:{Allow:'GET, HEAD','Cache-Control':'no-store'}});
   const h={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Robots-Tag':'noindex, nofollow'};
   if(valid)h['X-CannaInsider-Version']=version;
   return new Response(request.method==='HEAD'?null:JSON.stringify({version:valid?version:null,scope:'migration-preview'}),{status:valid?200:503,headers:h});
  }
  const r=await handler.fetch(request,env,ctx);
  const h=new Headers(r.headers);
  h.delete('X-CannaInsider-Version');
  if(valid)h.set('X-CannaInsider-Version',version);
  return new Response(r.body,{status:r.status,statusText:r.statusText,headers:h});
 }};
}
export default withReleaseIdentity(withProductionIndexing({async fetch(request,env,ctx){return rewriteLegacyHtml(request,await app.fetch(request,env,ctx));}}));
