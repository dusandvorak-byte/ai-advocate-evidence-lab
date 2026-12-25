/** Exact new site-search asset on top of the existing retained HomeLayout adapter.
 * No new route, binding, storage, fetch, or relaxed payload budget. */
import {makeHomeLayoutProjection} from './home-layout-assets.mjs';
const path='site-search.js',pinned='57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9',size=3959;
const plain=x=>x!==null&&typeof x==='object'&&Object.getPrototypeOf(x)===Object.prototype;
export async function makeSiteSearchProjection(manifest,files){
 if(!plain(manifest)||!plain(files)||!Object.hasOwn(manifest,path)||!Object.hasOwn(files,path))throw Error('wrong site-search manifest');
 const {[path]:identity,...baseManifest}=manifest,{[path]:source,...baseFiles}=files;
 if(!plain(identity)||Object.keys(identity).sort().join(',')!=='sha256,size'||identity.sha256!==pinned||identity.size!==size||typeof source!=='string')throw Error('wrong reviewed site-search identity');
 const bytes=new TextEncoder().encode(source),sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(bytes.length!==size||sha!==pinned)throw Error('wrong reviewed site-search bytes');
 const base=await makeHomeLayoutProjection(baseManifest,baseFiles);
 const total=Object.entries(manifest).filter(([k])=>k!=='data/institutions.json'&&k!=='assets/editorial/charta-77-redakcni-ilustrace.webp').reduce((n,[,v])=>n+v.size,0);
 if(!Number.isSafeInteger(total)||total>2*1024*1024)throw Error('retained text payload too large');
 return p=>p==='/'+path?{media:'application/javascript; charset=utf-8',bytes:bytes.slice()}:base(p);
}
