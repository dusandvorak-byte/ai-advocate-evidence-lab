import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyOwnerRehearsal} from './owner-approval-audit.mjs';
function fixture(){
 const run={id:49013043139,run_attempt:1,workflow_id:451424429,head_sha:'ba073a60808ccdbdd8a8bc9b4ece8ca400b22cb0',head_branch:'techagent/owner-approval-rehearsal-20261212',path:'.github/workflows/cannainsider3-owner-approval-rehearsal.yml',repository:{full_name:'dusandvorak-byte/ai-advocate-evidence-lab'},event:'push',status:'completed',conclusion:'success',actor:{id:306335470,login:'dusandvorak-byte'}};
 const owner={id:306335470,login:'dusandvorak-byte'};
 const env={id:30542099858,name:'fastpublish-authorization-pending'};
 return {run,approvals:[{state:'approved',user:owner,environments:[env]}],jobs:{total_count:1,jobs:[{id:150756644380,run_id:run.id,name:'owner-approval',status:'completed',conclusion:'success',started_at:'2026-12-12T18:59:24Z',completed_at:'2026-12-12T18:59:26Z'}]},environment:{...env,can_admins_bypass:false,protection_rules:[{type:'required_reviewers',prevent_self_review:false,reviewers:[{reviewer:owner}]}]}};
}
test('exact historical rehearsal is not document authorization',()=>{const r=verifyOwnerRehearsal(fixture());assert.equal(r.owner_approval_verified,true);assert.equal(r.job_elapsed_ms,2000);for(const k of ['document_authorized','independent_review_verified','mfa_verified','approval_timestamp_verified','publication_authorized'])assert.equal(r[k],false);});
for(const [name,mutate] of [
 ['wrong commit',f=>f.run.head_sha='0'.repeat(40)],
 ['rerun',f=>f.run.run_attempt=2],
 ['wrong workflow',f=>f.run.workflow_id++],
 ['rejected approval',f=>f.approvals[0].state='rejected'],
 ['wrong approver',f=>f.approvals[0].user={id:1,login:'other'}],
 ['missing approval',f=>f.approvals=[]],
 ['different environment',f=>f.approvals[0].environments=[{id:1,name:'other'}]],
 ['unsuccessful job',f=>f.jobs.jobs[0].conclusion='failure'],
 ['admin bypass enabled',f=>f.environment.can_admins_bypass=true],
 ['wrong repository',f=>f.run.repository.full_name='other/repo']
])test(name+' rejected',()=>{const f=fixture();mutate(f);assert.throws(()=>verifyOwnerRehearsal(f));});
