/** Typed exact-byte restoration to the immutable archive baseline.
 * Never passed to repair projection, so D1/canonical/unified data are unchanged.
 */
import {assertArchiveTarget,findRepair,serveRepair,repairs} from './archive-repairs.mjs';
import manifest from './legacy-public-mirror.json' with {type:'json'};

const source='69a15a580ad403ad425ac23cf13986e3224a87b5';
const rows=[
 {id:'doc-cz-batch-2026-11-24-29-ks-brno-doplneni-zasahove-zaloby',path:'/documents/2026-11-19/29-ks-brno-doplneni-zasahove-zaloby-verejna-kopie.pdf',sha256:'6a3ed6b1fd3ce14dc5ddfb76cd969f2e04a5c332825e4419c28cafdd2a18e83c',size:1423438,git_blob:'f9b5fbb25a8c6d6cfd6dc800323cb0bdcf4cb0b5'},
 {id:'doc-cz-uoou-2026-08-26-uoou-05841-26-3',path:'/documents/report-04082026-010/77-uoou-05841-26-3-2026-08-26.pdf',sha256:'276b1be00614fcae3987ca15a9293591cdeb297f5031204142fbef1e2dfa56d9',size:26936,git_blob:'567ec062bcc0178903b72386a549ac9a3893c667'}
];
const require=(v,m)=>{if(!v)throw Error(m)};
const same=(a,b)=>a&&b&&Object.keys(a).sort().join(',')===Object.keys(b).sort().join(',')&&Object.keys(b).every(k=>a[k]===b[k]);
export function validateRestorations(value,existing=repairs){
 if(value===undefined)return Object.freeze([]);
 require(value&&Object.keys(value).sort().join(',')==='schema_version,source_commit,rows'.split(',').sort().join(',')&&value.schema_version===1&&value.source_commit===source&&Array.isArray(value.rows)&&value.rows.length===2,'restoration exact contract');
 require(rows.every((r,i)=>same(value.rows[i],r)),'restoration exact row identity');
 require(!existing.some(m=>rows.some(r=>m.id===r.id||m.path===r.path||m.public.sha256===r.sha256)),'restoration collides with repair');
 return Object.freeze(rows.map(r=>Object.freeze({id:r.id,path:r.path,archive_sha256:r.sha256,source_gh_pages_commit:source,size:r.size,object_key:'legacy-public-mirror/'+r.sha256+'.pdf',public:Object.freeze({sha256:r.sha256})})));
}
export const restorations=validateRestorations(manifest.archive_restoration_v1);
export function findRestoration(path,items=restorations){
 return findRepair(path,items);
}
export function serveRestoration(request,env,reg,m){
 assertArchiveTarget(reg,m);
 return serveRepair(request,env,m);
}
