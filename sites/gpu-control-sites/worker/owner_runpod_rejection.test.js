import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { recordOwnerRunpodSourceRejection } from './owner_runpod_rejection.js';

const reason='OWNER_RUNPOD_SOURCE_ADMISSION_DISABLED',owner='owner',run='a'.repeat(32),fp='b'.repeat(64);
function fixture() {
  const raw=new DatabaseSync(':memory:');
  raw.exec(`CREATE TABLE training_plans(id TEXT, owner_id TEXT, fingerprint TEXT, plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT,source TEXT,plan_fingerprint TEXT);
    CREATE TABLE owner_runpod_source_stages(plan_id TEXT);
    CREATE TABLE owner_runpod_input_descriptions(plan_id TEXT);
    CREATE TABLE owner_runpod_upload_stages(plan_id TEXT);
    CREATE TABLE owner_runpod_execution_claims(plan_id TEXT);
    CREATE TABLE owner_runpod_claim_credentials(plan_id TEXT);
    CREATE TABLE owner_runpod_inputs(plan_id TEXT);
    CREATE TABLE owner_runpod_submissions(plan_id TEXT);`);
  raw.prepare('INSERT INTO training_plans VALUES(?,?,?,?,?,NULL)').run(run,owner,fp,
    JSON.stringify({provider:'runpod_gpu',execution_kind:'owner_selected_python'}),100);
  raw.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?)').run(run,'owner_selected_training',fp);
  const db={prepare(sql){return {bind(...values){return {sql,values};}};},async batch(statements){
    raw.exec('BEGIN');try {const result=statements.map(s=>({meta:{changes:Number(raw.prepare(s.sql).run(...s.values).changes)}}));
      raw.exec('COMMIT');return result;} catch(e){raw.exec('ROLLBACK');throw e;}}};
  return {raw,db};
}
test('durable pre-create rejection releases only the matching reservation, including on replay',async()=>{
  const f=fixture();try {
    f.raw.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?)').run('c'.repeat(32),'owner_selected_training',fp);
    assert.equal(await recordOwnerRunpodSourceRejection(f.db,owner,run,fp,reason),true);
    assert.equal(await recordOwnerRunpodSourceRejection(f.db,owner,run,fp,reason),true);
    assert.equal(f.raw.prepare('SELECT dispatch_rejection FROM training_plans').get().dispatch_rejection,reason);
    assert.equal(f.raw.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations').get().n,1);
  } finally {f.raw.close();}
});
test('recorded downstream work or another owner prevents rejection and release',async()=>{
  for(const table of ['owner_runpod_source_stages','owner_runpod_input_descriptions','owner_runpod_upload_stages',
    'owner_runpod_execution_claims','owner_runpod_claim_credentials','owner_runpod_inputs','owner_runpod_submissions']) {
    const f=fixture();try {
      f.raw.prepare(`INSERT INTO ${table} VALUES(?)`).run(run);
      assert.equal(await recordOwnerRunpodSourceRejection(f.db,owner,run,fp,reason),false);
      assert.equal(f.raw.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations').get().n,1);
      assert.equal(f.raw.prepare('SELECT dispatch_rejection FROM training_plans').get().dispatch_rejection,null);
    } finally {f.raw.close();}
  }
  const f=fixture();try {
    assert.equal(await recordOwnerRunpodSourceRejection(f.db,'other',run,fp,reason),false);
    assert.equal(f.raw.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations').get().n,1);
  } finally {f.raw.close();}
});
