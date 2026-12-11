import test from 'node:test';
import assert from 'node:assert/strict';
import worker from '../public-worker.mjs';

test('encoded private routes and malformed escapes never touch storage', async () => {
  const paths = ['/%70rivate/a.pdf','/pr%69vate/a.pdf','/%61dmin/a.pdf','/%69ntake/a.pdf','/%61pi/a.pdf','/documents/a%ZZ.pdf','/documents/a%2520.pdf','/documents/a%2Fb.pdf','/documents/a%00.pdf'];
  for (const path of paths) {
    const env = { get DB() { throw new Error('D1 accessed: '+path); }, get PUBLIC_PDF() { throw new Error('R2 accessed: '+path); } };
    const response = await worker.fetch(new Request('https://staging.invalid'+path),env);
    assert.equal(response.status,404,path);
  }
});
