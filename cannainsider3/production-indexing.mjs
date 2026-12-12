// Narrow production search indexing; never changes archived bytes or private access.
const apex='https://cannainsider.eu';
const hosts=new Set(['cannainsider.eu','www.cannainsider.eu']);
const pages=['/','/en.html','/chronology/?lang=cs','/chronology/?lang=en','/zpravy/04082026-010.html','/news/04082026-010.html'];
// Explicitly reviewed and independently audited new public copy only.
const pdf='/documents/2026-12-03/ucc-zaloba-2026-12-03-verejna-kopie.pdf';
const paths=[...pages,pdf];
const xml=s=>s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
export function canonicalFor(url){
 if(url.protocol!=='https:'||!hosts.has(url.host))return null;
 const p=url.pathname;
 if(p==='/chronology/'||p==='/chronology'){
  const lang=url.searchParams.get('lang')==='en'?'en':'cs';
  return apex+'/chronology/?lang='+lang;
 }
 if(p==='/'||p==='/index.html')return apex+'/';
 if(p===pdf||pages.includes(p))return apex+p;
 return null;
}
export function withProductionIndexing(handler){
 return {async fetch(request,env,ctx){
  const u=new URL(request.url),production=u.protocol==='https:'&&hosts.has(u.host);
  const read=['GET','HEAD'].includes(request.method);
  if(read&&production&&['/robots.txt','/sitemap.xml'].includes(u.pathname)){
   const robots=u.pathname==='/robots.txt';
   // Preserve Cloudflare's separately managed crawl/training rules.
   const body=robots?'User-agent: *\nAllow: /\nSitemap: '+apex+'/sitemap.xml\n':'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'+paths.map(p=>'<url><loc>'+xml(apex+p)+'</loc></url>').join('\n')+'\n</urlset>\n';
   return new Response(request.method==='HEAD'?null:body,{headers:{'Content-Type':robots?'text/plain; charset=utf-8':'application/xml; charset=utf-8','Cache-Control':'public, max-age=300','X-Content-Type-Options':'nosniff'}});
  }
  const r=await handler.fetch(request,env,ctx);
  const canonical=read&&r.status===200?canonicalFor(u):null;
  const type=r.headers.get('content-type')||'';
  if(!canonical||!(/^(text\/html|application\/pdf)\b/i.test(type)))return r;
  const headers=new Headers(r.headers);
  headers.delete('X-Robots-Tag');
  headers.set('Link','<'+canonical+'>; rel="canonical"');
  return new Response(r.body,{status:r.status,statusText:r.statusText,headers});
 }};
}
