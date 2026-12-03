// Public read-only Worker. No private bucket binding or public upload route.
const headers = {"X-Content-Type-Options":"nosniff"};
export default {
 async fetch(request, env) {
  const url = new URL(request.url);
  if (!["GET","HEAD"].includes(request.method)) return new Response(null,{status:405,headers:{Allow:"GET, HEAD"}});
  if (url.pathname === "/api/chronology") {
   const lang = url.searchParams.get("lang") === "en" ? "en" : "cs";
   const column = lang === "en" ? "title_en" : "title_cs";
   const {results} = await env.DB.prepare("SELECT id,url_path,sha256,timeline_date,"+column+" AS title FROM publications ORDER BY timeline_date DESC,id").all();
   return new Response(request.method==="HEAD"?null:JSON.stringify(results),{headers:{...headers,"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"}});
  }
  if (!url.pathname.startsWith("/documents/")) return new Response(null,{status:404});
  const row = await env.DB.prepare("SELECT object_key,sha256,byte_length FROM publications WHERE url_path=?").bind(url.pathname).first();
  if (!row) return new Response(null,{status:404});
  const obj = await env.PUBLIC_PDF.get(row.object_key);
  if (!obj || obj.size !== row.byte_length || obj.customMetadata?.sha256 !== row.sha256) return new Response(null,{status:503,headers:{"Cache-Control":"no-store"}});
  return new Response(request.method==="HEAD"?null:obj.body,{headers:{...headers,"Content-Type":"application/pdf","Content-Length":String(row.byte_length),"Content-Disposition":"inline","ETag":'"'+row.sha256+'"',"Cache-Control":"no-store"}});
 }
};
