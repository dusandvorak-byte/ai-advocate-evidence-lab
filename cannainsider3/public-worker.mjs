// Public-only staging Worker. No private R2 binding or public write route.
const headers = {"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"};
const jsonHeaders = {...headers,"Content-Type":"application/json; charset=utf-8"};
const unavailable = reason => { console.warn("public_pdf_integrity", reason); return new Response(null,{status:503,headers:{...headers,"X-CannaInsider-Integrity":reason}}); };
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
    let decoded;
    try { decoded = decodeURIComponent(url.pathname); } catch { return new Response(null,{status:404,headers}); }
    if (/^\/(?:private|intake|api|admin)(?:\/|$)/i.test(decoded) || /[\\%?#\x00-\x1f\x7f]/.test(decoded) || /%(?:2f|2e|5c)/i.test(url.pathname) || /\/\//.test(decoded) || /(?:^|\/)\.{1,2}(?:\/|$)/.test(decoded) || (!url.pathname.startsWith("/documents/") && !/\.pdf$/i.test(url.pathname))) return new Response(null,{status:404,headers});
    const row = await env.DB.prepare("SELECT object_key,sha256,byte_length FROM publications WHERE url_path=?").bind(url.pathname).first();
    if (!row) return new Response(null,{status:404,headers});
    if (!/^[a-f0-9]{64}$/.test(row.sha256)) return unavailable("invalid_manifest_hash");
    const obj = await env.PUBLIC_PDF.get(row.object_key);
    if (!obj) return unavailable("missing_public_object");
    if (obj.size !== row.byte_length) return unavailable("object_size_mismatch");
    if (obj.customMetadata?.sha256 && obj.customMetadata.sha256 !== row.sha256) return unavailable("metadata_hash_mismatch");
    const bytes = await obj.arrayBuffer();
    if (bytes.byteLength !== row.byte_length) return unavailable("body_size_mismatch");
    if (hex(await crypto.subtle.digest("SHA-256",bytes)) !== row.sha256) return unavailable("body_hash_mismatch");
    return new Response(request.method==="HEAD"?null:bytes,{headers:{...headers,"Content-Type":"application/pdf","Content-Length":String(row.byte_length),"Content-Disposition":"inline","ETag":'"'+row.sha256+'"'}});
  }
};
