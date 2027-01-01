import assert from 'node:assert/strict';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync, readdirSync } from 'node:fs';
import { ownerRunpodPipelineConfigured, runpodStorageReadiness, runpodStorageReady } from './owner_runpod_admission.js';

test('every RunPod lifecycle component must be enabled before source staging can begin',()=>{
  const flags=['OWNER_RUNPOD_RELEASE_ENABLED','OWNER_RUNPOD_STAGE_ENABLED','OWNER_RUNPOD_CLAIM_ENDPOINT_ENABLED',
    'OWNER_RUNPOD_SOURCE_STATUS_ENABLED','OWNER_RUNPOD_DESCRIBE_ENABLED','OWNER_RUNPOD_UPLOAD_ENABLED',
    'OWNER_RUNPOD_GPU_SUBMIT_ENABLED','OWNER_RUNPOD_STATUS_ENABLED','OWNER_RUNPOD_CANCEL_ENABLED','OWNER_RUNPOD_RESULT_READ_ENABLED'];
  const env={...Object.fromEntries(flags.map(flag=>[flag,'true'])),RUNPOD_STATE_KEY_B64:Buffer.alloc(32,8).toString('base64'),
    BUCKET:{async put(){},async get(){},async createMultipartUpload(){},resumeMultipartUpload(){},async head(){},async delete(){}}};
  assert.equal(ownerRunpodPipelineConfigured(env),true);
  for (const op of ['head','delete']) assert.equal(ownerRunpodPipelineConfigured({...env,BUCKET:{...env.BUCKET,[op]:undefined}}),false);
  for(const flag of flags) assert.equal(ownerRunpodPipelineConfigured({...env,[flag]:'false'}),false,flag);
  assert.equal(ownerRunpodPipelineConfigured({...env,RUNPOD_STATE_KEY_B64:'bad'}),false);
  assert.equal(ownerRunpodPipelineConfigured({...env,BUCKET:{async put(){},async get(){}}}),false);
});

test('old receipts stay usable through the additive migration and storage gaps prevent paid admission',async()=>{
  const raw=new DatabaseSync(':memory:');
  const db={prepare(sql){return {first:async()=>raw.prepare(sql).get()};}};
  const image='sha256:'+'8'.repeat(64);
  const plan={provider:'runpod_gpu',release_bound:true,provider_charge_hard_capped:true,image_digest:image,
    funding:{large_input_worker_digest:image,wheelhouse_limit_bytes:4294967296}};
  const folder=new URL('../drizzle/',import.meta.url);
  try {
    raw.exec('CREATE TABLE training_plans(id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT)');
    const run='a'.repeat(32),fp='b'.repeat(64),worker='c'.repeat(64);
    raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?)').run(run,'owner',fp,'{"provider":"runpod_gpu"}');
    for (const file of readdirSync(folder).filter(x=>/^00(6[789]|7[0-7])_owner_runpod_/.test(x)).sort())
      raw.exec(readFileSync(new URL(file,folder),'utf8'));
    raw.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,?,NULL)').run(run,'owner',fp,worker,fp,10);
    raw.prepare('INSERT INTO owner_runpod_inputs VALUES(?,?,?,?,?,?,?,?,?)')
      .run(run,'owner',fp,worker,'source',fp,20,'ready',10);
    raw.prepare('INSERT INTO owner_runpod_input_cleanup VALUES(?,?,?,?,?,?,?,?)')
      .run(run,'source','owner',fp,worker,fp,'confirmed',10);
    const read=()=>raw.prepare('SELECT * FROM owner_runpod_inputs JOIN owner_runpod_input_cleanup USING(plan_id,kind)').get();
    const old=read();
    assert.deepEqual(await runpodStorageReadiness(db),{standard:true,large:false});
    assert.equal(await runpodStorageReady(db,plan),false);
    raw.exec(readFileSync(new URL('0084_owner_runpod_large_inputs.sql',folder),'utf8'));
    assert.deepEqual(read(),old);
    assert.deepEqual(await runpodStorageReadiness(db),{standard:true,large:true});
    assert.equal(await runpodStorageReady(db,plan),true);
    raw.exec('DROP TRIGGER owner_runpod_inputs_v2_plan');
    assert.equal(await runpodStorageReady(db,plan),false);
    assert.equal(await runpodStorageReady(db,{}),true);
    raw.exec('DROP TRIGGER owner_runpod_submission_observation');
    assert.deepEqual(await runpodStorageReadiness(db),{standard:false,large:false});
    assert.equal(await runpodStorageReady(null,plan),false);
    assert.deepEqual(raw.prepare('PRAGMA foreign_key_check').all(),[]);
  } finally {raw.close();}
});
