// Public presentation only. Exact historical HTML remains under /snapshot/.
const legacyHost='dusandvorak-byte.github.io';
const prefix='/ai-advocate-evidence-lab';
export function rewriteLegacyUrl(value){
 if(typeof value!=='string'||!/^https?:\/\//i.test(value))return value;
 let u;try{u=new URL(value);}catch{return value;}
 if(u.hostname!==legacyHost||u.username||u.password||u.port||!(u.pathname===prefix||u.pathname.startsWith(prefix+'/')))return value;
 return u.pathname+u.search+u.hash;
}
export function rawSnapshot(path){return /^(?:\/ai-advocate-evidence-lab)?\/snapshot\//.test(path);}
export function rewriteLegacyHtml(request,response,Rewriter=globalThis.HTMLRewriter){
 if(rawSnapshot(new URL(request.url).pathname)||response.status!==200||!/^text\/html\b/i.test(response.headers.get('content-type')||''))return response;
 if(!['GET','HEAD'].includes(request.method))return response;
 const headers=new Headers(response.headers);
 for(const k of ['content-length','etag','last-modified','content-md5','digest','content-digest'])headers.delete(k);
 headers.set('Cache-Control','no-store');
 const input=new Response(response.body,{status:response.status,headers});
 if(request.method==='HEAD')return input;
 if(typeof Rewriter!=='function')throw Error('HTMLRewriter unavailable');
 const rewriter=new Rewriter();
 for(const attr of ['href','src','action','poster']){
  rewriter.on('['+attr+']',{element(el){const v=el.getAttribute(attr);const next=rewriteLegacyUrl(v);if(next!==v)el.setAttribute(attr,next);}});
 }
 return rewriter.transform(input);
}
