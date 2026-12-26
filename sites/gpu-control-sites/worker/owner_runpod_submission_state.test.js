import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { readOwnerRunpodSubmissionState } from './owner_runpod_submission_state.js';

test('the owner can distinguish an ambiguous submission without exposing its provider handle',async()=>{
  const sqlite=new DatabaseSync(':memory:');
  try {
    sqlite.exec(`CREATE TABLE training_plans(id TEXT,owner_id TEXT,fingerprint TEXT,plan_json TEXT);
      CREATE TABLE owner_runpod_submissions(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,state TEXT,provider_job_id TEXT);`);
    const run='a'.repeat(32),fp='b'.repeat(64);
    sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?)').run(run,'owner',fp,
      JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'}));
    sqlite.prepare('INSERT INTO owner_runpod_submissions VALUES(?,?,?,?,?)').run(run,'owner',fp,'sending',null);
    const db={prepare(sql){return {bind(...args){return {async first(){return sqlite.prepare(sql).get(...args)||null;}};}};}};
    assert.equal(await readOwnerRunpodSubmissionState(db,'owner',run,fp),'uncertain');
    assert.equal(await readOwnerRunpodSubmissionState(db,'other',run,fp),null);
    sqlite.prepare("UPDATE owner_runpod_submissions SET state='accepted',provider_job_id='private-job'").run();
    assert.equal(await readOwnerRunpodSubmissionState(db,'owner',run,fp),'accepted');
    sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({provider:'kaggle'}));
    assert.equal(await readOwnerRunpodSubmissionState(db,'owner',run,fp),null);
  } finally {sqlite.close();}
});
