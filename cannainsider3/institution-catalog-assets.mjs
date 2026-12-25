/** Exact retained catalog successor. Never changes the provider ASSETS inventory. */
import {makeCoverProjection} from './editorial-retained-cover.mjs';
const catalog = 'data/institutions.json';
const pinned = new Map([
 ['041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',13899], // historical 76
 ['1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55',14123], // exact authorized DIA successor 77
]);
export async function makeCatalogProjection(manifest, files) {
 const {[catalog]:row,...baseManifest}=manifest, {[catalog]:text,...baseFiles}=files;
 if(!row||Object.keys(row).sort().join(',')!=='sha256,size'||!pinned.has(row.sha256)||row.size!==pinned.get(row.sha256)||typeof text!=='string')
  throw Error('wrong institution catalog identity');
 const bytes=new TextEncoder().encode(text);
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(bytes.length!==row.size||bytes.length>16*1024||sha!==row.sha256)throw Error('wrong institution catalog bytes');
 const base=await makeCoverProjection(baseManifest,baseFiles);
 return p=>p==='/'+catalog?{media:'application/json; charset=utf-8',bytes:bytes.slice()}:base(p);
}
