import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const [oldPath,newPath]=process.argv.slice(2);
assert(oldPath && newPath,'Usage: node test/cannainsider-3-legacy-parity.mjs legacy.json candidate.json');
function index(path){
 const m=JSON.parse(readFileSync(path,'utf8'));
 assert(Array.isArray(m.documents)&&m.documents.length>0);
 const ids=new Map(), urls=new Set();
 for(const d of m.documents){
  assert(typeof d.id==='string'&&d.id&&!ids.has(d.id),'Invalid or duplicate ID');
  assert(typeof d.url==='string'&&d.url.startsWith('/')&&!d.url.startsWith('//')&&!urls.has(d.url),'Invalid or duplicate URL');
  assert.match(d.sha256,/^[a-f0-9]{64}$/);
  ids.set(d.id,d);urls.add(d.url);
 }
 return ids;
}
const old=index(oldPath), next=index(newPath);
for(const [id,d] of old){
 const n=next.get(id);
 assert(n,'Missing legacy ID: '+id);
 assert.equal(n.url,d.url,'Changed legacy URL: '+id);
 assert.equal(n.sha256,d.sha256,'Changed legacy bytes: '+id);
}
console.log(JSON.stringify({legacyVerified:old.size,candidateCount:next.size}));
