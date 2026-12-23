// Fixed reviewed historical path only; no generic routing map.
const legacy="/documents/2026-11-12/os-3104-prelozeni-original.pdf";
const canonical="/documents/2026-11-12/25-os-prostejov-3104-prelozeni-verejna-kopie.pdf";
const sha="44062f740b5d9da88431aea9283175a42381c19b489356339e21e76ad118671b";
const length=172050;
const aliases=new Set(["","/web","/ai-advocate-evidence-lab","/ai-advocate-evidence-lab/web"].map(p=>p+legacy));
const error=()=>new Response(null,{status:503,headers:{"Cache-Control":"no-store"}});
export async function serveReviewedCopyAlias(request,env,ctx,handler){
 const url=new URL(request.url);
 // Worker normalizes encoded paths; reject encoded old aliases too, never fallback to legacy.
 let path;
 try{path=decodeURIComponent(url.pathname);}catch{return null;}
 if(!aliases.has(path))return null;
 if(!["GET","HEAD"].includes(request.method))return new Response(null,{status:405,headers:{Allow:"GET, HEAD","Cache-Control":"no-store"}});
 url.pathname=canonical;url.search="";url.hash="";
 try{
  const response=await handler.fetch(new Request(url,{method:"GET",headers:{"Cache-Control":"no-cache"}}),env,ctx);
  if(response.status!==200||response.headers.get("Content-Type")?.split(";")[0].toLowerCase()!=="application/pdf")return error();
  const data=await response.arrayBuffer();
  if(data.byteLength!==length)return error();
  const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",data)),b=>b.toString(16).padStart(2,"0")).join("");
  if(hash!==sha)return error();
  return new Response(request.method==="HEAD"?null:data,{status:200,headers:{"Content-Type":"application/pdf","Content-Length":String(length),"Cache-Control":"no-store","X-Content-Type-Options":"nosniff","ETag":'"'+sha+'"'}});
 }catch{return error();}
}
