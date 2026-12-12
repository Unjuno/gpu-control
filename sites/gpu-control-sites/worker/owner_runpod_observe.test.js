import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { observeOwnerRunpodSubmission } from './owner_runpod_observe.js';

function fixture(state='accepted') {
  const sqlite=new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans(id TEXT,owner_id TEXT,fingerprint TEXT,plan_json TEXT);
    CREATE TABLE owner_runpod_submissions(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,endpoint_id TEXT,
      state TEXT,provider_job_id TEXT);`);
  const runId='a'.repeat(32),planFingerprint='b'.repeat(64),owner='owner';
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?)').run(runId,owner,planFingerprint,
    JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python',provider_resource_id:'endpoint_123'}));
  sqlite.prepare('INSERT INTO owner_runpod_submissions VALUES(?,?,?,?,?,?)')
    .run(runId,owner,planFingerprint,'endpoint_123',state,state==='accepted'?'job_1234':null);
  const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
  return {sqlite,db,input:{owner,runId,planFingerprint}};
}

test('owner sees queue, running and terminal without claiming resource cleanup',async()=>{
  const f=fixture();try {
    for (const [provider,state] of [['IN_QUEUE','queued'],['IN_PROGRESS','running'],['COMPLETED','cleanup_pending'],
      ['FAILED','cleanup_pending'],['CANCELLED','cleanup_pending']]) {
      const output=await observeOwnerRunpodSubmission(f.db,{...f.input,getStatus:async(endpoint,id)=>{
        assert.equal(endpoint,'endpoint_123');assert.equal(id,'job_1234');return {id,status:provider,output:{secret:'not exposed'}};}});
      assert.equal(output.state,state);assert.equal(output.cleanup_state,'unknown');
      assert.equal(JSON.stringify(output).includes('secret'),false);
    }
  } finally {f.sqlite.close();}
});

test('unresolved submission, wrong owner and lost status never cause another operation',async()=>{
  const f=fixture('sending');let calls=0;const getStatus=async()=>{calls++;throw new Error('offline');};
  try {
    assert.equal((await observeOwnerRunpodSubmission(f.db,{...f.input,getStatus})).state,'uncertain');
    assert.equal((await observeOwnerRunpodSubmission(f.db,{...f.input,owner:'other',getStatus})).state,'not_found');
    assert.equal(calls,0);
    f.sqlite.exec("UPDATE owner_runpod_submissions SET state='accepted',provider_job_id='job_1234'");
    assert.equal((await observeOwnerRunpodSubmission(f.db,{...f.input,getStatus})).state,'uncertain');
    assert.equal(calls,1);
  } finally {f.sqlite.close();}
});
