import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { dispatchOwnerProviderOperation, reconcileOwnerProviderOperation, ownerProviderBindingDigest, restoreOwnerProviderOperation } from './owner_provider_dispatch.js';
import { advanceOwnerProviderOperation, claimOwnerProviderOperation } from './owner_provider_claims.js';
import { canonicalJson } from './canonical_json.js';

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
      JSON.stringify({ provider: 'kaggle', execution_kind: 'owner_selected_python',kaggle_owner:'example',
        provider_max_cost_microusd:0,paid_fallback_allowed:false,staging_max_cost_microusd:100,max_cost_microusd:100,staging_runtime_seconds:600,staging_cpu_cores:1,staging_memory_mib:1024,staging_hourly_microusd:100,
  dataset_upload_runtime_seconds:60,kernel_push_runtime_seconds:60,estimated_total_sandbox_cost_microusd:23 }), 99);
  sqlite.prepare('INSERT INTO owner_kaggle_stage_receipts VALUES(?,?,?,?,?,?)').run(identity.runId,identity.owner,
    identity.fingerprint,identity.bindingSha256,JSON.stringify({dataset_id:identity.datasetId,
      kernel_id:`example/gc-run-${identity.runId}`,runner_sha256:'f'.repeat(64)}),100);
  sqlite.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?)')
    .run(identity.runId,'owner_selected_training',identity.fingerprint,100);
  const db = { prepare(sql) { return { bind(...args) { return { async first() {
    return sqlite.prepare(sql).get(...args) || null;
  } }; } }; } };
  const descriptor = { resource: `example/gc-source-${identity.runId}`,
    source_sha256: 'd'.repeat(64), wheelhouse_sha256: 'e'.repeat(64) };
  return { sqlite, db, identity, descriptor };
}

test('restart restores the exact owner-bound descriptor and rejects tampering', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    await dispatchOwnerProviderOperation(db, identity, descriptor, async () => { throw new Error('lost'); });
    const restored = await restoreOwnerProviderOperation(db, identity.owner, identity.runId,
      identity.fingerprint, identity.operation, 200);
    assert.equal(restored.state, 'sending');
    assert.deepEqual(restored.descriptor, descriptor);
    assert.equal(restored.identity.bindingSha256, identity.bindingSha256);
    assert.equal(await restoreOwnerProviderOperation(db, 'other', identity.runId,
      identity.fingerprint, identity.operation, 200), null);
    sqlite.prepare('UPDATE owner_provider_operation_claims SET descriptor_json=?').run(
      JSON.stringify({ ...descriptor, source_sha256: '0'.repeat(64) }));
    await assert.rejects(restoreOwnerProviderOperation(db, identity.owner, identity.runId,
      identity.fingerprint, identity.operation, 200), /OWNER_PROVIDER_BINDING_INVALID/);
  } finally { sqlite.close(); }
});

test('legacy claim without a descriptor cannot be upgraded into another send', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    await claimOwnerProviderOperation(db, identity);
    assert.equal(await restoreOwnerProviderOperation(db, identity.owner, identity.runId,
      identity.fingerprint, identity.operation, 200), null);
    let sends = 0;
    await assert.rejects(dispatchOwnerProviderOperation(db, identity, descriptor, async () => { sends++; }),
      /OWNER_PROVIDER_BINDING_INVALID/);
    assert.equal(sends, 0);
  } finally { sqlite.close(); }
});

test('unsent claim resumes once only with current quote and budget', async () => {
  for (const mutation of ['none','expired','old_month','over_monthly','over_run','cancelled']) {
    const { sqlite, db, identity, descriptor } = setup();
    try {
      identity.bindingSha256 = await ownerProviderBindingDigest(identity,descriptor);
      sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=?').run(identity.bindingSha256);
      sqlite.exec(`ALTER TABLE modal_compute_budget_reservations ADD COLUMN period_key TEXT;
        UPDATE modal_compute_budget_reservations SET period_key='1970-01';
        CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
        INSERT INTO modal_compute_budget_policy VALUES('workspace',100,100);`);
      sqlite.exec("UPDATE training_plans SET plan_json=json_set(plan_json,'$.quote_expires_at',200)");
      await claimOwnerProviderOperation(db,identity,canonicalJson(descriptor)); // crash before sending
      if (mutation==='expired') sqlite.exec("UPDATE training_plans SET plan_json=json_set(plan_json,'$.quote_expires_at',100)");
      if (mutation==='old_month') sqlite.exec("UPDATE modal_compute_budget_reservations SET period_key='1969-12'");
      if (mutation==='over_monthly') sqlite.exec('UPDATE modal_compute_budget_policy SET monthly_limit_microusd=99');
      if (mutation==='over_run') sqlite.exec('UPDATE modal_compute_budget_policy SET per_run_limit_microusd=99');
      if (mutation==='cancelled') sqlite.exec('UPDATE training_plans SET cancel_requested_at=100');
      let sends=0;
      const send=async()=>{sends++;throw Error('ambiguous');};
      await Promise.all([dispatchOwnerProviderOperation(db,identity,descriptor,send),
        dispatchOwnerProviderOperation(db,identity,descriptor,send)]);
      assert.equal(sends,mutation==='none' ? 1 : 0,mutation);
      await dispatchOwnerProviderOperation(db,identity,descriptor,send);
      assert.equal(sends,mutation==='none' ? 1 : 0,mutation);
    } finally {sqlite.close();}
  }
});

