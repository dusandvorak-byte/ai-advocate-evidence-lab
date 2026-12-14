import {readFile,readdir,stat} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {join,relative,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
const digest=b=>createHash('sha256').update(b).digest('hex');
const fail=m=>{throw new Error('DECEMBER EXACT BATCH: '+m)};
const pins=[
  {
    "id": "doc-cz-2026-12-11-os-pro-3104-nutna-obhajoba",
    "date": "2026-12-11",
    "path": "documents/2026-12-11/os-pro-3104-nutna-obhajoba-verejna-kopie.pdf",
    "sha": "ebbeb5b0d235fb06865639414b473900c360f1754860ec3ae5edc58d4bdf9b37",
    "size": 192054,
    "pages": 1,
    "source": "9941bdccac4f975316d999150ee4d837b3b604d959125829925fad8a1123d5f1",
    "sourceSize": 222039
  },
  {
    "id": "doc-cz-2026-12-11-os-pro-3106-nutna-obhajoba",
    "date": "2026-12-11",
    "path": "documents/2026-12-11/os-pro-3106-nutna-obhajoba-verejna-kopie.pdf",
    "sha": "ceb0c0d13e0c0d3c6da8f0bee83fc036e0d7c355e208c1ff2400648cf17e41ce",
    "size": 191695,
    "pages": 1,
    "source": "d673e6c10be9a53c642aa08a14e5b1deba5eb413c5b1bbcedfb3afc03e55fca4",
    "sourceSize": 221724
  },
  {
    "id": "doc-cz-2026-12-09-mk-78516-sdeleni",
    "date": "2026-12-09",
    "path": "documents/2026-12-09/mk-78516-sdeleni-verejna-kopie.pdf",
    "sha": "594d920bbddd379ce438ef5be0a06166f6db293fd1300529b1bf32c0970158e1",
    "size": 153855,
    "pages": 1,
    "source": "564b71dd9f9c543b5eca1778a2a345092721dfc26bc9013addaac6cfd67d2b29",
    "sourceSize": 204496
  },
  {
    "id": "doc-cz-2026-12-02-cak-0014-vyzva",
    "date": "2026-12-02",
    "path": "documents/2026-12-02/cak-0014-vyzva-verejna-kopie.pdf",
    "sha": "a411cc7fab5b1d3218198fe1469c8d8a6eafafc7de3c43f76da3d3c463eceb5c",
    "size": 231681,
    "pages": 2,
    "source": "e361efc6f808f9b9aa3214729c814819aeeb0044ff4b6af71b5834b6ddcd7a01",
    "sourceSize": 243866
  },
  {
    "id": "doc-cz-2026-11-29-soudy-cak-dukazni-dodatek",
    "date": "2026-11-29",
    "path": "documents/2026-11-29/soudy-cak-dukazni-dodatek-verejna-kopie.pdf",
    "sha": "01367cfb7ea8c968543a81413bfbe392af8a407f897d7caa87f8e34fc12ff08e",
    "size": 51727,
    "pages": 1,
    "source": "f9f7d5ff6161667f98f144796a90c1630eb39485b2cfb29c6df022fed6db8300",
    "sourceSize": 53945
  }
];
const evidence={
  "schema": "evidence-lab-december-five-private-review-v1",
  "owner_conditional_consent": "https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-7670159766",
  "owner_followup_and_context": "https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-7685383706",
  "windows_review": "https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-7685244523",
  "policy_identity_sha256": "d097ff7cc8582b7a03f52e43a4195726dffa38fc22c4c315090fd4934d4bd715",
  "windows_receipt_sha256": "7ee3c3776829928969e93c5e35f4e652a6927b3f48333d23f9cd1834282e88d9",
  "poppler_receipt_sha256": "2614070f6a2fb209844dfe3e68c1cbe60c4967b4d4b02d3b4b5510b7634150c1",
  "context_receipt_sha256": "fe29404f80462b3a714b13b5e8dab1c8949484e35be8b452810d79367a62551c",
  "avast_receipt_sha256": "b033f38f168ef0a0e5b12081b3c7d3cf1477248a24f37c50de1f54a0b5c882d0",
  "context_review_type": "assistant_document_specific_contextual_review",
  "pages_reviewed": 6,
  "zero_local_findings": true,
  "local_hmac_performed": false,
  "isolated_av_scan_claimed": false,
  "independent_human_review_claimed": false,
  "production_audit_required": true,
  "production_authorized": false
};
const receiptPath='.release/pending/december-five-exact-review.json';
const json=async p=>JSON.parse(await readFile(p,'utf8'));

// This guard binds the exact copies to the reviewed private evidence. It does
// not certify that the historical identity proof is a local HMAC, waive an
// unmet consent condition, or replace any existing trusted production audit.
export function verifyReceipt(receipt){
  if(typeof receipt.stage_approved_copies!=='boolean')fail('missing explicit stage state');
  for(const [k,v] of Object.entries(evidence))if(receipt[k]!==v)fail('changed review evidence: '+k);
  if(!Array.isArray(receipt.rows)||receipt.rows.length!==pins.length)fail('wrong batch size');
  for(const [i,p] of pins.entries())for(const [k,v] of Object.entries(p))if(receipt.rows[i]?.[k]!==v)fail('changed exact pin');
  return receipt.stage_approved_copies;
}
export async function verifyBatch({root,registryPaths,stage,mirrored=false,items=pins}){
  const paths=new Map();
  const ids=new Map(items.map(p=>[p.id,p]));
  for(const p of items){
    paths.set(p.path,p);
    if(mirrored)paths.set('web/'+p.path,p);
  }
  for(const file of registryPaths){
    const registry=await json(file);
    if(!Array.isArray(registry.documents))fail('invalid registry');
    const seen=new Set();
    for(const item of registry.documents){
      const p=ids.get(item.id);
      if(!p){
        if(paths.has(item.public?.pdf))fail('unapproved alias in registry');
        continue;
      }
      if(!stage||seen.has(p.id))fail('held or duplicate record');
      seen.add(p.id);
      if(item.release_excluded===true||item.issue_date!==p.date||
        item.public?.pdf!==p.path||item.public?.sha256!==p.sha||
        item.public?.source_original_sha256!==p.source||
        item.public?.source_public_size_bytes!==p.size||
        item.public?.approval_receipt!==evidence.owner_conditional_consent)
        fail('registry differs from exact approved copy');
    }
    if(stage&&seen.size!==items.length)fail('incomplete batch registry');
  }
  const seen=new Set();
  const sizeSet=new Set(items.flatMap(p=>[p.size,p.sourceSize]));
  const sourceHashes=new Set(items.map(p=>p.source));
  const candidateHashes=new Set(items.map(p=>p.sha));
  async function walk(dir){
    for(const entry of await readdir(dir,{withFileTypes:true})){
      const f=join(dir,entry.name);
      const rel=relative(root,f).split(sep).join('/');
      if(entry.isDirectory()){await walk(f);continue;}
      if(!entry.isFile())fail('non-regular file in tree');
      const p=paths.get(rel);
      const size=(await stat(f)).size;
      if(p&&(!stage||size!==p.size))fail('held or changed PDF');
      if(!p&&!sizeSet.has(size))continue;
      const sha=digest(await readFile(f));
      if(sourceHashes.has(sha))fail('original source leaked');
      if(candidateHashes.has(sha)&&(!stage||!p||sha!==p.sha))fail('candidate leaked at unapproved path');
      if(p){if(sha!==p.sha)fail('exact approved PDF changed');seen.add(rel);}
    }
  }
  await walk(root);
  if(stage&&seen.size!==paths.size)fail('missing exact PDF or mirror');
}
async function main(){
  const args=process.argv.slice(2);
  if(args.length>1||(args.length&&args[0]!=='--staged'))fail('unknown mode');
  const stage=verifyReceipt(await json(receiptPath));
  const mirrored=args.length===1;
  await verifyBatch({root:mirrored?'release-site':'web',registryPaths:mirrored?['release-site/data/documents-2026.json','release-site/web/data/documents-2026.json']:['project-memory/documents-2026.json','web/data/documents-2026.json'],stage,mirrored});
  console.log(stage?'DECEMBER_EXACT_FIVE_PRESERVED':'DECEMBER_EXACT_FIVE_HELD');
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)await main();
