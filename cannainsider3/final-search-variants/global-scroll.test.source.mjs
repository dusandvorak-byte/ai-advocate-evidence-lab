import test from 'node:test';
import assert from 'node:assert/strict';
import {scrollAsset,scrollPage,attachGlobalScroll} from './global-scroll.mjs';
const request=(path,method='GET')=>new Request('https://cannainsider.eu'+path,{method});
const response=(kind='text/html',status=200,extra={})=>new Response(status===204?null:'<html><body>sample</body></html>',{status,headers:{'Content-Type':kind,...extra}});
test('exact reserved resources, correct byte length, safe HEAD and no aliases or mutations',async()=>{
 for(const [path,mime] of [['/explorer/back-to-top.js','application/javascript'],['/explorer/back-to-top.css','text/css']]){
  const get=scrollAsset(request(path));const bytes=await get.arrayBuffer();assert.ok(bytes.byteLength>300);
  assert.equal(get.headers.get('content-length'),String(bytes.byteLength));assert.match(get.headers.get('content-type'),new RegExp(mime));assert.equal(get.headers.get('x-content-type-options'),'nosniff');
  const head=scrollAsset(request(path,'HEAD'));assert.equal(head.body,null);assert.equal(head.headers.get('content-length'),String(bytes.byteLength));
  for(const other of ['/web'+path,'/ai-advocate-evidence-lab'+path,path+'?x=1',path+'.bak',path.replace('back','%62ack')])assert.equal(scrollAsset(request(other)),null);
  for(const method of ['POST','PUT','DELETE','OPTIONS'])assert.equal(scrollAsset(request(path,method)),null);
 }
});
test('successful live HTML only, exact allowed canonical and legacy alias variants',()=>{
 for(const p of ['/','/en.html','/chronology/?lang=en','/explorer/?view=godot','/news/15122026-014.html','/zpravy/','/kc/','/ai-advocate-evidence-lab/web/news/15122026-014.html','/web/explorer/'])assert.equal(scrollPage(request(p),response()),true,p);
 for(const p of ['/snapshot/index.html','/ai-advocate-evidence-lab/snapshot/index.html','/web/snapshot/index.html','/api/registry','/api/chronology','/documents/a.pdf','/private/index.html','/assets/a.html','/data/a.html','/web/explorer/%61.html','/explorer/app.mjs','/foo//bar','/foo.xml'])assert.equal(scrollPage(request(p),response()),false,p);
 for(const method of ['HEAD','POST','DELETE'])assert.equal(scrollPage(request('/',method),response()),false);
 for(const status of [206,301,302,404,500,503])assert.equal(scrollPage(request('/'),response('text/html',status)),false);
 for(const type of ['application/pdf','application/json','application/javascript','text/css','text/plain','image/svg+xml'])assert.equal(scrollPage(request('/'),response(type)),false);
 assert.equal(scrollPage(request('/'),response('text/html',200,{'Content-Disposition':'attachment; filename=a.html'})),false);
 assert.equal(scrollPage(request('/'),response('text/html',200,{'Content-Range':'bytes 0-5/99'})),false);
});
test('one marked external injection, no inline JS/CSS, no duplicate injection',()=>{
 const simulate=({existingScript=false,existingStyle=false,body=true,explicitEnd=true,html=true,path='/'}={})=>{
  const handlers={},output=[];let endDoc,bodyEnd;
  const rewriter={on(sel,h){handlers[sel]=h;return this;},onDocument(h){endDoc=h.end;return this;}};
  assert.equal(attachGlobalScroll(rewriter,request(path),response()),rewriter);
  if(html)handlers.html?.element({});
  if(body)handlers.body?.element({onEndTag(fn){bodyEnd=fn;}});
  if(existingScript)handlers['script[src]']?.element({getAttribute:()=>'/explorer/back-to-top.js'});
  if(existingStyle)handlers['link[href]']?.element({getAttribute:()=>'/explorer/back-to-top.css'});
  if(explicitEnd)bodyEnd?.({before:(s,o)=>{assert.deepEqual(o,{html:true});output.push(s);}});
  endDoc?.({append:(s,o)=>{assert.deepEqual(o,{html:true});output.push(s);}});
  return output.join('');
 };
 const expected='<link rel="stylesheet" href="/explorer/back-to-top.css" data-ci-scroll-style="r8.1"><script src="/explorer/back-to-top.js" defer data-ci-scroll-runtime="r8.1"></script>';
 assert.equal(simulate(),expected);assert.equal(simulate({explicitEnd:false}),expected);
 assert.equal(simulate({body:false}),expected);assert.equal(simulate({body:false,html:false}),'');
 assert.equal(simulate({existingScript:true,existingStyle:true}),'');
 assert.equal(simulate({existingStyle:true}),expected.slice(expected.indexOf('<script')));
 assert.equal(simulate({existingScript:true}),expected.slice(0,expected.indexOf('<script')));
 assert.equal(simulate({path:'/snapshot/index.html'}),'');
});
test('historical article navigation adds only missing same-origin language links; skips newest and non-HTML',()=>{
 const simulate=(path,links=[],r=response(),explicit=true)=>{
  const handlers={},output=[];let endDoc,bodyEnd;
  const rewriter={on(sel,h){handlers[sel]=h;return this;},onDocument(h){endDoc=h.end;return this;}};
  attachGlobalScroll(rewriter,request(path),r);
  handlers.html?.element({});handlers.body?.element({onEndTag(fn){bodyEnd=fn;}});
  for(const href of links)handlers['a[href]']?.element({getAttribute:()=>href});
  if(explicit)bodyEnd?.({before:s=>output.push(s)});endDoc?.({append:s=>output.push(s)});
  return output.join('');
 };
 const cs=simulate('/zpravy/07082026-011.html');
 assert.match(cs,/href="\/explorer\/\?lang=cs">Spisovna/);assert.match(cs,/href="\/chronology\/\?lang=cs">Chronologie/);
 const en=simulate('/ai-advocate-evidence-lab/web/news/07082026-011.html',[],response(),false);
 assert.match(en,/href="\/explorer\/\?lang=en">Case explorer/);assert.match(en,/href="\/chronology\/\?lang=en">Chronology/);
 const partial=simulate('/news/07082026-011.html',['/explorer/?lang=en','https://foreign.example/chronology/?lang=en']);
 assert.doesNotMatch(partial,/href="\/explorer\/\?lang=en"/);assert.match(partial,/href="\/chronology\/\?lang=en"/);
 assert.doesNotMatch(simulate('/news/07082026-011.html',['/explorer/?lang=en','/chronology/?lang=en']),/data-ci-evidence-nav/);
 for(const path of ['/news/15122026-014.html','/zpravy/15122026-014.html','/news/index.html','/snapshot/news/07082026-011.html'])assert.doesNotMatch(simulate(path),/data-ci-evidence-nav/);
 assert.equal(simulate('/news/07082026-011.html',[],response('application/pdf')),'');
});
