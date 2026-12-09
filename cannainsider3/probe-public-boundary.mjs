// Read-only live staging probe. Never uploads or changes production.
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
const base='https://cannainsider-3-staging.openroyalacademy.workers.dev';
const url=new URL('/documents/nonexistent-probe-'+randomUUID()+'.pdf',base);
const response=await fetch(url,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(15000)});
await response.body?.cancel();
assert.equal(response.status,404,'Unknown PDF must not return public content');
console.log(JSON.stringify({url:url.href,status:response.status}));
