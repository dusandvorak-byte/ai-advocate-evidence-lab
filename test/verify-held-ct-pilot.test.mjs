import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp, writeFile, mkdir, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {verifyHeldCtPublicRoot, verifyReleasedCtPublicRoot} from '../scripts/verify-approved-ct-pilot.mjs';
const sha = b => createHash('sha256').update(b).digest('hex');
test('held CT pilot rejects renamed approved and source PDFs and leaked references, accepts unrelated files', async () => {
  const root = await mkdtemp(join(tmpdir(),'ct-hold-'));
  const approved = Buffer.from('%PDF-1.4\napproved fixture\n%%EOF\n');
  const source = Buffer.from('%PDF-1.4\nsource fixture\n%%EOF\n');
  const pins = {id:'doc-test-held',pdf:'documents/held-test.pdf',approved:sha(approved),sourceOriginal:sha(source),size:approved.length};
  try {
    await mkdir(join(root,'web'));
    await writeFile(join(root,'index.html'),'unrelated document');
    await verifyHeldCtPublicRoot(root,pins);
    const dest = join(root,'web','renamed.pdf');
    await writeFile(dest,approved);
    await assert.rejects(verifyHeldCtPublicRoot(root,pins),/approved binary leaked/);
    await writeFile(dest,source);
    await assert.rejects(verifyHeldCtPublicRoot(root,pins),/source binary leaked/);
    await rm(dest);
    for (const marker of [pins.id,'held-test.pdf',pins.approved,pins.sourceOriginal]) {
      await writeFile(join(root,'web','index.html'),marker);
      await assert.rejects(verifyHeldCtPublicRoot(root,pins),/identifier, path or digest leaked/);
    }
    await rm(join(root,'web','index.html'));
    await writeFile(join(root,'web','held-test.pdf'),'renamed different bytes');
    await assert.rejects(verifyHeldCtPublicRoot(root,pins),/held path leaked/);
  } finally { await rm(root,{recursive:true,force:true}); }
});

test('exact released v2 PDF requires approved path, bytes and mirrors; old held binaries remain forbidden', async () => {
  const root = await mkdtemp(join(tmpdir(),'ct-release-'));
  const approved = Buffer.from('%PDF-1.4\nold public fixture\n%%EOF\n');
  const source = Buffer.from('%PDF-1.4\nold source fixture\n%%EOF\n');
  const candidate = Buffer.from('%PDF-1.4\nnew exact approved fixture\n%%EOF\n');
  const pins = {id:'doc-test-held',pdf:'documents/held-test.pdf',approved:sha(approved),
    sourceOriginal:sha(source),size:approved.length,candidate:sha(candidate),candidateSize:candidate.length};
  try {
    await mkdir(join(root,'documents'),{recursive:true});
    await mkdir(join(root,'web','documents'),{recursive:true});
    const dest = join(root,pins.pdf);
    const mirror = join(root,'web',pins.pdf);
    await writeFile(dest,candidate);
    await assert.rejects(verifyReleasedCtPublicRoot(root,pins,true),/missing exact v2 PDF/);
    await writeFile(mirror,candidate);
    await verifyReleasedCtPublicRoot(root,pins,true);
    await writeFile(mirror,source);
    await assert.rejects(verifyReleasedCtPublicRoot(root,pins,true),/approved exact v2 bytes differ/);
    await writeFile(mirror,candidate);
    const rogue = join(root,'renamed.pdf');
    await writeFile(rogue,approved);
    await assert.rejects(verifyReleasedCtPublicRoot(root,pins,true),/old held binary leaked/);
    await writeFile(rogue,candidate);
    await assert.rejects(verifyReleasedCtPublicRoot(root,pins,true),/approved v2 binary at unapproved path/);
    await rm(rogue);
    await verifyReleasedCtPublicRoot(root,pins,true);
    await rm(dest); await rm(mirror);
    await writeFile(rogue,candidate);
    await assert.rejects(verifyHeldCtPublicRoot(root,pins),/held new candidate binary leaked/);
  } finally { await rm(root,{recursive:true,force:true}); }
});
