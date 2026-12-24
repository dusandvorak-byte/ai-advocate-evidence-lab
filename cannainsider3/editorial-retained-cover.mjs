/** Only the exact approved V9 object. Older editorial bundles keep the original adapter byte-for-byte. */
import {EDITORIAL_PATHS,makeEditorialProjection} from './editorial-retained-assets.mjs';
export const path='assets/editorial/charta-77-redakcni-ilustrace.webp';
const approved='5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa';
const size=527204;
export async function makeCoverProjection(manifest,files){
 const expected=[...EDITORIAL_PATHS,path].sort().join('\0');
 if(Object.keys(manifest).sort().join('\0')!==expected||Object.keys(files).sort().join('\0')!==expected)
  throw Error('wrong Charter cover inventory');
 const { [path]:row,...baseManifest}=manifest,{[path]:encoded,...baseFiles}=files;
 if(!row||Object.keys(row).sort().join(',')!=='sha256,size'||row.sha256!==approved||row.size!==size||
    typeof encoded!=='string'||encoded.length!==Math.ceil(size/3)*4)throw Error('wrong Charter cover identity');
 const str=atob(encoded), bytes=new Uint8Array(str.length);
 for(let i=0;i<str.length;i++)bytes[i]=str.charCodeAt(i);
 const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(bytes.length!==size||sha!==approved||str.slice(0,4)!=='RIFF'||str.slice(8,12)!=='WEBP'||
    new DataView(bytes.buffer).getUint32(4,true)!==size-8)throw Error('wrong Charter cover bytes');
 const base=await makeEditorialProjection(baseManifest,baseFiles);
 return p=>p==='/'+path?{media:'image/webp',bytes:bytes.slice()}:base(p);
}
