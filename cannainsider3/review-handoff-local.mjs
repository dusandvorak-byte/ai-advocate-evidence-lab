// Local review transport only. No network, publication rights or writes.
// Caller must supply a private, access-controlled directory and a trusted policy digest.
import assert from 'node:assert/strict';
import {open,lstat,realpath} from 'node:fs/promises';
import {constants} from 'node:fs';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {inspectReviewHandoff,CHECK_IDS} from './review-handoff.mjs';
const hash=b=>createHash('sha256').update(b).digest('hex');
const PDF_LIMIT=20*1024*1024,JSON_LIMIT=128*1024,EVIDENCE_LIMIT=2*1024*1024;
async function readBounded(root,name,limit){
 const path=join(root,name),before=await lstat(path);
 assert.ok(before.isFile()&&!before.isSymbolicLink(),'Regular local file required');
 assert.ok(before.size>0&&before.size<=limit,'File size outside limit');
 assert.equal(await realpath(path),path,'Indirect file path');
 const fd=await open(path,constants.O_RDONLY|(constants.O_NOFOLLOW||0));
 try{
  const a=await fd.stat();
  assert.ok(a.isFile()&&a.dev===before.dev&&a.ino===before.ino&&a.size===before.size,'File changed before read');
  const buf=Buffer.alloc(a.size+1);
  let n=0;
  while(n<buf.length){const {bytesRead}=await fd.read(buf,n,buf.length-n,n);if(!bytesRead)break;n+=bytesRead;}
  const b=await fd.stat();
  assert.ok(n===a.size&&b.size===a.size&&b.mtimeMs===a.mtimeMs&&b.ctimeMs===a.ctimeMs,'File changed while reading');
  return buf.subarray(0,n);
 }finally{await fd.close();}
}
export async function inspectLocalReviewDirectory(directory,expectedPolicySha){
 assert.match(expectedPolicySha,/^[a-f0-9]{64}$/);
 const root=resolve(directory),s=await lstat(root);
 assert.ok(s.isDirectory()&&!s.isSymbolicLink(),'Private directory required');
 assert.equal(await realpath(root),root,'Indirect directory path');
 // Only fixed names; never follow filenames or paths supplied by a report.
 const [sourceBytes,publicBytes,metadataBytes,reportBytes]=await Promise.all([
  readBounded(root,'source.pdf',PDF_LIMIT),readBounded(root,'public-copy.pdf',PDF_LIMIT),
  readBounded(root,'metadata.json',JSON_LIMIT),readBounded(root,'review.json',JSON_LIMIT)]);
 const summary=inspectReviewHandoff({sourceBytes,publicBytes,metadataBytes,reportBytes,expectedPolicySha});
 const report=JSON.parse(reportBytes.toString('utf8'));
 const verified=[];
 for(const id of CHECK_IDS){
  const c=report.checks.find(c=>c.id===id);
  if(c.status!=='PASS')continue;
  const bytes=await readBounded(root,id+'.evidence',EVIDENCE_LIMIT);
  assert.equal(hash(bytes),c.evidence_sha256,'Evidence bytes do not match review');
  verified.push(id);
 }
 return Object.freeze({...summary,evidence_bytes_matched:Object.freeze(verified),evidence_authenticity_verified:false,publication_authorized:false});
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
 try{
  const [directory,policy,...rest]=process.argv.slice(2);
  assert.ok(directory&&policy&&!rest.length);
  const out=await inspectLocalReviewDirectory(directory,policy);
  console.log(JSON.stringify(out));
  if(out.reported_verdict!=='APPROVED')process.exitCode=2;
 }catch{
  // Do not echo private path names, report text, expected/actual bytes or exception detail.
  console.error('Review handoff invalid or incomplete; no publication authorization.');
  process.exitCode=1;
 }
}
