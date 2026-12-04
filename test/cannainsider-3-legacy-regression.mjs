import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
const dir=mkdtempSync(join(tmpdir(),'ci3-parity-'));
const script=process.argv[2] || 'test/cannainsider-3-legacy-parity.mjs';
const a={id:'a',url:'/a.pdf',sha256:'a'.repeat(64)}, b={id:'b',url:'/b.pdf',sha256:'b'.repeat(64)};
const cases=[['unchanged',[a],true],['addition',[a,b],true],['missing',[b],false],['changed URL',[{...a,url:'/other.pdf'}],false],['changed hash',[{...a,sha256:b.sha256}],false],['duplicate ID',[a,{...b,id:a.id}],false],['duplicate URL',[a,{...b,url:a.url}],false]];
try {const old=join(dir,'old.json'), next=join(dir,'next.json');writeFileSync(old,JSON.stringify({documents:[a]}));for(const [name,documents,ok] of cases){writeFileSync(next,JSON.stringify({documents}));const r=spawnSync(process.execPath,[script,old,next],{encoding:'utf8'});assert.equal(r.error,undefined);assert.notEqual(r.status,null);assert.equal(r.status===0,ok,name);console.log('PASS '+name);}}finally{rmSync(dir,{recursive:true,force:true});}
