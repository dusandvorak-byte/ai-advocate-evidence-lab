// Only the immutable authorized editorial manifest can intercept these paths.
// All other requests go through the existing Worker and its retained assets.
const safe=/^(?:index[.]html|en[.]html|news-feed[.]js|(?:zpravy|news)\/[A-Za-z0-9_-]+[.]html)$/;
const home=new Set(['index.html','en.html']);
function route(url){
 let p=new URL(url).pathname.replace(/^\/ai-advocate-evidence-lab\//,'/').replace(/^\/web\//,'/').slice(1);
 if(p===''||p==='news/'||p==='zpravy/')p+='index.html';
 return safe.test(p)?p:null;
}
export function withEditorial(handler,overlay){
 return {async fetch(request,env,ctx){
  const path=route(request.url),entry=path&&Object.hasOwn(overlay,path)?overlay[path]:null;
  if(!entry)return handler.fetch(request,env,ctx);
  if(!['GET','HEAD'].includes(request.method))return new Response(null,{status:405,headers:{Allow:'GET, HEAD','Cache-Control':'no-store'}});
  if(home.has(path)){
   const r=await handler.fetch(request,env,ctx);
   if(request.method==='HEAD'||!r.ok)return r;
   // Rewrite only the existing current-report anchor. Never replace a live
   // homepage with the older audited static copy or change evidence panels.
   const text=await r.text();
   const matches=[...text.matchAll(/<a\b[^>]*\bdata-nav-current-article\b[^>]*>/gi)];
   if(matches.length!==1||!matches[0][0].match(/\bhref="[^"]*"/)||!safe.test(entry.href)||!Object.hasOwn(overlay,entry.href))return new Response(null,{status:503,headers:{'Cache-Control':'no-store'}});
   const old=matches[0][0],tag=old.replace(/\bhref="[^"]*"/,'href="/'+entry.href+'"');
   const h=new Headers(r.headers);
   for(const name of ['content-length','content-encoding','etag','content-md5','digest','content-digest'])h.delete(name);
   return new Response(text.replace(old,tag),{status:200,headers:h});
  }
  const bytes=Uint8Array.from(atob(entry.base64),c=>c.charCodeAt(0));
  if(bytes.byteLength!==entry.size)return new Response(null,{status:503,headers:{'Cache-Control':'no-store'}});
  return new Response(request.method==='HEAD'?null:bytes,{headers:{
   'Content-Type':path.endsWith('.js')?'application/javascript; charset=utf-8':'text/html; charset=utf-8',
   'Content-Length':String(bytes.byteLength),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'
  }});
 }};
}
