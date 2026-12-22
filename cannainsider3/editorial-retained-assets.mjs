/** Exact-path adapter for the existing runtime's ASSETS binding.
 * Never intercept the public request or bypass runtime registry rendering.
 * Generated, digest-pinned UTF-8 web files only; storage stays unchanged.
 */
export const EDITORIAL_PATHS=Object.freeze([
 'en.html','explorer/app.mjs','explorer/case-cards.mjs','explorer/curated-labels.mjs',
 'explorer/document-evidence.mjs','explorer/index.html','explorer/registry.mjs',
 'explorer/spisovna.css','explorer/thematic.mjs','index.html','live-dockets.js',
 'news/15122026-014.html','news/index.html','zpravy/15122026-014.html','zpravy/index.html',
]);
const type=p=>p.endsWith('.html')?'text/html; charset=utf-8':p.endsWith('.css')?'text/css; charset=utf-8':'application/javascript; charset=utf-8';
const decoder=new TextEncoder();
const plain=x=>x!==null&&typeof x==='object'&&Object.getPrototypeOf(x)===Object.prototype;
const exact=(object,keys)=>plain(object)&&Object.keys(object).sort().join('\0')===[...keys].sort().join('\0');
const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
const directory={
 '/':'/index.html','/explorer/':'/explorer/index.html',
 '/news/':'/news/index.html','/zpravy/':'/zpravy/index.html',
};
export async function makeEditorialProjection(manifest,sourceFiles){
 if(!exact(manifest,EDITORIAL_PATHS)||!exact(sourceFiles,EDITORIAL_PATHS))throw Error('wrong editorial path set');
 const assets=new Map();let total=0;
 for(const p of EDITORIAL_PATHS){
  const row=manifest[p],text=sourceFiles[p];
  if(typeof text!=='string'||!exact(row,['sha256','size'])||!Number.isSafeInteger(row.size)||row.size<1||!(/^[a-f0-9]{64}$/).test(row.sha256))throw Error('wrong editorial identity '+p);
  const bytes=decoder.encode(text);
  total+=bytes.length;
  if(bytes.length!==row.size||bytes.length>1024*1024||total>2*1024*1024||await sha(bytes)!==row.sha256)throw Error('editorial asset digest/size differs '+p);
  assets.set('/'+p,{bytes,media:type(p)});
 }
 return path=>{const item=assets.get(path);return item&&{media:item.media,bytes:item.bytes.slice()};};
}
function exactAlias(path){
 // URL normalized by the existing ASSETS caller. Only these traditional
 // aliases are recognized here; encoded/noncanonical forms never expand scope.
 if(path.startsWith('/ai-advocate-evidence-lab/'))path=path.slice('/ai-advocate-evidence-lab'.length);
 if(path.startsWith('/web/'))path=path.slice('/web'.length);
 return directory[path]??path;
}
export function attachEditorialAssets(binding,projection){
 if(!binding||typeof binding.fetch!=='function'||typeof projection!=='function')throw Error('missing retained ASSETS binding');
 return {fetch(input,init){
  const req=input instanceof Request&&init===undefined?input:new Request(input,init);
  const item=projection(exactAlias(new URL(req.url).pathname));
  if(!item||!['GET','HEAD'].includes(req.method))return binding.fetch(input,init);
  return Promise.resolve(new Response(req.method==='HEAD'?null:item.bytes,{headers:{
   'Content-Type':item.media,'Content-Length':String(item.bytes.length),
   'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
  }}));
 }};
}
export function withEditorialAssets(runtime,projection){
 if(!runtime||typeof runtime.fetch!=='function')throw Error('missing publisher runtime');
 return {fetch(request,env,ctx){
  // Let D1, R2 and every other binding remain untouched; adapt the existing
  // ASSETS calls under live HTML hydration and the /snapshot/ reader alike.
  const projected=new Proxy(env,{get(target,key){return key==='ASSETS'?attachEditorialAssets(target.ASSETS,projection):Reflect.get(target,key,target);}});
  return runtime.fetch(request,projected,ctx);
 }};
}
