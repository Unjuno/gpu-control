import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { advanceOwnerProviderOperation, claimOwnerProviderOperation } from './owner_provider_claims.js';
import { ownerKaggleSandboxEstimates } from './training_policy.js';

const plan = {provider:'kaggle',execution_kind:'owner_selected_python',kaggle_owner:'example',
  provider_max_cost_microusd:0,paid_fallback_allowed:false,staging_max_cost_microusd:100,max_cost_microusd:100,staging_runtime_seconds:600,staging_cpu_cores:1,staging_memory_mib:1024,staging_hourly_microusd:100,
  dataset_upload_runtime_seconds:60,kernel_push_runtime_seconds:60,estimated_total_sandbox_cost_microusd:23};

test('sandbox estimate includes bounded verification time without changing legacy estimates', () => {
  assert.equal(ownerKaggleSandboxEstimates(100).total,23);
  assert.equal(ownerKaggleSandboxEstimates(100,300).total,32);
  assert.equal(ownerKaggleSandboxEstimates(100,300,300).total,39);
  assert.equal(ownerKaggleSandboxEstimates(100,0,300),null);
  for (const invalid of [1,29,601,true,-1]) assert.equal(ownerKaggleSandboxEstimates(100,invalid),null);
});

test('long upload is permitted only with verification and its complete budget', async () => {
  const f=setup();
  try {
    const extended={...plan,dataset_upload_runtime_seconds:300,dataset_verification_runtime_seconds:300,
      estimated_total_sandbox_cost_microusd:39};
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({...extended,estimated_total_sandbox_cost_microusd:32}));
    assert.equal(await claimOwnerProviderOperation(f.db,f.identity),null);
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify(extended));
    assert.equal((await claimOwnerProviderOperation(f.db,f.identity)).state,'claimed');
    assert.equal((await advanceOwnerProviderOperation(f.db,f.identity,'sending')).state,'sending');
  } finally { f.sqlite.close(); }
});
function setup() {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans (id TEXT PRIMARY KEY, owner_id TEXT, fingerprint TEXT,
    plan_json TEXT, dispatch_claimed_at INTEGER, dispatch_rejection TEXT, cancelled_at INTEGER,
    cancel_requested_at INTEGER, provider_result_json TEXT, cleanup_confirmed_at INTEGER)`);
  sqlite.exec(readFileSync(new URL('../drizzle/0053_owner_provider_operation_claims.sql', import.meta.url), 'utf8'));
  sqlite.exec(readFileSync(new URL('../drizzle/0054_owner_provider_descriptors.sql', import.meta.url), 'utf8'));
  sqlite.exec(readFileSync(new URL('../drizzle/0056_owner_kaggle_stage_receipts.sql', import.meta.url), 'utf8'));
  sqlite.exec(`CREATE TABLE provider_free_policies(provider TEXT,max_cost_microusd INTEGER,paid_fallback_allowed INTEGER);
    INSERT INTO provider_free_policies VALUES('kaggle',0,0);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT,source TEXT,plan_fingerprint TEXT,reserved_microusd INTEGER);`);
  const identity = { owner: 'owner', runId: 'a'.repeat(32), fingerprint: 'b'.repeat(64),
    bindingSha256: 'c'.repeat(64), operation: 'kaggle_dataset_create', datasetVersion: null,
    datasetId: `example/gc-source-${'a'.repeat(32)}`, now: 100 };
  sqlite.prepare('INSERT INTO training_plans VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL)')
    .run(identity.runId, identity.owner, identity.fingerprint,
      JSON.stringify(plan), 99);
  sqlite.prepare('INSERT INTO owner_kaggle_stage_receipts VALUES(?,?,?,?,?,?)').run(identity.runId,identity.owner,
    identity.fingerprint,identity.bindingSha256,JSON.stringify({dataset_id:identity.datasetId,
      kernel_id:`example/gc-run-${identity.runId}`,runner_sha256:'f'.repeat(64)}),100);
  sqlite.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?)')
    .run(identity.runId,'owner_selected_training',identity.fingerprint,100);
  const db = { prepare(sql) { return { bind(...args) { return { async first() {
    return sqlite.prepare(sql).get(...args) || null;
  } }; } }; } };
  return { sqlite, db, identity };
}

test('only one claimant may send and an ambiguous send cannot be retried', async () => {
  const { sqlite, db, identity } = setup();
  try {
    const claims = await Promise.all(Array.from({ length: 5 }, () => claimOwnerProviderOperation(db, identity)));
    assert.equal(claims.filter((item) => item.created).length, 1);
    const sends = await Promise.all(Array.from({ length: 5 }, () => advanceOwnerProviderOperation(db, identity, 'sending')));
    assert.equal(sends.filter(Boolean).length, 1);
    assert.equal((await claimOwnerProviderOperation(db, identity)).state, 'sending');
    assert.equal(await advanceOwnerProviderOperation(db, identity, 'preflight_blocked'), null);
    assert.deepEqual(await advanceOwnerProviderOperation(db, identity, 'completed', 1),
      Object.assign(Object.create(null), { state: 'completed', provider_version: 1 }));
    assert.equal(await advanceOwnerProviderOperation(db, identity, 'sending'), null);
  } finally { sqlite.close(); }
});

test('verification-inclusive plans bind their additional runtime into the same budget at claim and send', async () => {
  const f=setup();
  try {
    const extended={...plan,dataset_verification_runtime_seconds:300,estimated_total_sandbox_cost_microusd:32};
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify(extended));
    assert.equal((await claimOwnerProviderOperation(f.db,f.identity)).state,'claimed');
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({...extended,estimated_total_sandbox_cost_microusd:23}));
    assert.equal(await advanceOwnerProviderOperation(f.db,f.identity,'sending'),null);
    f.sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify(extended));
    assert.equal((await advanceOwnerProviderOperation(f.db,f.identity,'sending')).state,'sending');
  } finally { f.sqlite.close(); }
});

test('claim is owner/plan/binding scoped and kernel requires completed dataset', async () => {
  const { sqlite, db, identity } = setup();
  try {
    const kernel = { ...identity, operation: 'kaggle_kernel_push', datasetVersion: 1 };
    const descriptor=JSON.stringify({resource:`example/gc-run-${identity.runId}`,dataset_id:identity.datasetId,
      dataset_version:1,runner_sha256:'f'.repeat(64)});
    assert.equal(await claimOwnerProviderOperation(db, kernel), null);
    assert.equal(await claimOwnerProviderOperation(db, { ...identity, owner: 'other' }), null);
    await claimOwnerProviderOperation(db, identity);
    assert.equal(await claimOwnerProviderOperation(db, { ...identity, bindingSha256: 'd'.repeat(64) }), null);
    await advanceOwnerProviderOperation(db, identity, 'sending');
    await advanceOwnerProviderOperation(db, identity, 'completed', 1);
    assert.equal(await claimOwnerProviderOperation(db, { ...kernel, datasetVersion: 2 }), null);
    assert.equal(await claimOwnerProviderOperation(db, { ...kernel, datasetId: `other/gc-source-${identity.runId}` }), null);
    assert.equal((await claimOwnerProviderOperation(db, kernel, descriptor)).created, true);
  } finally { sqlite.close(); }
});

test('cancel intent prevents new claim or sending, while completion remains recordable', async () => {
  const { sqlite, db, identity } = setup();
  try {
    await claimOwnerProviderOperation(db, identity);
    sqlite.prepare('UPDATE training_plans SET cancel_requested_at=100 WHERE id=?').run(identity.runId);
    assert.equal(await advanceOwnerProviderOperation(db, identity, 'sending'), null);
    assert.equal(await claimOwnerProviderOperation(db, { ...identity, operation: 'kaggle_kernel_push', datasetVersion: 1 }), null);
    assert.equal((await advanceOwnerProviderOperation(db, identity, 'preflight_blocked')).state, 'preflight_blocked');
  } finally { sqlite.close(); }
});

test('paid or undispatched plans cannot claim free Kaggle operations', async () => {
  const { sqlite, db, identity } = setup();
  try {
    sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({ provider: 'modal', execution_kind: 'owner_selected_python' }));
    assert.equal(await claimOwnerProviderOperation(db, identity), null);
    sqlite.prepare('UPDATE training_plans SET plan_json=?, dispatch_claimed_at=NULL').run(
      JSON.stringify(plan));
    assert.equal(await claimOwnerProviderOperation(db, identity), null);
  } finally { sqlite.close(); }
});

test('a provider response arriving after cancellation can still be recorded', async () => {
  const { sqlite, db, identity } = setup();
  try {
    await claimOwnerProviderOperation(db, identity);
    await advanceOwnerProviderOperation(db, identity, 'sending');
    sqlite.prepare('UPDATE training_plans SET cancel_requested_at=100 WHERE id=?').run(identity.runId);
    assert.equal((await advanceOwnerProviderOperation(db, identity, 'completed', 1)).state, 'completed');
  } finally { sqlite.close(); }
});

test('dataset claim requires the exact stage receipt, free policy, and reserved staging budget', async () => {
  for (const mutation of [
    "DELETE FROM owner_kaggle_stage_receipts",
    "UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256='" + 'd'.repeat(64) + "'",
    "UPDATE owner_kaggle_stage_receipts SET binding_json='{}'",
    "DELETE FROM modal_compute_budget_reservations",
    "UPDATE modal_compute_budget_reservations SET reserved_microusd=99",
    "UPDATE provider_free_policies SET paid_fallback_allowed=1",
  ]) {
    const { sqlite, db, identity } = setup();
    try {
      sqlite.exec(mutation);
      assert.equal(await claimOwnerProviderOperation(db, identity), null, mutation);
      assert.equal(sqlite.prepare('SELECT count(*) n FROM owner_provider_operation_claims').get().n, 0);
    } finally { sqlite.close(); }
  }
});

test('revoking free policy or receipt after claim prevents sending', async () => {
  for (const mutation of ["UPDATE provider_free_policies SET paid_fallback_allowed=1",
    'DELETE FROM owner_kaggle_stage_receipts', 'DELETE FROM modal_compute_budget_reservations',
    'UPDATE training_plans SET cleanup_confirmed_at=200', "UPDATE training_plans SET provider_result_json='{}'"]) {
    const { sqlite, db, identity } = setup();
    try {
      assert.equal((await claimOwnerProviderOperation(db, identity)).created, true);
      sqlite.exec(mutation);
      assert.equal(await advanceOwnerProviderOperation(db, identity, 'sending'), null, mutation);
      assert.equal(sqlite.prepare('SELECT state FROM owner_provider_operation_claims').get().state, 'claimed');
    } finally { sqlite.close(); }
  }
});

test('kernel claim and send are bound to stage runner and kernel identity', async () => {
  for (const [field, tamper] of [['runner_sha256','receipt'],['resource','receipt'],
    ['runner_sha256','descriptor'],['resource','descriptor']]) {
    const { sqlite, db, identity } = setup();
    try {
      await claimOwnerProviderOperation(db, identity);
      await advanceOwnerProviderOperation(db, identity, 'sending');
      await advanceOwnerProviderOperation(db, identity, 'completed', 1);
      const kernel={...identity,operation:'kaggle_kernel_push',datasetVersion:1};
      const valid={resource:`example/gc-run-${identity.runId}`,dataset_id:identity.datasetId,
        dataset_version:1,runner_sha256:'f'.repeat(64)};
      const wrong={...valid,[field]:field==='resource' ? `example/gc-run-${'d'.repeat(32)}` : 'e'.repeat(64)};
      assert.equal(await claimOwnerProviderOperation(db,kernel,JSON.stringify(wrong)),null);
      assert.equal((await claimOwnerProviderOperation(db,kernel,JSON.stringify(valid))).created,true);
      if (tamper==='receipt') {
        const receipt=JSON.parse(sqlite.prepare('SELECT binding_json FROM owner_kaggle_stage_receipts').get().binding_json);
        receipt[field==='resource' ? 'kernel_id' : field]=wrong[field];
        sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET binding_json=?').run(JSON.stringify(receipt));
      } else sqlite.prepare("UPDATE owner_provider_operation_claims SET descriptor_json=? WHERE operation='kaggle_kernel_push'")
        .run(JSON.stringify(wrong));
      assert.equal(await advanceOwnerProviderOperation(db,kernel,'sending'),null);
      assert.equal(sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE operation='kaggle_kernel_push'").get().state,'claimed');
    } finally {sqlite.close();}
  }
});

test('kernel sending rechecks the completed dataset version atomically', async () => {
  for (const mutation of ["UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE operation='kaggle_dataset_create'",
    "UPDATE owner_provider_operation_claims SET provider_version=2 WHERE operation='kaggle_dataset_create'"]) {
    const {sqlite,db,identity}=setup();
    try {
      await claimOwnerProviderOperation(db,identity);
      await advanceOwnerProviderOperation(db,identity,'sending');
      await advanceOwnerProviderOperation(db,identity,'completed',1);
      const kernel={...identity,operation:'kaggle_kernel_push',datasetVersion:1};
      const descriptor={resource:`example/gc-run-${identity.runId}`,dataset_id:identity.datasetId,
        dataset_version:1,runner_sha256:'f'.repeat(64)};
      assert.equal((await claimOwnerProviderOperation(db,kernel,JSON.stringify(descriptor))).created,true);
      sqlite.exec(mutation);
      assert.equal(await advanceOwnerProviderOperation(db,kernel,'sending'),null);
    } finally {sqlite.close();}
  }
});

test('legacy plan or budget that excludes upload cannot create or send a claim', async () => {
  for (const patch of [
    { dataset_upload_runtime_seconds: undefined, estimated_total_sandbox_cost_microusd: undefined },
    { dataset_upload_runtime_seconds: 61 },
    { estimated_total_sandbox_cost_microusd: 22 },
    { staging_hourly_microusd: 1000, estimated_total_sandbox_cost_microusd: 223 },
  ]) {
    const { sqlite, db, identity } = setup();
    try {
      sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify({ ...plan, ...patch }));
      assert.equal(await claimOwnerProviderOperation(db, identity), null);
    } finally { sqlite.close(); }
  }
  const { sqlite, db, identity } = setup();
  try {
    assert.equal((await claimOwnerProviderOperation(db, identity)).state, 'claimed');
    const legacy = { ...plan }; delete legacy.dataset_upload_runtime_seconds;
    sqlite.prepare('UPDATE training_plans SET plan_json=?').run(JSON.stringify(legacy));
    assert.equal(await advanceOwnerProviderOperation(db, identity, 'sending'), null);
  } finally { sqlite.close(); }
});
