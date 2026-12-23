/** Exact A35 asset in the existing retained generation; no new fetch or route. */
import {makeCoverProjection} from './editorial-retained-cover.mjs';
import {makeCatalogProjection} from './institution-catalog-assets.mjs';
const a35='auto-translate.js';
const catalog='data/institutions.json';
const pinned='9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd';
export async function makeA35Projection(manifest,files) {
 const {[a35]:row,...baseManifest}=manifest, {[a35]:text,...baseFiles}=files;
 if(!row||Object.keys(row).sort().join(',')!=='sha256,size'||row.sha256!==pinned||typeof text!=='string')
  throw Error('A35 script identity differs');
 const bytes=new TextEncoder().encode(text);
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(bytes.length!==row.size||sha!==pinned)throw Error('A35 script bytes differ');
 const base=await (Object.hasOwn(baseManifest,catalog)?makeCatalogProjection:makeCoverProjection)(baseManifest,baseFiles);
 return p=>p==='/'+a35?{media:'application/javascript; charset=utf-8',bytes:bytes.slice()}:base(p);
}