test('lost response is observed and reconciled without a second send', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  let calls = 0;
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    const send = async () => { calls++; throw new Error('connection lost'); };
    assert.deepEqual(await dispatchOwnerProviderOperation(db, identity, descriptor, send), { state: 'uncertain' });
    assert.deepEqual(await dispatchOwnerProviderOperation(db, identity, descriptor, send), { state: 'uncertain' });
    assert.equal(calls, 1);
    const observe = async () => ({ state: 'verified', dataset_id: descriptor.resource, private: true,
      status: 'ready', version: 1, binding_verified: true, source_sha256: descriptor.source_sha256,
      wheelhouse_sha256: descriptor.wheelhouse_sha256 });
    assert.deepEqual(await reconcileOwnerProviderOperation(db, identity, descriptor, observe),
      { state: 'completed', version: 1 });
    assert.equal(calls, 1);
  } finally { sqlite.close(); }
});

test('reconcile is read-only on a missing claim and never prevents a later send', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    assert.deepEqual(await reconcileOwnerProviderOperation(db, identity, descriptor, async () => ({})), { state: 'blocked' });
    const send = async () => ({ state: 'verified', dataset_id: descriptor.resource, private: true,
      status: 'ready', version: 1, binding_verified: true, source_sha256: descriptor.source_sha256,
      wheelhouse_sha256: descriptor.wheelhouse_sha256 });
    assert.deepEqual(await dispatchOwnerProviderOperation(db, identity, descriptor, send),
      { state: 'completed', version: 1 });
  } finally { sqlite.close(); }
});

test('unverified or public provider evidence never completes a claim', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    const send = async () => ({ state: 'verified', dataset_id: descriptor.resource, private: true, version: 1 });
    assert.deepEqual(await dispatchOwnerProviderOperation(db, identity, descriptor, send), { state: 'uncertain' });
    const observe = async () => ({ state: 'verified', dataset_id: descriptor.resource, private: false,
      status: 'ready', version: 1, binding_verified: true });
    assert.deepEqual(await reconcileOwnerProviderOperation(db, identity, descriptor, observe), { state: 'uncertain' });
    const notReady = async () => ({ state: 'verified', dataset_id: descriptor.resource, private: true,
      status: 'processing', version: 1, binding_verified: true });
    assert.deepEqual(await reconcileOwnerProviderOperation(db, identity, descriptor, notReady), { state: 'uncertain' });
    const wrongHash = async () => ({ state: 'verified', dataset_id: descriptor.resource, private: true,
      status: 'ready', version: 1, binding_verified: true, source_sha256: '0'.repeat(64),
      wheelhouse_sha256: descriptor.wheelhouse_sha256 });
    assert.deepEqual(await reconcileOwnerProviderOperation(db, identity, descriptor, wrongHash), { state: 'uncertain' });
  } finally { sqlite.close(); }
});

test('a changed resource or digest cannot use an existing binding', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    let called = false;
    await assert.rejects(dispatchOwnerProviderOperation(db, identity,
      { ...descriptor, source_sha256: 'f'.repeat(64) }, async () => { called = true; }), /OWNER_PROVIDER_BINDING_INVALID/);
    await assert.rejects(dispatchOwnerProviderOperation(db, identity,
      { ...descriptor, resource: 'example/other' }, async () => { called = true; }), /OWNER_PROVIDER_BINDING_INVALID/);
    assert.equal(called, false);
  } finally { sqlite.close(); }
});

test('kernel evidence must match the bound dataset and runner', async () => {
  const { sqlite, db, identity, descriptor } = setup();
  try {
    identity.bindingSha256 = await ownerProviderBindingDigest(identity, descriptor);
    sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET dataset_binding_sha256=? WHERE plan_id=?').run(identity.bindingSha256, identity.runId);
    await claimOwnerProviderOperation(db, identity);
    await advanceOwnerProviderOperation(db, identity, 'sending');
    await advanceOwnerProviderOperation(db, identity, 'completed', 1);
    const kernel = { ...identity, operation: 'kaggle_kernel_push', datasetVersion: 1 };
    const bound = { resource: `example/gc-run-${identity.runId}`, dataset_id: descriptor.resource,
      dataset_version: 1, runner_sha256: 'f'.repeat(64) };
    kernel.bindingSha256 = await ownerProviderBindingDigest(kernel, bound);
    const wrong = async () => ({ state: 'submitted', kernel_id: bound.resource, dataset_id: bound.dataset_id,
      runner_sha256: '0'.repeat(64), version: 1, private: true, binding_verified: true });
    assert.deepEqual(await dispatchOwnerProviderOperation(db, kernel, bound, wrong), { state: 'uncertain' });
    const right = async () => ({ state: 'submitted', kernel_id: bound.resource, dataset_id: bound.dataset_id,
      runner_sha256: bound.runner_sha256, version: 1, private: true, binding_verified: true });
    assert.deepEqual(await reconcileOwnerProviderOperation(db, kernel, bound, right), { state: 'completed', version: 1 });
  } finally { sqlite.close(); }
});
