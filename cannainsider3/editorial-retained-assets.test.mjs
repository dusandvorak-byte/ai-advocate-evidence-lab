import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {EDITORIAL_PATHS,makeEditorialProjection,attachEditorialAssets,withEditorialAssets} from './editorial-retained-assets.mjs';
const utf8=p=>p+' · žluťoučký';
const files=Object.fromEntries(EDITORIAL_PATHS.map(p=>[p,utf8(p)]));
const sha=p=>createHash('sha256').update(p).digest('hex');
const manifest=Object.fromEntries(EDITORIAL_PATHS.map(p=>[p,{sha256:sha(files[p]),size:Buffer.byteLength(files[p])}]));
const projection=await makeEditorialProjection(manifest,files);
const main='https://cannainsider.eu';
test('exact 15 roots and existing asset aliases serve exact audited bytes and MIME',async()=>{
 const b=attachEditorialAssets({fetch(){throw Error('unexpected fallback');}},projection);
 for(const p of EDITORIAL_PATHS)for(const prefix of ['/','/web/','/ai-advocate-evidence-lab/','/ai-advocate-evidence-lab/web/']){
  const r=await b.fetch(main+prefix+p);assert.equal(r.status,200);assert.equal(sha(await r.text()),manifest[p].sha256);
  assert.match(r.headers.get('content-type'),p.endsWith('.html')?/text\/html/:p.endsWith('.css')?/text\/css/:/javascript/);
 }
 for(const prefix of ['','/web'])assert.equal(await (await b.fetch(main+prefix+'/explorer/')).text(),files['explorer/index.html']);
 const head=await b.fetch(main+'/explorer/app.mjs',{method:'HEAD'});assert.equal(await head.text(),'');assert.equal(Number(head.headers.get('content-length')),manifest['explorer/app.mjs'].size);
});
test('unrelated asset paths, source markers, methods and variants delegate unchanged',async()=>{
 const calls=[];const b=attachEditorialAssets({fetch(...args){calls.push(args);return new Response('unchanged',{headers:{etag:'old'}});}},projection);
 const paths=['/brand.css','/.source-commit','/web/.source-commit','/data/documents-2026.json','/documents/a.pdf','/kc/index.html','/kc/en.html','/news/04082026-010.html','/explorer/app.mjs.backup','/explorer/%61pp.mjs','/nested/explorer/app.mjs','/api/registry'];
 for(const path of paths){const r=await b.fetch(main+path);assert.equal(await r.text(),'unchanged');assert.equal(r.headers.get('etag'),'old');}
 assert.equal(await (await b.fetch(main+'/index.html',{method:'POST'})).text(),'unchanged');
 assert.equal(calls.length,paths.length+1);
});
test('missing, extra, wrong size or hash fails before runtime uses the projection',async()=>{
 const broken={...files};delete broken['index.html'];await assert.rejects(makeEditorialProjection(manifest,broken),/path set/);
 await assert.rejects(makeEditorialProjection(manifest,{...files,'data/documents-2026.json':'forbidden'}),/path set/);
 await assert.rejects(makeEditorialProjection(manifest,{...files,'index.html':files['index.html']+'x'}),/digest\/size/);
 await assert.rejects(makeEditorialProjection({...manifest,'index.html':{sha256:'0'.repeat(64),size:manifest['index.html'].size}},files),/digest\/size/);
});
test('same runtime retains D1 and R2, applies its own live hydration and exact snapshot readback',async()=>{
 const db={},r2={},oldAssets={fetch:()=>new Response('old bytes')};
 const runtime={async fetch(req,env,ctx){
  assert.equal(env.DB,db);assert.equal(env.PUBLIC_PDF,r2);assert.equal(ctx,'ctx');
  const u=new URL(req.url),snapshot=u.pathname.startsWith('/snapshot/');if(snapshot)u.pathname=u.pathname.slice('/snapshot'.length);
  else if(u.pathname==='/api/registry')return Response.json({documents:451});
  const response=await env.ASSETS.fetch(new Request(u,req));if(snapshot)return response;
  if(u.pathname==='/'||u.pathname==='/index.html')return new Response((await response.text())+'| hydrated:451');
  return response;
 }};
 const handler=withEditorialAssets(runtime,projection);
 const get=path=>handler.fetch(new Request(main+path),{ASSETS:oldAssets,DB:db,PUBLIC_PDF:r2},'ctx');
 assert.equal(await (await get('/')).text(),files['index.html']+'| hydrated:451');
 assert.equal(await (await get('/snapshot/index.html')).text(),files['index.html']);
 assert.equal(await (await get('/snapshot/web/explorer/app.mjs')).text(),files['explorer/app.mjs']);
 assert.equal(await (await get('/snapshot/brand.css')).text(),'old bytes');
 assert.equal((await (await get('/api/registry')).json()).documents,451);
});
