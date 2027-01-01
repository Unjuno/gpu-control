import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { beginKaggleDatasetVerification, claimKaggleDatasetVerification, recordKaggleVerificationObservation } from './owner_kaggle_verify_claim.js';
import { progressKaggleDatasetVerification } from './owner_kaggle_verify_dispatch.js';
import { ownerProviderBindingDigest } from './owner_provider_dispatch.js';

function fixture() {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans (id TEXT PRIMARY KEY,owner_id TEXT,fingerprint TEXT,plan_json TEXT,
    dispatch_claimed_at INTEGER,dispatch_rejection TEXT,cancelled_at INTEGER,cancel_requested_at INTEGER,
    provider_result_json TEXT,cleanup_confirmed_at INTEGER);
    CREATE TABLE owner_provider_operation_claims(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,
      binding_sha256 TEXT,dataset_id TEXT,state TEXT,provider_version INTEGER,dataset_version INTEGER,updated_at INTEGER,descriptor_json TEXT);
    CREATE TABLE owner_kaggle_sandboxes(plan_id TEXT,owner_id TEXT,fingerprint TEXT,operation TEXT,
      binding_sha256 TEXT,sandbox_id TEXT,stopped_at INTEGER,not_created_at INTEGER);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT,source TEXT,plan_fingerprint TEXT,period_key TEXT,reserved_microusd INTEGER);
    CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
    INSERT INTO modal_compute_budget_policy VALUES('workspace',100,100);
    CREATE TABLE owner_kaggle_stage_receipts(plan_id TEXT,owner_id TEXT,fingerprint TEXT,dataset_binding_sha256 TEXT,binding_json TEXT);
    CREATE TABLE provider_free_policies(provider TEXT,max_cost_microusd INTEGER,paid_fallback_allowed INTEGER);
    INSERT INTO provider_free_policies VALUES ('kaggle',0,0);`);
  sqlite.exec(readFileSync(new URL('../drizzle/0062_kaggle_dataset_verification.sql', import.meta.url),'utf8'));
  sqlite.exec(readFileSync(new URL('../drizzle/0063_kaggle_verification_observations.sql', import.meta.url),'utf8'));
  const identity = { owner:'owner', runId:'a'.repeat(32), fingerprint:'b'.repeat(64),
    bindingSha256:'c'.repeat(64), datasetId:`example/gc-source-${'a'.repeat(32)}`, now:100 };
  const plan = { provider:'kaggle', execution_kind:'owner_selected_python', kaggle_owner:'example',
    paid_fallback_allowed:false, provider_max_cost_microusd:0, staging_runtime_seconds:600,
    dataset_upload_runtime_seconds:60, kernel_push_runtime_seconds:60, dataset_verification_runtime_seconds:300,
    staging_hourly_microusd:100, estimated_total_sandbox_cost_microusd:32, max_cost_microusd:100, quote_expires_at:200,
    staging_max_cost_microusd:100 };
  const {owner,runId,fingerprint,bindingSha256,datasetId} = identity;
  sqlite.prepare('INSERT INTO training_plans VALUES(?,?,?,?,1,NULL,NULL,NULL,NULL,NULL)').run(runId,owner,fingerprint,JSON.stringify(plan));
  sqlite.prepare("INSERT INTO owner_provider_operation_claims VALUES(?,?,?,'kaggle_dataset_create',?,?,'sending',NULL,NULL,100,NULL)")
    .run(runId,owner,fingerprint,bindingSha256,datasetId);
  sqlite.prepare("INSERT INTO owner_kaggle_sandboxes VALUES(?,?,?,'kaggle_dataset_create',?,'sb-12345678',99,NULL)")
    .run(runId,owner,fingerprint,bindingSha256);
  sqlite.prepare("INSERT INTO modal_compute_budget_reservations VALUES(?,'owner_selected_training',?,'1970-01',100)").run(runId,fingerprint);
  sqlite.prepare('INSERT INTO owner_kaggle_stage_receipts VALUES(?,?,?,?,?)')
    .run(runId,owner,fingerprint,bindingSha256,JSON.stringify({dataset_id:datasetId}));
  const db = { prepare(sql) { return { bind(...args) { return { async first() {
    return sqlite.prepare(sql).get(...args) || null;
  } }; } }; } };
  return { sqlite, db, identity, plan };
}

test('one owner-bound verification claim survives a retry without another claim', async () => {
  const f=fixture();
  try {
    assert.deepEqual(await claimKaggleDatasetVerification(f.db,f.identity),{created:true,state:'claimed'});
    assert.deepEqual(await claimKaggleDatasetVerification(f.db,f.identity),{created:false,state:'claimed'});
    assert.equal(await claimKaggleDatasetVerification(f.db,{...f.identity,owner:'other'}),null);
    assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_kaggle_dataset_verifications').get().n,1);
  } finally { f.sqlite.close(); }
});

test('lost verifier create response is inspected, not resent, and exact evidence advances the same dataset', async () => {
  const f=fixture();
  try {
    const identity={...f.identity,operation:'kaggle_dataset_create',datasetVersion:null};
    const descriptor={resource:identity.datasetId,source_sha256:'d'.repeat(64),wheelhouse_sha256:'e'.repeat(64)};
    identity.bindingSha256=await ownerProviderBindingDigest(identity,descriptor);
    for (const table of ['owner_provider_operation_claims','owner_kaggle_sandboxes'])
      f.sqlite.prepare(`UPDATE ${table} SET binding_sha256=?`).run(identity.bindingSha256);
    f.sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=?').run(identity.bindingSha256);
    let sends=0, inspections=0;
    const send=async () => { sends++; throw new Error('lost response'); };
    const inspect=async receipt => { inspections++; return {state:'verified',sandbox_state:'stopped',
      sandbox_id:'sb-12345678',cleanup:'unknown',dataset_id:receipt.dataset_id,dataset_version:1,
      binding_sha256:receipt.binding_sha256,source_sha256:receipt.source_sha256,wheelhouse_sha256:receipt.wheelhouse_sha256}; };
    assert.equal((await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect)).state,'uncertain');
    assert.equal((await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect)).state,'completed');
    assert.equal(sends,1); assert.equal(inspections,1);
    assert.equal(f.sqlite.prepare('SELECT provider_version FROM owner_provider_operation_claims').get().provider_version,1);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
    assert.equal((await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect)).state,'uncertain');
    assert.equal(sends,1);
  } finally { f.sqlite.close(); }
});

test('an interrupted unsent claim resumes once while concurrent recovery cannot duplicate it', async () => {
  const f=fixture();
  try {
    const identity={...f.identity,operation:'kaggle_dataset_create',datasetVersion:null};
    const descriptor={resource:identity.datasetId,source_sha256:'d'.repeat(64),wheelhouse_sha256:'e'.repeat(64)};
    identity.bindingSha256=await ownerProviderBindingDigest(identity,descriptor);
    for (const table of ['owner_provider_operation_claims','owner_kaggle_sandboxes'])
      f.sqlite.prepare(`UPDATE ${table} SET binding_sha256=?`).run(identity.bindingSha256);
    f.sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=?').run(identity.bindingSha256);
    await claimKaggleDatasetVerification(f.db,identity); // worker stopped before begin
    let sends=0;
    const send=async()=>{ sends++; throw new Error('lost response'); };
    const inspect=async()=>({state:'unknown'});
    await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect,{allowStart:false});
    assert.equal(sends,0);
    await Promise.all([progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect),
      progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect)]);
    assert.equal(sends,1);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_kaggle_dataset_verifications').get().state,'sending');
    await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect);
    assert.equal(sends,1);
  } finally { f.sqlite.close(); }
});

test('only matching stopped verifier evidence is persisted, never overall cleanup', async () => {
  const f=fixture();
  try {
    await claimKaggleDatasetVerification(f.db,f.identity);
    await beginKaggleDatasetVerification(f.db,f.identity);
    const descriptor={resource:f.identity.datasetId,source_sha256:'d'.repeat(64),wheelhouse_sha256:'e'.repeat(64)};
    const observed={state:'verified',sandbox_state:'stopped',sandbox_id:'sb-12345678',cleanup:'unknown',
      dataset_id:f.identity.datasetId,dataset_version:1,binding_sha256:f.identity.bindingSha256,
      source_sha256:descriptor.source_sha256,wheelhouse_sha256:descriptor.wheelhouse_sha256};
    assert.equal(await recordKaggleVerificationObservation(f.db,f.identity,descriptor,{...observed,source_sha256:'f'.repeat(64)}),null);
    assert.equal(await recordKaggleVerificationObservation(f.db,f.identity,descriptor,{...observed,cleanup:'confirmed'}),null);
    assert.equal((await recordKaggleVerificationObservation(f.db,f.identity,descriptor,{state:'running',sandbox_id:'sb-12345678'})).state,'sending');
    assert.equal(await recordKaggleVerificationObservation(f.db,f.identity,descriptor,{...observed,sandbox_id:'sb-87654321'}),null);
    assert.equal((await recordKaggleVerificationObservation(f.db,f.identity,descriptor,observed)).state,'verified');
    assert.equal(await recordKaggleVerificationObservation(f.db,f.identity,descriptor,observed),null);
    assert.deepEqual({...f.sqlite.prepare('SELECT state,sandbox_stopped_at,verified_at,not_created_at FROM owner_kaggle_dataset_verifications').get()},
      {state:'verified',sandbox_stopped_at:100,verified_at:100,not_created_at:null});
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
  } finally { f.sqlite.close(); }
});

test('precreate evidence cannot overwrite an observed verifier sandbox', async () => {
  const f=fixture();
  try {
    await claimKaggleDatasetVerification(f.db,f.identity);
    await beginKaggleDatasetVerification(f.db,f.identity);
    const descriptor={resource:f.identity.datasetId,source_sha256:'d'.repeat(64),wheelhouse_sha256:'e'.repeat(64)};
    await recordKaggleVerificationObservation(f.db,f.identity,descriptor,{state:'running',sandbox_id:'sb-12345678'});
    const blocked={state:'precreate_blocked',owner:f.identity.owner,run_id:f.identity.runId,
      fingerprint:f.identity.fingerprint,binding_sha256:f.identity.bindingSha256,operation:'kaggle_dataset_verify'};
    assert.equal(await recordKaggleVerificationObservation(f.db,f.identity,descriptor,blocked),null);
  } finally { f.sqlite.close(); }
});

test('a stopped but unsuccessful verifier records termination without proving input or cleanup', async () => {
  const f=fixture();
  try {
    const identity={...f.identity,operation:'kaggle_dataset_create',datasetVersion:null};
    const descriptor={resource:identity.datasetId,source_sha256:'d'.repeat(64),wheelhouse_sha256:'e'.repeat(64)};
    identity.bindingSha256=await ownerProviderBindingDigest(identity,descriptor);
    for (const table of ['owner_provider_operation_claims','owner_kaggle_sandboxes'])
      f.sqlite.prepare(`UPDATE ${table} SET binding_sha256=?`).run(identity.bindingSha256);
    f.sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=?').run(identity.bindingSha256);
    let sends=0, inspections=0;
    const send=async()=>{sends++;return {state:'uncertain'};};
    const inspect=async()=>{inspections++;return {state:'stopped_unverified',sandbox_id:'sb-12345678',
      binding_sha256:identity.bindingSha256,cleanup:'unknown'};};
    assert.equal((await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect,{allowStart:false})).state,'uncertain');
    assert.equal(sends,0); assert.equal(inspections,0);
    await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect);
    assert.equal((await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect,{allowStart:false})).phase,'verification_stopped_unverified');
    assert.equal((await progressKaggleDatasetVerification(f.db,identity,descriptor,send,inspect)).phase,'verification_stopped_unverified');
    assert.equal(sends,1); assert.equal(inspections,1);
    const row=f.sqlite.prepare('SELECT state,sandbox_stopped_at,verified_at FROM owner_kaggle_dataset_verifications').get();
    assert.equal(row.state,'uncertain'); assert.equal(row.sandbox_stopped_at,100); assert.equal(row.verified_at,null);
    assert.equal(f.sqlite.prepare('SELECT state FROM owner_provider_operation_claims').get().state,'sending');
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('verification needs a stopped exact sender, free policy and budget including verification', async () => {
  for (const mutation of [
    'UPDATE owner_kaggle_sandboxes SET stopped_at=NULL',
    "UPDATE owner_kaggle_sandboxes SET binding_sha256='" + 'd'.repeat(64) + "'",
    'DELETE FROM modal_compute_budget_reservations',
    "UPDATE modal_compute_budget_reservations SET period_key='1969-12'",
    'UPDATE modal_compute_budget_policy SET per_run_limit_microusd=99',
    'UPDATE modal_compute_budget_policy SET monthly_limit_microusd=99',
    'DELETE FROM owner_kaggle_stage_receipts',
    'UPDATE provider_free_policies SET paid_fallback_allowed=1',
    'UPDATE training_plans SET cancel_requested_at=99',
    "UPDATE training_plans SET plan_json=json_remove(plan_json,'$.dataset_verification_runtime_seconds')",
    "UPDATE training_plans SET plan_json=json_set(plan_json,'$.estimated_total_sandbox_cost_microusd',23)",
    "UPDATE training_plans SET plan_json=json_set(plan_json,'$.staging_max_cost_microusd',99)",
    "UPDATE training_plans SET plan_json=json_set(plan_json,'$.quote_expires_at',100)",
  ]) {
    const f=fixture();
    try {
      f.sqlite.exec(mutation);
      assert.equal(await claimKaggleDatasetVerification(f.db,f.identity),null,mutation);
      assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_kaggle_dataset_verifications').get().n,0);
    } finally { f.sqlite.close(); }
  }
});

test('only one caller can begin a claimed verification, and retries cannot start it again', async () => {
  const f=fixture();
  try {
    assert.equal((await claimKaggleDatasetVerification(f.db,f.identity)).created,true);
    const begun=await Promise.all(Array.from({length:5},()=>beginKaggleDatasetVerification(f.db,f.identity)));
    assert.equal(begun.filter(Boolean).length,1);
    assert.equal(begun.find(Boolean).state,'sending');
    assert.equal(await beginKaggleDatasetVerification(f.db,f.identity),null);
  } finally { f.sqlite.close(); }
});

test('verification fence accepts longer upload only when included in its cost', async () => {
  const f=fixture();
  try {
    const longer={...f.plan,dataset_upload_runtime_seconds:300,estimated_total_sandbox_cost_microusd:39};
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({...longer,estimated_total_sandbox_cost_microusd:32}));
    assert.equal(await claimKaggleDatasetVerification(f.db,f.identity),null);
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify(longer));
    assert.equal((await claimKaggleDatasetVerification(f.db,f.identity)).created,true);
    assert.equal((await beginKaggleDatasetVerification(f.db,f.identity)).state,'sending');
  } finally { f.sqlite.close(); }
});

test('begin rechecks cancellation, sender stop, monthly budget, receipt and free policy', async () => {
  for (const mutation of [
    'UPDATE training_plans SET cancel_requested_at=100',
    'UPDATE owner_kaggle_sandboxes SET stopped_at=NULL',
    "UPDATE modal_compute_budget_reservations SET period_key='1969-12'",
    'UPDATE modal_compute_budget_policy SET per_run_limit_microusd=99',
    'UPDATE modal_compute_budget_policy SET monthly_limit_microusd=99',
    'DELETE FROM owner_kaggle_stage_receipts',
    'UPDATE provider_free_policies SET paid_fallback_allowed=1',
    "UPDATE training_plans SET plan_json=json_set(plan_json,'$.quote_expires_at',100)",
  ]) {
    const f=fixture();
    try {
      assert.equal((await claimKaggleDatasetVerification(f.db,f.identity)).created,true);
      f.sqlite.exec(mutation);
      assert.equal(await beginKaggleDatasetVerification(f.db,f.identity),null,mutation);
      assert.equal(f.sqlite.prepare('SELECT state FROM owner_kaggle_dataset_verifications').get().state,'claimed');
    } finally { f.sqlite.close(); }
  }
});
