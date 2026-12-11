import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { advanceOwnerProviderOperation, claimOwnerProviderOperation } from '../experimental/owner_provider_claims.js';

function setup() {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans (id TEXT PRIMARY KEY, owner_id TEXT, fingerprint TEXT,
    plan_json TEXT, dispatch_claimed_at INTEGER, dispatch_rejection TEXT, cancelled_at INTEGER,
    cancel_requested_at INTEGER)`);
  sqlite.exec(readFileSync(new URL('../drizzle/0053_owner_provider_operation_claims.sql', import.meta.url), 'utf8'));
  sqlite.exec(readFileSync(new URL('../drizzle/0054_owner_provider_descriptors.sql', import.meta.url), 'utf8'));
  const identity = { owner: 'owner', runId: 'a'.repeat(32), fingerprint: 'b'.repeat(64),
    bindingSha256: 'c'.repeat(64), operation: 'kaggle_dataset_create', datasetVersion: null,
    datasetId: `example/gc-source-${'a'.repeat(32)}`, now: 100 };
  sqlite.prepare('INSERT INTO training_plans VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL)')
    .run(identity.runId, identity.owner, identity.fingerprint,
      JSON.stringify({ provider: 'kaggle', execution_kind: 'owner_selected_python' }), 99);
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

test('claim is owner/plan/binding scoped and kernel requires completed dataset', async () => {
  const { sqlite, db, identity } = setup();
  try {
    const kernel = { ...identity, operation: 'kaggle_kernel_push', datasetVersion: 1 };
    assert.equal(await claimOwnerProviderOperation(db, kernel), null);
    assert.equal(await claimOwnerProviderOperation(db, { ...identity, owner: 'other' }), null);
    await claimOwnerProviderOperation(db, identity);
    assert.equal(await claimOwnerProviderOperation(db, { ...identity, bindingSha256: 'd'.repeat(64) }), null);
    await advanceOwnerProviderOperation(db, identity, 'sending');
    await advanceOwnerProviderOperation(db, identity, 'completed', 1);
    assert.equal(await claimOwnerProviderOperation(db, { ...kernel, datasetVersion: 2 }), null);
    assert.equal(await claimOwnerProviderOperation(db, { ...kernel, datasetId: `other/gc-source-${identity.runId}` }), null);
    assert.equal((await claimOwnerProviderOperation(db, kernel)).created, true);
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
      JSON.stringify({ provider: 'kaggle', execution_kind: 'owner_selected_python' }));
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
