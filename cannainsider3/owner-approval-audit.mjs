// Read-only audit of a known no-write GitHub approval rehearsal.
// Not a document authorization, production gate, or proof of independent review.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import {resolve} from 'node:path';
const repo='dusandvorak-byte/ai-advocate-evidence-lab';
const expected=Object.freeze({run:49013043139,attempt:1,workflow:451424429,job:150756644380,commit:'ba073a60808ccdbdd8a8bc9b4ece8ca400b22cb0',branch:'techagent/owner-approval-rehearsal-20261212',path:'.github/workflows/cannainsider3-owner-approval-rehearsal.yml',environment:30542099858,environmentName:'fastpublish-authorization-pending',owner:306335470,login:'dusandvorak-byte'});
export function verifyOwnerRehearsal({run,approvals,jobs,environment}){
 const e=expected;
 assert.equal(run.id,e.run);assert.equal(run.run_attempt,e.attempt);
 assert.equal(run.workflow_id,e.workflow);assert.equal(run.head_sha,e.commit);
 assert.equal(run.head_branch,e.branch);assert.equal(run.path,e.path);
 assert.equal(run.repository?.full_name,repo);assert.equal(run.event,'push');
 assert.equal(run.status,'completed');assert.equal(run.conclusion,'success');
 assert.equal(run.actor?.id,e.owner);assert.equal(run.actor?.login,e.login);
 assert.ok(Array.isArray(approvals)&&approvals.length===1,'Unexpected review history');
 const a=approvals[0];assert.equal(a.state,'approved');assert.equal(a.user?.id,e.owner);assert.equal(a.user?.login,e.login);
 assert.ok(Array.isArray(a.environments)&&a.environments.length===1);
 assert.equal(a.environments[0].id,e.environment);assert.equal(a.environments[0].name,e.environmentName);
 assert.equal(jobs.total_count,1);assert.equal(jobs.jobs?.length,1);
 const j=jobs.jobs[0];assert.equal(j.id,e.job);assert.equal(j.run_id,e.run);
 assert.equal(j.name,'owner-approval');assert.equal(j.status,'completed');assert.equal(j.conclusion,'success');
 const start=Date.parse(j.started_at),end=Date.parse(j.completed_at);assert.ok(Number.isFinite(start)&&Number.isFinite(end)&&end>=start);
 assert.equal(environment.id,e.environment);assert.equal(environment.name,e.environmentName);assert.equal(environment.can_admins_bypass,false);
 const rr=environment.protection_rules.filter(x=>x.type==='required_reviewers');
 assert.equal(rr.length,1);assert.equal(rr[0].prevent_self_review,false);
 assert.equal(rr[0].reviewers.length,1);assert.equal(rr[0].reviewers[0].reviewer.id,e.owner);
 return Object.freeze({scope:'historical-no-write-rehearsal',run_id:e.run,commit:e.commit,owner_approval_verified:true,job_elapsed_ms:end-start,document_authorized:false,independent_review_verified:false,mfa_verified:false,approval_timestamp_verified:false,publication_authorized:false});
}
export function readOwnerRehearsal(){
 const get=path=>JSON.parse(execFileSync('gh',['api','--method','GET','repos/'+repo+'/'+path],{encoding:'utf8',timeout:15000,maxBuffer:4*1024*1024,windowsHide:true}));
 const root='actions/runs/'+expected.run;
 return verifyOwnerRehearsal({run:get(root),approvals:get(root+'/approvals'),jobs:get(root+'/attempts/1/jobs'),environment:get('environments/'+expected.environmentName)});
}
if(process.argv[1]&&pathToFileURL(resolve(process.argv[1])).href===import.meta.url){
 try{assert.equal(process.argv.length,2);console.log(JSON.stringify(readOwnerRehearsal()));}
 catch{console.error('Owner rehearsal audit failed; no document authorization.');process.exitCode=1;}
}
