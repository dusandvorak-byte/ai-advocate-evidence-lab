import test from "node:test";
import assert from "node:assert/strict";
import {serveReviewedCopyAlias} from "./public-copy-alias.mjs";
const old="/documents/2026-11-12/os-3104-prelozeni-original.pdf";
const target="/documents/2026-11-12/25-os-prostejov-3104-prelozeni-verejna-kopie.pdf";
const request=(path,method="GET")=>new Request("https://cannainsider.eu"+path,{method});
test("reject arbitrary aliases, never use legacy URL",async()=>{
 let calls=0;
 const handler={fetch(){calls++;throw Error("unexpected");}};
 assert.equal(await serveReviewedCopyAlias(request("/documents/other.pdf"),{},null,handler),null);
 assert.equal(await serveReviewedCopyAlias(request(old,"POST"),{},null,handler).then(r=>r.status),405);
 assert.equal(calls,0);
});
test("reviewed alias fails closed if target missing or wrong bytes",async()=>{
 for(const method of ["GET","HEAD"]){
  for(const prefix of ["","/web","/ai-advocate-evidence-lab","/ai-advocate-evidence-lab/web"]){
   for(const body of [null,new Uint8Array(172050)]){
    let calls=0;
    const handler={fetch(req){calls++;assert.equal(new URL(req.url).pathname,target);assert.equal(req.method,"GET");
     return new Response(body,{status:body?200:404,headers:{"Content-Type":"application/pdf"}});
    }};
    const res=await serveReviewedCopyAlias(request(prefix+old+"?cache=x",method),{},null,handler);
    assert.equal(res.status,503);assert.equal(calls,1);
   }
  }
 }
});
