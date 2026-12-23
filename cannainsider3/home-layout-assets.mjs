import {makeA35Projection} from './a35-translation-assets.mjs';
const path='home-layout.css', digest='5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74';
export async function makeHomeLayoutProjection(manifest,files){
 const {[path]:identity,...baseManifest}=manifest,{[path]:source,...baseFiles}=files;
 if(!identity||Object.keys(identity).sort().join(',')!=='sha256,size'||identity.sha256!==digest||identity.size!==30206||typeof source!=='string')throw Error('wrong shared home CSS identity');
 const bytes=new TextEncoder().encode(source);
 if(bytes.length!==identity.size||Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('')!==digest)throw Error('wrong shared home CSS bytes');
 const text=Object.entries(manifest).filter(([k])=>k!=='data/institutions.json'&&k!=='assets/editorial/charta-77-redakcni-ilustrace.webp').reduce((n,[,v])=>n+v.size,0);
 if(!Number.isSafeInteger(text)||text>2*1024*1024)throw Error('shared home retained text too large');
 const base=await makeA35Projection(baseManifest,baseFiles);
 return p=>p==='/'+path?{media:'text/css; charset=utf-8',bytes:bytes.slice()}:base(p);
}
