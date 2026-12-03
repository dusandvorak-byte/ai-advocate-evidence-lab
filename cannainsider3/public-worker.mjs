// Public-only staging Worker. No private R2 binding or public write route.
const headers = {"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"};
const jsonHeaders = {...headers,"Content-Type":"application/json; charset=utf-8"};
const hex = data => Array.from(new Uint8Array(data), b => b.toString(16).padStart(2,"0")).join("");
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!["GET","HEAD"].includes(request.method)) return new Response(null,{status:405,headers:{...headers,Allow:"GET, HEAD"}});
    if (url.pathname === "/api/chronology") {
      const col = url.searchParams.get("lang") === "en" ? "title_en" : "title_cs";
      const {results} = await env.DB.prepare("SELECT id,url_path,sha256,timeline_date,"+col+" AS title FROM publications ORDER BY timeline_date DESC,id").all();
      return new Response(request.method==="HEAD"?null:JSON.stringify(results),{headers:jsonHeaders});
    }
    if (!url.pathname.startsWith("/documents/")) return new Response(null,{status:404,headers});
    const row = await env.DB.prepare("SELECT object_key,sha256,byte_length FROM publications WHERE url_path=?").bind(url.pathname).first();
    if (!row) return new Response(null,{status:404,headers});
    if (!/^[a-f0-9]{64}$/.test(row.sha256)) return new Response(null,{status:503,headers});
    const obj = await env.PUBLIC_PDF.get(row.object_key);
    if (!obj || obj.size !== row.byte_length || (obj.customMetadata?.sha256 && obj.customMetadata.sha256 !== row.sha256)) return new Response(null,{status:503,headers});
    const bytes = await obj.arrayBuffer();
    if (bytes.byteLength !== row.byte_length || hex(await crypto.subtle.digest("SHA-256",bytes)) !== row.sha256) return new Response(null,{status:503,headers});
    return new Response(request.method==="HEAD"?null:bytes,{headers:{...headers,"Content-Type":"application/pdf","Content-Length":String(row.byte_length),"Content-Disposition":"inline","ETag":'"'+row.sha256+'"'}});
  }
};
