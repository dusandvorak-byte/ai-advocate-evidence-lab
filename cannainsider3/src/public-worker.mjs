// Read-only preview worker. No intake or publishing endpoint is exposed.
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!["GET", "HEAD"].includes(request.method)) return new Response("Method not allowed", {status:405, headers:{Allow:"GET, HEAD"}});
    const headers = {"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"};
    const respond = (body, status=200, extra={}) => new Response(request.method==="HEAD"?null:body,{status,headers:{...headers,...extra}});
    if (url.pathname === "/api/chronology") {
      const lang = url.searchParams.get("lang") || "cs";
      if (!["cs","en"].includes(lang)) return respond("Invalid language",400);
      const rows = await env.PUBLIC_DB.prepare("SELECT id, legacy_path, document_date, title_cs, title_en, sha256, section FROM publications ORDER BY document_date DESC,id LIMIT 100").all();
      return respond(JSON.stringify(rows.results.map(r=>({id:r.id,path:r.legacy_path,date:r.document_date,title:lang==="en"?r.title_en:r.title_cs,sha256:r.sha256,section:r.section}))),200,{"Content-Type":"application/json; charset=utf-8"});
    }
    if (!url.pathname.startsWith("/documents/")) return respond("Not found",404);
    const row = await env.PUBLIC_DB.prepare("SELECT sha256, object_key, byte_length FROM publications WHERE legacy_path=?").bind(url.pathname).first();
    if (!row || !/^[a-f0-9]{64}$/.test(row.sha256) || row.object_key !== "approved/"+row.sha256+".pdf") return respond("Not found",404);
    const object = await env.PUBLIC_PDFS.get(row.object_key);
    if (!object || object.size !== row.byte_length) return respond("Unavailable",503);
    // Verify actual bytes, not untrusted object metadata.
    const bytes = await object.arrayBuffer();
    const digest = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),x=>x.toString(16).padStart(2,"0")).join("");
    if (digest !== row.sha256) return respond("Unavailable",503);
    return respond(bytes,200,{"Content-Type":"application/pdf","Content-Length":String(bytes.byteLength),"ETag":'"'+digest+'"',"Content-Disposition":"inline"});
  }
};
