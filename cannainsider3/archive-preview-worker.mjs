// Migration preview only: frozen public archive + independent native FastPublish.
// No private bindings, no GitHub-origin fetches, no write route.
import native from './public-worker.mjs';
const prefix='/ai-advocate-evidence-lab';
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
const headers={'X-Content-Type-Options':'nosniff','X-Robots-Tag':'noindex, nofollow'};
const reply=(status,extra={})=>new Response(null,{status,headers:{...headers,...extra}});
function preview(response,method){
 const h=new Headers(response.headers);for(const [k,v] of Object.entries(headers))h.set(k,v);
 return new Response(method==='HEAD'?null:response.body,{status:response.status,headers:h});
}
export function archivePath(path){
 let decoded;
 try{decoded=decodeURIComponent(path);}catch{return null;}
 if(/[\\%?#\x00-\x1f\x7f]/.test(decoded)||/%(?:2e|2f|5c)/i.test(path)||/\/\//.test(decoded)||/(?:^|\/)\.{1,2}(?:\/|$)/.test(decoded))return null;
 if(path===prefix)path='/';
 else if(path.startsWith(prefix+'/'))path=path.slice(prefix.length);
 let normalized;
 try{normalized=decodeURIComponent(path);}catch{return null;}
 if(/^\/(?:web\/)*(?:private|intake|admin|api)(?:\/|$)/i.test(normalized)&&path!=='/api/chronology')return null;
 return path;
}
async function nativeIndex(request,env,url){
 const lang=url.searchParams.get('lang')==='en'?'en':'cs';
 const dataUrl=new URL('/api/chronology?lang='+lang,url);
 const response=await native.fetch(new Request(dataUrl,{method:'GET'}),env);
 if(!response.ok)return reply(503);
 const rows=await response.json();
 if(!Array.isArray(rows))return reply(503);
 const english=lang==='en';
 const list=rows.map(d=>{
   if(typeof d.url_path!=='string'||!d.url_path.startsWith('/')||archivePath(d.url_path)!==d.url_path||!d.url_path.endsWith('.pdf'))throw Error('Invalid public path');
   return '<li><time>'+esc(d.timeline_date)+'</time> — <a href="'+esc(d.url_path)+'">'+esc(d.title)+'</a></li>';
 }).join('');
 const html='<!doctype html><html lang="'+lang+'"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CannaInsider 3.0 – FastPublish</title><style>body{font:16px system-ui;max-width:54rem;margin:2rem auto;padding:0 1rem;line-height:1.55}li{margin:1rem 0}a{color:inherit}</style><main><h1>CannaInsider 3.0 – FastPublish</h1><p>'+esc(english?'Migration preview: native publications only; not the complete archive.':'Migrační náhled: pouze listiny nativně publikované novým systémem, nikoli celý archiv.')+'</p><p><a href="/"> '+(english?'Frozen public archive':'Zmrazený veřejný archiv')+'</a> · <a href="/fastpublish/?lang='+(english?'cs':'en')+'">'+(english?'Česky':'English')+'</a></p><ol>'+list+'</ol></main></html>';
 return new Response(request.method==='HEAD'?null:html,{headers:{...headers,'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
}
export default {async fetch(request,env){
 const method=request.method;
 if(!['GET','HEAD'].includes(method))return reply(405,{Allow:'GET, HEAD'});
 const url=new URL(request.url),path=archivePath(url.pathname);
 if(path===null)return reply(404);
 try{
  if(path==='/api/chronology'){
    url.pathname=path;
    return preview(await native.fetch(new Request(url,request),env),method);
  }
  if(path==='/fastpublish/'||path==='/fastpublish')return await nativeIndex(request,env,url);
  // Frozen baseline always wins over a conflicting D1 row. No overwrites.
  const assetUrl=new URL(url);
  assetUrl.pathname=path.endsWith('/')?path+'index.html':path;
  const asset=await env.ASSETS.fetch(new Request(assetUrl,request));
  if(asset.status!==404){
   // Static Assets may omit representation length on HEAD. Read only the
   // matching GET headers; do not send or buffer its PDF body to the client.
   if(method==='HEAD'&&asset.status===200&&/\.pdf$/i.test(path)&&!asset.headers.has('content-length')){
    const h=new Headers(request.headers);for(const k of ['range','if-range','if-match','if-none-match','if-modified-since','if-unmodified-since'])h.delete(k);
    const representation=await env.ASSETS.fetch(new Request(assetUrl,{method:'GET',headers:h}));
    const length=representation.headers.get('content-length');
    await representation.body?.cancel();
    if(representation.status!==200||!/^\d+$/.test(length||'')||Number(length)<=0||!/^application\/pdf\b/i.test(representation.headers.get('content-type')||''))return reply(503);
    const out=new Headers(asset.headers);out.set('content-length',length);
    return preview(new Response(null,{status:200,headers:out}),method);
   }
   return preview(asset,method);
  }
  if(!path.endsWith('/')&&!/\.[^/]+$/.test(path)){
    assetUrl.pathname=path+'/index.html';
    const dir=await env.ASSETS.fetch(new Request(assetUrl,request));
    if(dir.status!==404)return preview(dir,method);
  }
  if(/\.pdf$/i.test(path)){
    url.pathname=path.startsWith('/web/documents/')?path.slice(4):path;
    return preview(await native.fetch(new Request(url,request),env),method);
  }
  return reply(404);
 }catch(e){console.warn('archive_preview_failed',e?.name||'Error');return reply(503);}
}};
