/** Exact retained catalog successor. Never changes the provider ASSETS inventory. */
import {makeCoverProjection} from './editorial-retained-cover.mjs';
const catalog = 'data/institutions.json';
const pinned = '041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65';
export async function makeCatalogProjection(manifest, files) {
 const {[catalog]:row,...baseManifest}=manifest, {[catalog]:text,...baseFiles}=files;
 if(!row||Object.keys(row).sort().join(',')!=='sha256,size'||row.sha256!==pinned||typeof text!=='string')
  throw Error('wrong institution catalog identity');
 const bytes=new TextEncoder().encode(text);
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(bytes.length!==row.size||bytes.length>16*1024||sha!==pinned)throw Error('wrong institution catalog bytes');
 const base=await makeCoverProjection(baseManifest,baseFiles);
 return p=>p==='/'+catalog?{media:'application/json; charset=utf-8',bytes:bytes.slice()}:base(p);
}
