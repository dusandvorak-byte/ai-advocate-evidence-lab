import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, mkdir, writeFile, readFile, copyFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
const build = new URL('../scripts/build-site.mjs', import.meta.url);
for (const name of ['trusted-pdf-shard-diagnostic.yml','validate-evidence-lab-2.yml']) {
  test(name+' uses canonical preflight', async () => {
    const s = await readFile(new URL('../.github/workflows/'+name,import.meta.url),'utf8');
    assert.ok(s.includes('node scripts/build-site.mjs --check-recent-record-metadata'));
    assert.ok(!s.includes('node scripts/normalize-canonical-data.mjs'));
    assert.ok(s.includes('node --test test/recent-record-metadata.test.mjs'));
  });
}
for (const fail of ['none','normalization','metadata','architecture']) {
  test('canonical preflight restores bytes: '+fail, async t => {
    const p = await mkdtemp(join(tmpdir(),'canonical-preflight-'));
    t.after(()=>rm(p,{recursive:true,force:true}));
    await mkdir(join(p,'scripts'));
    await mkdir(join(p,'project-memory'));
    await copyFile(build,join(p,'scripts/build-site.mjs'));
    const script=(name,body)=>writeFile(join(p,'scripts',name),body);
    await script('shadow-surface-inputs.mjs','export const captureShadowInputs=null,requireShadowInputs=null,verifyShadowOutputs=null;');
    await script('validate-architecture.mjs',fail==='architecture'?'process.exit(1)':'console.log("ARCH")');
    await script('normalize-canonical-data.mjs','import {writeFileSync} from "node:fs"; writeFileSync("project-memory/documents-2026.json","normalized"); console.log("NORM");'+(fail==='normalization'?'process.exit(1)':''));
    await script('validate-recent-record-metadata.mjs','import {readFileSync} from "node:fs"; if(readFileSync("project-memory/documents-2026.json","utf8")!=="normalized")process.exit(2); console.log("META");'+(fail==='metadata'?'process.exit(1)':''));
    const f=join(p,'project-memory/documents-2026.json');
    const original=Buffer.from('{"original":true}\r\n');
    await writeFile(f,original);
    const r=spawnSync(process.execPath,['scripts/build-site.mjs','--check-recent-record-metadata'],{cwd:p,encoding:'utf8'});
    assert.equal(r.status,fail==='none'?0:1,r.stderr);
    assert.deepEqual(await readFile(f),original);
    assert.equal(r.stdout.includes('NORM'),fail!=='architecture');
    assert.equal(r.stdout.includes('META'),['none','metadata'].includes(fail));
  });
}
