import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {enforceHomepageBrand} from '../scripts/enforce-homepage-brand.mjs';

const home=readFileSync(new URL('../web/index.html',import.meta.url),'utf8');
test('real exact V9 markup and style remain byte-identical',()=>assert.equal(enforceHomepageBrand(home),home));
const anchor=home.match(/<a class="brand" href="index\.html">[\s\S]*?<\/a>/)?.[0];
for(const [label,mutate] of [
 ['missing seal',s=>s.replace(/<img class="ci-brand-mark"[^>]+>/,'')],
 ['altered seal bytes',s=>s.replace(/(src="data:image\/svg\+xml;base64,)[A-Za-z]/,'$1Q')],
 ['wrong suffix',s=>s.replace('ci-v7-brand-suffix">.EU','ci-v7-brand-suffix">.XX')],
 ['wrong brand name',s=>s.replace('<b>CannaInsider<i class="ci-v7-brand-suffix">','<b>Other<i class="ci-v7-brand-suffix">')],
 ['wrong tagline',s=>s.replace('brand-tagline">Reportér důkazů kartelu','brand-tagline">Unsupported')],
 ['duplicate anchor',s=>s.replace(anchor,anchor+anchor)],
 ['missing V9 layout',s=>s.replace(/<style id="brand-tagline-layout">[\s\S]*?<\/style>/,'')],
 ['fake legacy brand on V9 home',s=>s.replace(anchor,'<a class="brand" href="index.html"><b>CannaInsider.EU</b><span>old</span></a>')],
 ['wrong link',s=>s.replace('<a class="brand" href="index.html">','<a class="brand" href="evil.html">')],
]) test('reject '+label,()=>{const bad=mutate(home); assert.notEqual(bad,home);assert.throws(()=>enforceHomepageBrand(bad),/schválenou značku|schválené rozvržení/)});
test('legacy exact anchor keeps original behavior',()=>{
 const legacy='<html><head></head><body><a class="brand" href="index.html"><b>CannaInsider.EU</b><span>legacy text</span></a></body></html>';
 const out=enforceHomepageBrand(legacy);assert.match(out,/brand-tagline-layout/);assert.match(out,/class="brand-tagline">Reportér důkazů kartelu/);assert.equal(enforceHomepageBrand(out),out);
});
test('source-only V9 preflight is before PDF materialization, final gate remains',()=>{
 const source=readFileSync(new URL('../scripts/build-site.mjs',import.meta.url),'utf8');
 const gate=source.indexOf("enforceHomepageBrand(await readFile(output.home, 'utf8'))");
 const materialize=source.indexOf("await run('scripts/materialize-binary-sources.mjs')");
 const harden=source.indexOf("await runPython('scripts/harden-public-pdf-privacy.py')");
 const final=source.indexOf("validateV9HomeDockets(liveDockets)");
 assert.ok(gate>source.indexOf('--check-recent-record-metadata')&&gate<materialize&&materialize<harden&&harden<final);
});

import {mkdtemp,mkdir,copyFile,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
for(const [label,sourceHome,accept] of [
 ['valid V9 reaches architecture',home,true],
 ['wrong seal stops before architecture',home.replace(/(src="data:image\/svg\+xml;base64,)[A-Za-z]/,'$1Q'),false],
]) test('actual fail-fast build source gate: '+label,async t=>{
 const dir=await mkdtemp(join(tmpdir(),'v9-source-gate-'));t.after(()=>rm(dir,{recursive:true,force:true}));
 for(const name of ['scripts','web'])await mkdir(join(dir,name));
 for(const name of ['build-site.mjs','enforce-homepage-brand.mjs','validate-v9-home-dockets.mjs'])await copyFile(new URL('../scripts/'+name,import.meta.url),join(dir,'scripts',name));
 await writeFile(join(dir,'scripts/shadow-surface-inputs.mjs'),'export const captureShadowInputs=null,requireShadowInputs=null,verifyShadowOutputs=null;');
 await writeFile(join(dir,'scripts/validate-architecture.mjs'),'console.log("ARCHITECTURE_REACHED");process.exit(1);');
 await writeFile(join(dir,'web/index.html'),sourceHome);
 for(const name of ['en.html','kc/index.html','kc/en.html','zpravy/04082026-010.html','news/04082026-010.html']){
  const target=join(dir,'web',name);await mkdir(target.slice(0,target.lastIndexOf('/')),{recursive:true});await writeFile(target,'<html></html>');
 }
 await copyFile(new URL('../web/live-dockets.js',import.meta.url),join(dir,'web/live-dockets.js'));
 const run=spawnSync(process.execPath,['scripts/build-site.mjs'],{cwd:dir,encoding:'utf8'});
 assert.equal(run.status,1);
 assert.equal(run.stdout.includes('ARCHITECTURE_REACHED'),accept,run.stderr);
 if(!accept)assert.match(run.stderr,/schválenou značku CannaInsider.EU V9/);
});
