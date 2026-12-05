import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const script=fileURLToPath(new URL('./cannainsider-live-pdf-check.mjs',import.meta.url));
const origin='https://cannainsider-3-staging.openroyalacademy.workers.dev';
const hash='a'.repeat(64);
function reject(url,start,pattern,sha=hash){
 const r=spawnSync(process.execPath,[script,url,sha,String(start)],{encoding:'utf8',timeout:5000});
 assert.ifError(r.error);
 assert.notEqual(r.status,0);
 assert.match(r.stderr,pattern);
}
test('expired publication never starts HTTP',()=>reject(origin+'/test.pdf',Date.now()-121000,/deadline already exceeded/));
test('future start rejected',()=>reject(origin+'/test.pdf',Date.now()+60000,/Invalid publication start/));
test('production and lookalike origins rejected',()=>{
 for(const url of ['https://cannainsider.eu/test.pdf',origin+'.example.org/test.pdf','http://'+new URL(origin).host+'/test.pdf','https://user@'+new URL(origin).host+'/test.pdf']) reject(url,Date.now(),/Only isolated staging origin allowed/);
});
test('invalid expected hash rejected',()=>reject(origin+'/test.pdf',Date.now(),/Usage:/,'invalid'));
