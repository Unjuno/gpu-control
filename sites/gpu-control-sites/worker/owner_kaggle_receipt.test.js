import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import test from 'node:test';
import { sha256Hex } from './sha256.js';
import { dispatchOwnerProviderOperation, ownerProviderBindingDigest } from './owner_provider_dispatch.js';
import { claimOwnerProviderOperation } from './owner_provider_claims.js';
import { canonicalJson } from './canonical_json.js';
import { utcMonthKey } from './provider_budget_policy.js';
import { loadOwnerKaggleChunkContext, loadOwnerKagglePartialCheckpointContext, loadOwnerKaggleStatusContext, readOwnerKaggleChunk, readOwnerKaggleStatus, recordOwnerKaggleKernelObservation } from './owner_kaggle_receipt.js';
import { handleTrainingTool } from './training_tools.js';
import { persistTrainingProviderObservation, persistTrainingTerminalResult, trainingPlanState } from './training_plan_state.js';
import { recordOwnerKaggleStageReceipt, recordOwnerKaggleStageStop } from './owner_kaggle_stage_receipt.js';
import { resolveOwnerEvaluationCheckpoint } from './owner_evaluation_checkpoint.js';
import { reserveVerifiedKaggleCache } from '../prototypes/kaggle_cache_reservation.js';
import * as cacheReservationModule from '../prototypes/kaggle_cache_reservation.js';
import { cacheVerifiedKagglePage, cleanupOwnedKaggleCacheBinding, cleanupVerifiedKaggleCache, verifyCachedKaggleArtifact } from '../prototypes/kaggle_cache_lifecycle.js';
import { sweepExpiredKaggleCache } from './kaggle_cache_lifecycle.js';
import { cachePartialKaggleCheckpointPage } from '../prototypes/kaggle_partial_page.js';
import { KAGGLE_ARTIFACT_PAGE_BYTES } from '../prototypes/kaggle_artifact_cache.js';
import { createHash } from 'node:crypto';
import { dispatchMcpTool } from './mcp_tool_dispatch.js';
import { claimOwnerKaggleCheckpointExport, beginOwnerKaggleCheckpointExport,
  completeOwnerKaggleCheckpointExport, recordOwnerKaggleExportSender,
  recordOwnerKaggleExportStopped } from './owner_kaggle_export_claim.js';

function installTestDigestStream() {
  const original = crypto.DigestStream;
  crypto.DigestStream = class extends WritableStream {
    constructor() {
      const hash = createHash('sha256'); let finish;
      const digest = new Promise((resolve) => { finish = resolve; });
      super({ write(bytes) { hash.update(bytes); }, close() { finish(Uint8Array.from(hash.digest()).buffer); } });
      this.digest = digest;
    }
  };
  return () => { crypto.DigestStream = original; };
}

async function setup(checkpointPath = 'checkpoint/checkpoint.pt', task = 'train') {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec(`CREATE TABLE training_plans (id TEXT PRIMARY KEY, owner_id TEXT, fingerprint TEXT,
    plan_json TEXT, dispatch_claimed_at INTEGER, dispatch_rejection TEXT, cancelled_at INTEGER,
    cancel_requested_at INTEGER, cleanup_confirmed_at INTEGER, provider_result_json TEXT,
    expires_at INTEGER, provider_observation_json TEXT);
    CREATE TABLE training_authorizations (plan_id TEXT, owner_id TEXT, fingerprint TEXT,
      authorization_id TEXT, authorization_source TEXT, authorization_reference TEXT, decision_record_id TEXT,
      authorized_by TEXT, control_plane_sha TEXT, target_repository TEXT, target_sha TEXT, image_digest TEXT,
      provider TEXT, provider_resource_id TEXT, gpu_count INTEGER, runtime_seconds INTEGER, max_cost_microusd INTEGER,
      authorized_at INTEGER, expires_at INTEGER, consumed_at INTEGER);
    CREATE TABLE provider_free_policies(provider TEXT,max_cost_microusd INTEGER,paid_fallback_allowed INTEGER);
    INSERT INTO provider_free_policies VALUES('kaggle',0,0);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT,source TEXT,plan_fingerprint TEXT,reserved_microusd INTEGER);`);
  for (const file of ['0053_owner_provider_operation_claims.sql', '0054_owner_provider_descriptors.sql', '0055_owner_kaggle_status_limit.sql', '0056_owner_kaggle_stage_receipts.sql', '0057_owner_kaggle_sandbox_tracking.sql', '0059_kaggle_precreate_rejection.sql', '0060_kaggle_source_stage_stop.sql', '0061_kaggle_kernel_observations.sql'])
    sqlite.exec(readFileSync(new URL(`../drizzle/${file}`, import.meta.url), 'utf8'));
  const runId = 'a'.repeat(32), owner = 'owner';
  const plan = { provider: 'kaggle', execution_kind: 'owner_selected_python', kaggle_owner: 'example',
    accelerator: 'NvidiaTeslaT4', commit: 'c'.repeat(40), repository: 'owner/private',
    manifest_sha256: '3'.repeat(64), lock_sha256: '4'.repeat(64), dependencies_lock: 'requirements.lock',
    command: ['python', 'train.py'], runtime_seconds: 300, provider_max_cost_microusd:0,
    paid_fallback_allowed:false, staging_max_cost_microusd:100, max_cost_microusd:100, quote_expires_at:2000000000,
    staging_runtime_seconds:600,staging_cpu_cores:1,staging_memory_mib:1024,staging_hourly_microusd:100,dataset_upload_runtime_seconds:60,kernel_push_runtime_seconds:60,estimated_total_sandbox_cost_microusd:23,
    manifest: { task, outputs: ['metrics.json', ...(checkpointPath ? [checkpointPath] : []), 'artifacts/report.txt'] } };
  const planJson = JSON.stringify(plan), fingerprint = await sha256Hex(JSON.stringify([owner, planJson]));
  const checkpoint = { filename: 'checkpoint.pt', size_bytes: 3, sha256: 'd'.repeat(64) };
  const artifact = { path: 'artifacts/report.txt', artifact_id: await sha256Hex('artifacts/report.txt'),
    size_bytes: 4, sha256: 'e'.repeat(64) };
  const result = { state: 'succeeded', gpu_used: true, checkpoint, artifacts: [artifact] };
  sqlite.prepare(`INSERT INTO training_plans (id,owner_id,fingerprint,plan_json,dispatch_claimed_at,
    cleanup_confirmed_at,provider_result_json,expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)`)
    .run(runId, owner, fingerprint, planJson, 1, null, null, 2000000000);
  const db = { prepare(sql) { return { bind(...args) { return {
    async first() { return sqlite.prepare(sql).get(...args) || null; },
    async all() { return { results: sqlite.prepare(sql).all(...args) }; },
    async run() { return { meta: { changes: Number(sqlite.prepare(sql).run(...args).changes) } }; },
  }; } }; }, async batch(statements) { sqlite.exec('BEGIN'); try {
    const results = []; for (const statement of statements) results.push(await statement.run());
    sqlite.exec('COMMIT'); return results;
  } catch (error) { sqlite.exec('ROLLBACK'); throw error; } } };
  const dataset = { owner, runId, fingerprint, operation: 'kaggle_dataset_create', datasetVersion: null,
    datasetId: `example/gc-source-${runId}`, now: 100 };
  const source = { resource: dataset.datasetId, source_sha256: 'f'.repeat(64), wheelhouse_sha256: '1'.repeat(64) };
  dataset.bindingSha256 = await ownerProviderBindingDigest(dataset, source);
  sqlite.prepare('INSERT INTO owner_kaggle_stage_receipts VALUES(?,?,?,?,?,?)').run(runId,owner,fingerprint,
    dataset.bindingSha256,JSON.stringify({dataset_id:dataset.datasetId,
      kernel_id:`example/gc-run-${runId}`,runner_sha256:'2'.repeat(64)}),100);
  sqlite.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?)')
    .run(runId,'owner_selected_training',fingerprint,100);
  await dispatchOwnerProviderOperation(db, dataset, source, async () => ({ state: 'verified',
    dataset_id: source.resource, private: true, status: 'ready', version: 1, binding_verified: true,
    source_sha256: source.source_sha256, wheelhouse_sha256: source.wheelhouse_sha256 }));
  const kernel = { ...dataset, operation: 'kaggle_kernel_push', datasetVersion: 1 };
  const descriptor = { resource: `example/gc-run-${runId}`, dataset_id: dataset.datasetId,
    dataset_version: 1, runner_sha256: '2'.repeat(64) };
  kernel.bindingSha256 = await ownerProviderBindingDigest(kernel, descriptor);
  await dispatchOwnerProviderOperation(db, kernel, descriptor, async () => ({ state: 'submitted',
    kernel_id: descriptor.resource, dataset_id: descriptor.dataset_id, runner_sha256: descriptor.runner_sha256,
    version: 1, private: true, binding_verified: true }));
  sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=?,provider_result_json=? WHERE id=?')
    .run(10, JSON.stringify(result), runId);
  return { sqlite, db, owner, runId, fingerprint, checkpoint, artifact, plan, result };
}

test('resolves only recorded owner checkpoint and declared artifact against exact kernel', async () => {
  const f = await setup();
  try {
    const checkpoint = await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200);
    assert.deepEqual(checkpoint.descriptor, f.checkpoint);
    assert.equal(checkpoint.runner_sha256, '2'.repeat(64));
    assert.equal(checkpoint.account, 'example');
    const artifact = await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, f.artifact.artifact_id, 200);
    assert.deepEqual(artifact.descriptor, f.artifact);
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, 'other', f.runId, 'checkpoint', 200), /RUN_NOT_FOUND/);
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, '0'.repeat(64), 200), /ARTIFACT_NOT_AVAILABLE/);
  } finally { f.sqlite.close(); }
});

test('terminal Kaggle output is bound to the same owned run and never claims GPU or cleanup', async () => {
  const f = await setup();
  try {
    const { readOwnerKaggleOutput } = await import('./owner_kaggle_receipt.js');
    assert.equal(typeof readOwnerKaggleOutput, 'function');
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const output = { state:'completed_gpu_unverified', gpu_used:null, exit_code:0, checkpoint:f.checkpoint,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
      artifacts:[f.artifact], output:'ok', output_truncated:false, kernel_id:`example/gc-run-${f.runId}`,
      version:1, runner_sha256:'2'.repeat(64), binding_verified:true, private:true };
    const value = await readOwnerKaggleOutput(f.db, f.owner, f.runId, 200, async (receipt) => {
      assert.equal(receipt.owner, f.owner); assert.equal(receipt.run_id, f.runId);
      assert.deepEqual(receipt.artifact_paths, ['artifacts/report.txt']); return output;
    });
    assert.equal(value.state, 'completed_gpu_unverified');
    assert.equal(value.gpu_used, null); assert.equal(value.cleanup, 'unknown');
    assert.equal(value.metrics.values.loss, 0.5);
    assert.equal(value.kaggle_process_sm_observed, undefined);
    const sampled = await readOwnerKaggleOutput(f.db, f.owner, f.runId, 205,
      async () => ({...output, kaggle_process_sm_observed:true}));
    assert.equal(sampled.kaggle_process_sm_observed,true);
    assert.equal(sampled.gpu_used,null);
    assert.equal(sampled.state,'completed_gpu_unverified');
    await assert.rejects(readOwnerKaggleOutput(f.db, f.owner, f.runId, 210,
      async () => ({...output,kaggle_process_sm_observed:'true'})), /PROVIDER_RESULT_INVALID/);
    await assert.rejects(readOwnerKaggleOutput(f.db, 'other', f.runId, 215, async () => assert.fail()), /RUN_NOT_FOUND/);
    await assert.rejects(readOwnerKaggleOutput(f.db, f.owner, f.runId, 215, async () => ({...output, gpu_used:true})), /PROVIDER_RESULT_INVALID/);
  } finally { f.sqlite.close(); }
});

test('evaluation result without checkpoint is saved without inventing a checkpoint action', async () => {
  const f = await setup(null, 'evaluate');
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending', observed_at:190}));
    const output = {state:'completed_gpu_unverified',gpu_used:null,exit_code:0,checkpoint:null,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{score:0.5}},
      artifacts:[f.artifact],output:'ok',output_truncated:false,kernel_id:`example/gc-run-${f.runId}`,
      version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
    const services = {env:{DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'},owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,tool,args)=>{assert.equal(tool,'training_status');assert.equal(args.approved_plan.manifest.task,'evaluate');return output;}};
    const status = await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(status.machine_state.state,'completed_gpu_unverified');
    assert.equal(status.machine_state.checkpoint,null);
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.ok(!status.next_allowed_actions.includes('training_checkpoint'));
    assert.ok(status.next_allowed_actions.includes('training_artifact'));
    const saved = await trainingPlanState(services.env,f.owner,f.runId);
    assert.equal(saved.machine_state.metrics.values.score,0.5);
    assert.ok(!saved.next_allowed_actions.includes('training_checkpoint'));
    await assert.rejects(loadOwnerKaggleChunkContext(f.db,f.owner,f.runId,'checkpoint',200,true),/RESULT_NOT_READY/);
    assert.equal((await loadOwnerKaggleChunkContext(f.db,f.owner,f.runId,f.artifact.artifact_id,200,true)).descriptor.path,
      'artifacts/report.txt');
  } finally { f.sqlite.close(); }
});

test('failed checkpoint-free evaluation does not suggest checkpoint recovery', async () => {
  const f = await setup(null, 'evaluate');
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const failed={state:'failed',gpu_used:null,exit_code:null,checkpoint:null,metrics:null,artifacts:[],
      output:'',output_truncated:false,failure_code:'TRAINING_RUNTIME_LIMIT',kernel_id:`example/gc-run-${f.runId}`,
      version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
    const status=await handleTrainingTool('training_status',{run_id:f.runId},{env:{DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'},
      owner:f.owner,isConfigured:()=>true,delegate:async()=>failed});
    assert.equal(status.machine_state.state,'failed');
    assert.ok(!status.next_allowed_actions.includes('training_checkpoint'));
  } finally {f.sqlite.close();}
});

test('Kaggle output rejects nonterminal observations and malformed result evidence', async () => {
  const f = await setup();
  try {
    const { readOwnerKaggleOutput } = await import('./owner_kaggle_receipt.js');
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=?').run(JSON.stringify({state:'running',observed_at:190}));
    await assert.rejects(readOwnerKaggleOutput(f.db, f.owner, f.runId, 200, async () => assert.fail('nonterminal')),
      /RESULT_NOT_READY/);
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=?').run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const output = { state:'completed_gpu_unverified', gpu_used:null, exit_code:0, checkpoint:f.checkpoint,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
      artifacts:[f.artifact], output:'ok', output_truncated:false, kernel_id:`example/gc-run-${f.runId}`,
      version:1, runner_sha256:'2'.repeat(64), binding_verified:true, private:true };
    for (const invalid of [{...output, kernel_id:'other/gc-run-' + f.runId},
      {...output, metrics:{...output.metrics,values:{loss:Infinity}}}, {...output, artifacts:[]},
      {...output, cleanup:'confirmed'}]) {
      f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
      await assert.rejects(readOwnerKaggleOutput(f.db, f.owner, f.runId, 200, async () => invalid), /PROVIDER_RESULT_INVALID/);
    }
  } finally { f.sqlite.close(); }
});

test('owner may read bounded unverified checkpoint chunks from a saved partial result only when enabled', async () => {
  const f=await setup();
  try {
    const hash=await sha256Hex(Uint8Array.from([1,2,3]));
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:3,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    const env={DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'};
    let calls=0;
    const services={env,owner:f.owner,isConfigured:()=>true,delegate:async (_env,owner,tool,args)=>{
      calls++; assert.equal(owner,f.owner); assert.equal(tool,'training_checkpoint');
      assert.equal(args.kaggle_receipt.descriptor.sha256,hash);
      assert.equal(Object.hasOwn(args.kaggle_receipt,'integrity'),false);
      return {state:'succeeded',kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),
        private:true,binding_verified:true,chunk:{offset:0,next_offset:3,eof:true,size_bytes:3,sha256:hash,
          integrity:'unverified_until_full_file_sha256_matches',data:'AQID'}};
    }};
    const args={run_id:f.runId,offset:0,max_bytes:3};
    await assert.rejects(handleTrainingTool('training_checkpoint',args,services),/RESULT_NOT_READY/);
    env.OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED='true';
    const state=await trainingPlanState(env,f.owner,f.runId);
    assert.ok(state.next_allowed_actions.includes('training_checkpoint'));
    const result=await handleTrainingTool('training_checkpoint',args,services);
    assert.equal(result.machine_state.data,'AQID');
    assert.equal(result.machine_state.integrity,'unverified_until_full_file_sha256_matches');
    assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.match(result.human_summary,/providerの申告値/);
    await assert.rejects(handleTrainingTool('training_checkpoint',args,{...services,owner:'other'}),/RUN_NOT_FOUND/);
    assert.equal(calls,1);
  } finally {f.sqlite.close();}
});

async function exportClaimFixture() {
  const f=await setup();
  f.sqlite.exec(`DROP TABLE modal_compute_budget_reservations;
    CREATE TABLE modal_compute_budget_policy(scope TEXT PRIMARY KEY,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
    INSERT INTO modal_compute_budget_policy VALUES('workspace',1000000,30000000);
    CREATE TABLE modal_compute_budget_reservations(run_id TEXT PRIMARY KEY,source TEXT,plan_fingerprint TEXT,
      period_key TEXT,reserved_microusd INTEGER,created_at INTEGER);`);
  f.sqlite.exec(readFileSync(new URL('../drizzle/0064_owner_kaggle_checkpoint_exports.sql', import.meta.url),'utf8'));
  f.sqlite.exec(readFileSync(new URL('../drizzle/0065_owner_kaggle_export_sender.sql', import.meta.url),'utf8'));
  const period=new Date().toISOString().slice(0,7);
  f.sqlite.prepare('INSERT INTO modal_compute_budget_reservations VALUES(?,?,?,?,?,?)')
    .run(f.runId,'owner_selected_training',f.fingerprint,period,100000,100);
  const sha='b'.repeat(64);
  f.sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=NULL,provider_result_json=NULL,provider_observation_json=? WHERE id=?')
    .run(JSON.stringify({state:'cleanup_pending',observed_at:100,checkpoint_state:'unverified',checkpoint_reported_size_bytes:70000000,
      checkpoint_reported_sha256:sha,partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
  f.env={DB:f.db,OWNER_KAGGLE_EXPORT_HF_REPO:'example/private',OWNER_KAGGLE_EXPORT_MAX_MICROUSD:'20000',
    OWNER_KAGGLE_EXPORT_4G_HOURLY_MICROUSD:'120000',
    OWNER_KAGGLE_EXPORT_QUOTE_EXPIRES_AT:String(Math.floor(Date.now()/1000)+3600)};
  return f;
}

test('export requires a current rate covering its full 300-second sandbox', async () => {
  const f=await exportClaimFixture();
  try {
    delete f.env.OWNER_KAGGLE_EXPORT_4G_HOURLY_MICROUSD;
    f.env.OWNER_KAGGLE_EXPORT_HOURLY_MICROUSD='120000';
    assert.equal((await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId)).reason,'EXPORT_QUOTE_UNAVAILABLE');
    f.env.OWNER_KAGGLE_EXPORT_4G_HOURLY_MICROUSD='240001';
    assert.equal((await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId)).reason,'EXPORT_QUOTE_UNAVAILABLE');
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_checkpoint_exports').get().n,0);
    f.env.OWNER_KAGGLE_EXPORT_4G_HOURLY_MICROUSD='240000';
    const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
    assert.equal(claim.state,'claimed');
    f.env.OWNER_KAGGLE_EXPORT_QUOTE_EXPIRES_AT=String(Math.floor(Date.now()/1000)-1);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),false);
    f.env.OWNER_KAGGLE_EXPORT_QUOTE_EXPIRES_AT=String(Math.floor(Date.now()/1000)+3600);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),true);
    f.env.OWNER_KAGGLE_EXPORT_QUOTE_EXPIRES_AT=String(Math.floor(Date.now()/1000)-1);
    assert.equal((await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId)).state,'sending');
  } finally {f.sqlite.close();}
});

test('checkpoint export MCP action is gated, owner-bound, and recovers the same sender', async () => {
  const f=await exportClaimFixture();
  try {
    const calls=[];
    const services={env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (_env,owner,tool,args)=>{
      calls.push({tool,args});
      const identity={owner,run_id:f.runId,plan_fingerprint:f.fingerprint,binding_sha256:args.export_binding};
      if (args.kaggle_export_start) return {...identity,state:'running',sandbox_id:'sb-Abcdefgh1234'};
      if (args.kaggle_export_inspect) return {...identity,state:'stopped',sandbox_id:'sb-Abcdefgh1234'};
      if (args.kaggle_export_reconcile) return {...identity,state:'verified',receipt:{service:'huggingface_hub',
        repo_id:'example/private',repo_type:'model',path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),
        sha256:'b'.repeat(64),size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true}};
      throw new Error('unexpected_call');
    }};
    assert.equal((await handleTrainingTool('training_checkpoint_export',{run_id:f.runId},services)).blocking_reason,'KAGGLE_EXPORT_UNAVAILABLE');
    f.env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED='true';
    await assert.rejects(handleTrainingTool('training_checkpoint_export',{run_id:f.runId},{...services,owner:'other'}),/RUN_NOT_FOUND/);
    assert.equal(calls.length,0);
    const first=await handleTrainingTool('training_checkpoint_export',{run_id:f.runId},services);
    assert.equal(first.machine_state.export_state,'running');
    const second=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(second.machine_state.checkpoint_export_state,'completed');
    assert.equal(second.machine_state.checkpoint_export.private,true);
    assert.deepEqual(calls.map(x=>x.tool),['training_submit','training_status','training_status']);
    assert.equal(calls[2].args.kaggle_export_reconcile,'sb-Abcdefgh1234');
    const {progressOwnerKaggleCheckpointExport}=await import('./owner_kaggle_export_orchestrator.js');
    const unused={start:()=>assert.fail('must not start'),inspect:()=>assert.fail('must not inspect'),
      reconcile:()=>assert.fail('must not reconcile')};
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,unused,{allowStart:false})).state,'not_started');
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('large Kaggle checkpoint status advertises export only when released', async () => {
  const f=await exportClaimFixture();
  try {
    let state=await trainingPlanState(f.env,f.owner,f.runId);
    assert.deepEqual(state.next_allowed_actions,['training_status']);
    f.env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED='true';
    state=await trainingPlanState(f.env,f.owner,f.runId);
    assert.deepEqual(state.next_allowed_actions,['training_status','training_checkpoint_export']);
    f.env.OWNER_KAGGLE_OUTPUT_READ_ENABLED='true';
    f.env.OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED='true';
    state=await trainingPlanState(f.env,f.owner,f.runId);
    assert.deepEqual(state.next_allowed_actions,['training_status','training_checkpoint','training_checkpoint_export']);
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:100,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:70000000,partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    state=await trainingPlanState(f.env,f.owner,f.runId);
    assert.ok(!state.next_allowed_actions.includes('training_checkpoint_export'));
    await assert.rejects(trainingPlanState(f.env,'other',f.runId),/RUN_NOT_FOUND/);
  } finally {f.sqlite.close();}
});

test('first large checkpoint observation exposes the released export action', async () => {
  const f=await exportClaimFixture();
  try {
    f.env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED='true';
    f.env.OWNER_KAGGLE_OUTPUT_READ_ENABLED='true';
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}),f.runId);
    const output={state:'cleanup_pending',provider_state:'complete',checkpoint_state:'unverified',
      checkpoint_reported_size_bytes:70000000,checkpoint_reported_sha256:'b'.repeat(64),
      partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT',gpu_used:null,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
      kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
    const status=await handleTrainingTool('training_status',{run_id:f.runId},{env:f.env,owner:f.owner,
      isConfigured:()=>true,delegate:async()=>output});
    assert.ok(status.next_allowed_actions.includes('training_checkpoint_export'));
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.equal(status.machine_state.gpu_used,null);
  } finally {f.sqlite.close();}
});

test('ordinary status cannot create or reserve a checkpoint export', async () => {
  const {progressOwnerKaggleCheckpointExport}=await import('./owner_kaggle_export_orchestrator.js');
  const f=await exportClaimFixture();
  try {
    const adapter={start:()=>assert.fail('must not start'),inspect:()=>assert.fail('must not inspect'),
      reconcile:()=>assert.fail('must not reconcile')};
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter,{allowStart:false})).state,'not_started');
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_checkpoint_exports').get().n,0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations').get().n,1);
  } finally {f.sqlite.close();}
});

test('ambiguous export remains visible and status never sends a replacement', async () => {
  const f=await exportClaimFixture();
  try {
    f.env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED='true';
    const calls=[];
    const services={env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (_env,_owner,tool,args)=>{
      calls.push({tool,args});
      if (args.kaggle_export_start) throw new Error('lost response');
      if (args.kaggle_export_inspect) return {state:'uncertain'};
      assert.fail('unexpected provider call');
    }};
    const first=await handleTrainingTool('training_checkpoint_export',{run_id:f.runId},services);
    assert.equal(first.machine_state.export_state,'uncertain');
    assert.equal(first.blocking_reason,'CHECKPOINT_EXPORT_OUTCOME_UNCONFIRMED');
    const second=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(second.machine_state.checkpoint_export_state,'uncertain');
    assert.equal(second.blocking_reason,'CHECKPOINT_EXPORT_OUTCOME_UNCONFIRMED');
    assert.equal(calls.filter(({tool})=>tool==='training_submit').length,1);
    // The provider can complete and cleanup can be confirmed while export is
    // ambiguous. Both the run state and the original sender stay observable.
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?,cleanup_confirmed_at=? WHERE id=?')
      .run(JSON.stringify(f.result),10,f.runId);
    const third=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(third.machine_state.state,'succeeded');
    assert.equal(third.machine_state.cleanup_state,'confirmed');
    assert.equal(third.machine_state.checkpoint_export_state,'uncertain');
    assert.equal(calls.filter(({tool})=>tool==='training_submit').length,1);
  } finally {f.sqlite.close();}
});

test('export can finish after its training result and cleanup become terminal', async () => {
  const f=await exportClaimFixture();
  try {
    f.env.OWNER_KAGGLE_EXPORT_RELEASE_ENABLED='true';
    let sends=0;
    const services={env:f.env,owner:f.owner,isConfigured:()=>true,delegate:async (_env,owner,_tool,args)=>{
      const identity={owner,run_id:f.runId,plan_fingerprint:f.fingerprint,binding_sha256:args.export_binding};
      if (args.kaggle_export_start) { sends++; return {...identity,state:'running',sandbox_id:'sb-Abcdefgh1234'}; }
      if (args.kaggle_export_inspect) return {...identity,state:'stopped',sandbox_id:'sb-Abcdefgh1234'};
      if (args.kaggle_export_reconcile) return {...identity,state:'verified',receipt:{service:'huggingface_hub',
        repo_id:'example/private',repo_type:'model',path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),
        sha256:'b'.repeat(64),size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true}};
      throw new Error('unexpected_call');
    }};
    assert.equal((await handleTrainingTool('training_checkpoint_export',{run_id:f.runId},services)).machine_state.export_state,'running');
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?,cleanup_confirmed_at=? WHERE id=?')
      .run(JSON.stringify(f.result),10,f.runId);
    const status=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(status.machine_state.state,'succeeded');
    assert.equal(status.machine_state.cleanup_state,'confirmed');
    assert.equal(status.machine_state.checkpoint_export_state,'completed');
    assert.equal(sends,1);
  } finally {f.sqlite.close();}
});

test('export orchestration recovers a lost send without duplicating it', async () => {
  const {progressOwnerKaggleCheckpointExport}=await import('./owner_kaggle_export_orchestrator.js');
  const f=await exportClaimFixture();
  try {
    let sends=0, inspections=0, reconciles=0;
    const envelope=(request,state)=>({owner:f.owner,run_id:f.runId,plan_fingerprint:f.fingerprint,
      binding_sha256:request.export_binding,state,sandbox_id:'sb-Abcdefgh1234'});
    const adapter={
      async start() { sends++; throw new Error('response lost'); },
      async inspect(request) { inspections++; return envelope(request,inspections===1?'running':'stopped'); },
      async reconcile(request) { reconciles++; return {...envelope(request,'verified'),receipt:{service:'huggingface_hub',
        repo_id:'example/private',repo_type:'model',path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),
        sha256:'b'.repeat(64),size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true}}; }
    };
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter)).state,'uncertain');
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter)).state,'running');
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter)).state,'completed');
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=NULL WHERE id=?').run(f.runId);
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter)).state,'completed');
    assert.deepEqual([sends,inspections,reconciles],[1,2,1]);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
    await assert.rejects(progressOwnerKaggleCheckpointExport(f.env,'other',f.runId,adapter),/RUN_NOT_FOUND/);
  } finally {f.sqlite.close();}
});

test('export orchestration rejects a mismatched adapter response', async () => {
  const {progressOwnerKaggleCheckpointExport}=await import('./owner_kaggle_export_orchestrator.js');
  const f=await exportClaimFixture();
  try {
    let sends=0, reconciles=0;
    const adapter={async start(request) { sends++; return {owner:'other',run_id:f.runId,plan_fingerprint:f.fingerprint,
      binding_sha256:request.export_binding,state:'stopped',sandbox_id:'sb-Abcdefgh1234'}; },
      async inspect() { throw new Error('unavailable'); },async reconcile() { reconciles++; }};
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter)).state,'uncertain');
    assert.equal((await progressOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,adapter)).state,'uncertain');
    assert.equal(sends,1); assert.equal(reconciles,0);
    assert.equal(f.sqlite.prepare('SELECT sandbox_stopped_at FROM owner_kaggle_checkpoint_exports').get().sandbox_stopped_at,null);
  } finally {f.sqlite.close();}
});

test('checkpoint export reserves shared budget once and fences duplicate sends', async () => {
  const f=await exportClaimFixture();
  try {
    const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
    assert.equal(claim.state,'claimed');
    assert.deepEqual(await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId),claim);
    assert.equal(f.sqlite.prepare('SELECT SUM(reserved_microusd) n FROM modal_compute_budget_reservations').get().n,120000);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,'other',f.runId,claim.binding_sha256),false);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,'f'.repeat(64)),false);
    assert.deepEqual(await Promise.all([beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),
      beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256)]),[true,false]);
    assert.equal((await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId)).state,'sending');
    await assert.rejects(claimOwnerKaggleCheckpointExport({...f.env,OWNER_KAGGLE_EXPORT_HF_REPO:'example/other'},f.owner,f.runId),/EXPORT_BINDING_INVALID/);
    await assert.rejects(claimOwnerKaggleCheckpointExport(f.env,'other',f.runId),/RUN_NOT_FOUND/);
  } finally {f.sqlite.close();}
});

test('checkpoint export persists only the exact verified receipt and never overwrites it', async () => {
  const f=await exportClaimFixture();
  try {
    const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
    const receipt={service:'huggingface_hub',repo_id:'example/private',repo_type:'model',
      path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),sha256:'b'.repeat(64),
      size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true};
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),false);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),true);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,'other',f.runId,claim.binding_sha256,receipt),false);
    for (const change of [{sha256:'e'.repeat(64)},{size_bytes:1},{source_sha:'d'.repeat(40)},
      {repo_id:'example/other'},{private:false},{path_in_repo:'unrelated'},{token:'must not persist'}]) {
      try { assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,
        {...receipt,...change}),false); } catch (error) { assert.match(error.message,/EXPORT_RECEIPT_INVALID/); }
      assert.equal(f.sqlite.prepare('SELECT state FROM owner_kaggle_checkpoint_exports').get().state,'sending');
    }
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),false);
    assert.equal(await recordOwnerKaggleExportSender(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Abcdefgh1234'),true);
    assert.equal(await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Abcdefgh1234'),true);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),true);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),true);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,
      {...receipt,revision:'f'.repeat(40)}),false);
    const saved=f.sqlite.prepare('SELECT state,receipt_json FROM owner_kaggle_checkpoint_exports').get();
    assert.equal(saved.state,'completed'); assert.deepEqual(JSON.parse(saved.receipt_json),receipt);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),false);
    assert.equal(f.sqlite.prepare('SELECT SUM(reserved_microusd) n FROM modal_compute_budget_reservations').get().n,120000);
  } finally {f.sqlite.close();}
});

test('HF evaluation resolves only the exact completed owner export without claiming run cleanup', async () => {
  const f=await exportClaimFixture();
  try {
    const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
    const receipt={service:'huggingface_hub',repo_id:'example/private',repo_type:'model',
      path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),sha256:'b'.repeat(64),
      size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true};
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId,{allowVerifiedExport:true}),/CHECKPOINT_SOURCE_NOT_READY/);
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),true);
    assert.equal(await recordOwnerKaggleExportSender(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Abcdefgh1234'),true);
    assert.equal(await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Abcdefgh1234'),true);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),true);
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId),/CHECKPOINT_SOURCE_NOT_READY/);
    const result=await resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId,{allowVerifiedExport:true});
    assert.deepEqual(result,{reference:{run_id:f.runId,provider:'kaggle',plan_fingerprint:f.fingerprint,
      source_commit:f.plan.commit,size_bytes:70000000,sha256:'b'.repeat(64)},cleanup_state:'unknown'});
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,'other',f.runId,{allowVerifiedExport:true}),/CHECKPOINT_SOURCE_NOT_FOUND/);
    f.sqlite.prepare('UPDATE owner_kaggle_checkpoint_exports SET receipt_json=?').run(JSON.stringify({...receipt,sha256:'f'.repeat(64)}));
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId,{allowVerifiedExport:true}),/CHECKPOINT_SOURCE_NOT_READY/);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('HF adapter input resolves owner-bound exported checkpoint entirely from saved state', async () => {
  const {loadOwnerHfKaggleExportContext}=await import('../prototypes/owner_hf_checkpoint_context.js');
  const f=await exportClaimFixture();
  try {
    const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
    const artifact={service:'huggingface_hub',repo_id:'example/private',repo_type:'model',
      path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),sha256:'b'.repeat(64),
      size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true};
    await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256);
    await recordOwnerKaggleExportSender(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Abcdefgh1234');
    await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Abcdefgh1234');
    await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,artifact);
    const evalRun='c'.repeat(32),evalPlan={provider:'huggingface_space',execution_kind:'owner_selected_python',
      manifest:{task:'evaluate'},paid_fallback_allowed:false,provider_max_cost_microusd:0,repository:'owner/project',
      commit:'d'.repeat(40),control_plane_sha:'e'.repeat(40),image_digest:'reviewed-image',provider_resource_id:'private-space',
      gpu_count:1,runtime_seconds:60,max_cost_microusd:100000,
      checkpoint_source:{run_id:f.runId,provider:'kaggle',plan_fingerprint:f.fingerprint,source_commit:f.plan.commit,
        size_bytes:artifact.size_bytes,sha256:artifact.sha256}};
    const json=JSON.stringify(evalPlan),fp=await sha256Hex(JSON.stringify([f.owner,json]));
    f.sqlite.prepare(`INSERT INTO training_plans(id,owner_id,fingerprint,plan_json,expires_at,dispatch_claimed_at)
      VALUES(?,?,?,?,?,?)`).run(evalRun,f.owner,fp,json,300,200);
    f.sqlite.prepare(`INSERT INTO training_authorizations(plan_id,owner_id,fingerprint,authorization_id,authorization_source,
      authorization_reference,decision_record_id,authorized_by,control_plane_sha,target_repository,target_sha,image_digest,
      provider,provider_resource_id,gpu_count,runtime_seconds,max_cost_microusd,authorized_at,expires_at,consumed_at)
      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`).run(evalRun,f.owner,fp,'f'.repeat(32),'chatgpt_mcp_write_confirmation',
        '9'.repeat(64),`training-plan:${evalRun}:${fp}`,f.owner,evalPlan.control_plane_sha,evalPlan.repository,evalPlan.commit,
        evalPlan.image_digest,evalPlan.provider,evalPlan.provider_resource_id,1,60,100000,100,250,200);
    const context=await loadOwnerHfKaggleExportContext(f.db,f.owner,evalRun,fp,200);
    assert.deepEqual(context.export_receipt,artifact);
    assert.equal(context.source_plan.run_id,f.runId);
    assert.equal(context.kaggle_receipt.owner,f.owner);
    assert.equal(context.kaggle_receipt.runner_sha256,'2'.repeat(64));
    assert.deepEqual(context.kaggle_receipt.artifact_paths,['artifacts/report.txt']);
    await assert.rejects(loadOwnerHfKaggleExportContext(f.db,'other',evalRun,fp,200),/RUN_NOT_FOUND/);
    f.sqlite.prepare('UPDATE owner_kaggle_checkpoint_exports SET receipt_json=?').run(JSON.stringify({...artifact,sha256:'0'.repeat(64)}));
    await assert.rejects(loadOwnerHfKaggleExportContext(f.db,f.owner,evalRun,fp,200),/HF_CHECKPOINT_BINDING_INVALID/);
  } finally {f.sqlite.close();}
});

test('lost checkpoint export response requires stop evidence for the exact recorded sender', async () => {
  const f=await exportClaimFixture();
  try {
    const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
    const receipt={service:'huggingface_hub',repo_id:'example/private',repo_type:'model',
      path_in_repo:`runs/${f.runId}/checkpoint.pt`,revision:'a'.repeat(40),sha256:'b'.repeat(64),
      size_bytes:70000000,run_id:f.runId,source_sha:f.plan.commit,private:true};
    const sender='sb-Abcdefgh1234';
    assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),true);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),false);
    assert.equal(await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,sender),false);
    assert.equal(await recordOwnerKaggleExportSender(f.db,'other',f.runId,claim.binding_sha256,sender),false);
    assert.equal(await recordOwnerKaggleExportSender(f.db,f.owner,f.runId,claim.binding_sha256,sender),true);
    assert.equal(await recordOwnerKaggleExportSender(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Other12345678'),false);
    assert.equal(await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,'sb-Other12345678'),false);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),false);
    assert.equal(await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,sender),true);
    assert.equal(await recordOwnerKaggleExportStopped(f.db,f.owner,f.runId,claim.binding_sha256,sender),true);
    assert.equal(await recordOwnerKaggleExportSender(f.db,f.owner,f.runId,claim.binding_sha256,sender),false);
    assert.equal(await completeOwnerKaggleCheckpointExport(f.db,f.owner,f.runId,claim.binding_sha256,receipt),true);
    const state=f.sqlite.prepare('SELECT state,sandbox_id,sandbox_stopped_at FROM owner_kaggle_checkpoint_exports').get();
    assert.equal(state.state,'completed'); assert.equal(state.sandbox_id,sender); assert.ok(state.sandbox_stopped_at>0);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('checkpoint export cannot reserve above shared per-run or monthly limits', async () => {
  for (const [perRun,monthly] of [[110000,30000000],[1000000,110000]]) {
    const f=await exportClaimFixture();
    try {
      f.sqlite.prepare('UPDATE modal_compute_budget_policy SET per_run_limit_microusd=?,monthly_limit_microusd=?').run(perRun,monthly);
      const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
      assert.equal(claim.state,'blocked');
      assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_kaggle_checkpoint_exports').get().n,0);
      assert.equal(f.sqlite.prepare('SELECT count(*) n FROM modal_compute_budget_reservations').get().n,1);
    } finally {f.sqlite.close();}
  }
});

test('checkpoint export will not send if the receipt or reserved budget changes', async () => {
  for (const change of ['observation','budget','period','configured_budget','configured_repo']) {
    const f=await exportClaimFixture();
    try {
      const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
      if (change==='observation') f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
        .run(JSON.stringify({state:'failed'}),f.runId);
      if (change==='budget') f.sqlite.prepare('UPDATE modal_compute_budget_policy SET per_run_limit_microusd=100000').run();
      if (change==='period') f.sqlite.prepare('UPDATE modal_compute_budget_reservations SET period_key=? WHERE run_id=?')
        .run('2000-01',claim.reservation_id);
      if (change==='configured_budget') f.env.OWNER_KAGGLE_EXPORT_MAX_MICROUSD='10000';
      if (change==='configured_repo') f.env.OWNER_KAGGLE_EXPORT_HF_REPO='example/other';
      assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),false);
      assert.equal(f.sqlite.prepare('SELECT state FROM owner_kaggle_checkpoint_exports').get().state,'claimed');
    } finally {f.sqlite.close();}
  }
});

test('unsent checkpoint export re-reserves in a new month only within its budget', async () => {
  for (const hasBudget of [true,false]) {
    const f=await exportClaimFixture();
    try {
      const claim=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
      f.sqlite.prepare('UPDATE modal_compute_budget_reservations SET period_key=? WHERE run_id=?')
        .run('2000-01',claim.reservation_id);
      if (!hasBudget) f.sqlite.prepare('UPDATE modal_compute_budget_policy SET monthly_limit_microusd=110000').run();
      const renewed=await claimOwnerKaggleCheckpointExport(f.env,f.owner,f.runId);
      assert.equal(renewed.state,hasBudget ? 'claimed' : 'blocked');
      assert.equal(f.sqlite.prepare('SELECT period_key FROM modal_compute_budget_reservations WHERE run_id=?')
        .get(claim.reservation_id).period_key,hasBudget ? new Date().toISOString().slice(0,7) : '2000-01');
      assert.equal(await beginOwnerKaggleCheckpointExport(f.env,f.owner,f.runId,claim.binding_sha256),hasBudget);
    } finally {f.sqlite.close();}
  }
});

test('partial checkpoint cache stays closed before lifecycle controls even when flags are enabled', async () => {
  const f=await setup(), objects=new Map();
  const bucket={async put(key,bytes,options){objects.set(key,{bytes:Uint8Array.from(bytes),customMetadata:options.customMetadata});},
    async get(key){const item=objects.get(key);return item?{size:item.bytes.length,customMetadata:item.customMetadata,
      async arrayBuffer(){return item.bytes.slice().buffer;}}:null;},
    async delete(keys){for(const key of Array.isArray(keys)?keys:[keys])objects.delete(key);}};
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql',import.meta.url),'utf8'));
    const bytes=Uint8Array.from({length:100000},(_,i)=>i%251), hash=await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    const env={DB:f.db,BUCKET:bucket,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true',
      OWNER_KAGGLE_PARTIAL_CHECKPOINT_READ_ENABLED:'true',OWNER_KAGGLE_PARTIAL_CACHE_ENABLED:'true',
      KAGGLE_CACHE_MAX_BYTES:String(bytes.length),KAGGLE_CACHE_FETCH_DAILY_PAGES:'2'};
    let calls=0;
    const services={env,owner:f.owner,isConfigured:()=>true,delegate:async (_env,owner,tool,args)=>{
      calls++; assert.equal(owner,f.owner);assert.equal(tool,'training_checkpoint');assert.equal(args.kaggle_page,true);
      assert.equal(args.kaggle_receipt.descriptor.sha256,hash);
      const {offset,max_bytes:max}=args, data=bytes.subarray(offset,offset+max);
      return {state:'succeeded',kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),
        private:true,binding_verified:true,chunk:{offset,next_offset:offset+data.length,eof:offset+data.length===bytes.length,
          size_bytes:bytes.length,sha256:hash,integrity:'unverified_until_full_file_sha256_matches',data:Buffer.from(data).toString('base64')}};
    }};
    await assert.rejects(handleTrainingTool('training_checkpoint',{run_id:f.runId,offset:0,max_bytes:16},services),
      /CACHE_LIFECYCLE_NOT_READY/);
    assert.equal(calls,0); assert.equal(objects.size,0);
    await assert.rejects(handleTrainingTool('training_checkpoint',{run_id:f.runId,offset:0,max_bytes:16},
      {...services,owner:'other'}),/RUN_NOT_FOUND/);
    assert.equal(calls,0);
  } finally {f.sqlite.close();}
});

test('cache reservation resolves its descriptor from the saved owner result and server configuration', async () => {
  const f = await setup();
  const originalNow = Date.now;
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT)`);
    Date.now = () => 200000;
    const env = { DB: f.db, KAGGLE_CACHE_MAX_BYTES: '1000' };
    assert.deepEqual(Object.keys(cacheReservationModule), ['reserveVerifiedKaggleCache']);
    const row = await reserveVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint');
    assert.equal(row.artifact_sha256, f.checkpoint.sha256);
    assert.equal(row.reserved_bytes, f.checkpoint.size_bytes);
    assert.equal(row.created_at, 200);
    await assert.rejects(reserveVerifiedKaggleCache(env, 'other', f.runId, 'checkpoint'), /RUN_NOT_FOUND/);
    await assert.rejects(reserveVerifiedKaggleCache({ ...env, KAGGLE_CACHE_MAX_BYTES: '0' }, f.owner, f.runId, 'checkpoint'),
      /CACHE_RESERVATION_INVALID/);
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('competing cache reservations respect workspace capacity and expired reservations keep their space', async () => {
  const f = await setup();
  const originalNow = Date.now;
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT)`);
    Date.now = () => 200000;
    const env = { DB: f.db, KAGGLE_CACHE_MAX_BYTES: '6' };
    const outcomes = await Promise.allSettled([
      reserveVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint'),
      reserveVerifiedKaggleCache(env, f.owner, f.runId, f.artifact.artifact_id),
    ]);
    assert.equal(outcomes.filter((item) => item.status === 'fulfilled').length, 1);
    const rows = f.sqlite.prepare('SELECT * FROM cache_reservations').all();
    assert.equal(rows.length, 1);
    assert.ok(rows[0].reserved_bytes <= 6);
    Date.now = () => (200 + 86400) * 1000;
    const sameSelection = rows[0].artifact_sha256 === f.checkpoint.sha256 ? 'checkpoint' : f.artifact.artifact_id;
    const otherSelection = sameSelection === 'checkpoint' ? f.artifact.artifact_id : 'checkpoint';
    await assert.rejects(reserveVerifiedKaggleCache(env, f.owner, f.runId, sameSelection), /CACHE_RESERVATION_EXPIRED/);
    await assert.rejects(reserveVerifiedKaggleCache(env, f.owner, f.runId, otherSelection), /CACHE_CAPACITY_UNAVAILABLE/);
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('an existing cache reservation cannot be reused after cleanup evidence changes', async () => {
  const f = await setup();
  const originalNow = Date.now;
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT)`);
    Date.now = () => 200000;
    const env = { DB: f.db, KAGGLE_CACHE_MAX_BYTES: '1000' };
    await reserveVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint');
    f.sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    await assert.rejects(reserveVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint'), /RESULT_NOT_READY/);
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('partial checkpoint cache verifies bytes against reported digest and can clean after observation changes', async () => {
  const f=await setup(), originalNow=Date.now, restoreDigest=installTestDigestStream(), objects=new Map();
  const bucket={async put(key,bytes,options){objects.set(key,{bytes:Uint8Array.from(bytes),customMetadata:options.customMetadata});},
    async get(key){const item=objects.get(key);return item?{size:item.bytes.length,customMetadata:item.customMetadata,
      async arrayBuffer(){return item.bytes.slice().buffer;}}:null;},
    async delete(keys){for(const key of Array.isArray(keys)?keys:[keys]) objects.delete(key);}};
  try {
    f.sqlite.exec('PRAGMA foreign_keys=ON');
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql', import.meta.url), 'utf8'));
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM training_plans WHERE id=?').get(f.runId).n,1);
    assert.throws(()=>f.sqlite.prepare("INSERT INTO cache_verification_budget VALUES('invalid',0,1)").run());
    const bytes=Uint8Array.from([1,2,3]), hash=await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    Date.now=()=>200000;
    const env={DB:f.db,BUCKET:bucket,KAGGLE_CACHE_MAX_BYTES:'3',KAGGLE_CACHE_VERIFY_MAX_PAGES:'10',KAGGLE_CACHE_VERIFY_DAILY_PAGES:'10',KAGGLE_CACHE_FETCH_DAILY_PAGES:'10'};
    const opts={partial:true};
    await assert.rejects(reserveVerifiedKaggleCache(env,'other',f.runId,'checkpoint',opts),/RUN_NOT_FOUND/);
    await assert.rejects(reserveVerifiedKaggleCache(env,f.owner,f.runId,'checkpoint',
      {partial:true,expectedBinding:'0'.repeat(64)}),/CACHE_VERIFICATION_STALE/);
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM cache_reservations').get().n,0);
    const reservation=await reserveVerifiedKaggleCache(env,f.owner,f.runId,'checkpoint',opts);
    await assert.rejects(cachePartialKaggleCheckpointPage(env,'other',f.runId,0,async()=>assert.fail()),/RUN_NOT_FOUND/);
    const cached = await cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,async (receipt,{offset,max_bytes,kaggle_page})=>{
      assert.equal(receipt.integrity,undefined); assert.equal(offset,0); assert.equal(max_bytes,3); assert.equal(kaggle_page,true);
      return {state:'succeeded',kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),
        private:true,binding_verified:true,chunk:{offset:0,next_offset:3,eof:true,size_bytes:3,sha256:hash,
          integrity:'unverified_until_full_file_sha256_matches',data:btoa(String.fromCharCode(...bytes))}};
    });
    assert.equal(cached.binding,reservation.binding);
    assert.deepEqual(cached.bytes,bytes);
    await cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,async()=>assert.fail('cached page must not refetch'));
    assert.equal(f.sqlite.prepare("SELECT used_pages FROM cache_verification_budget WHERE scope='provider_fetch'").get().used_pages,1);
    assert.deepEqual(await verifyCachedKaggleArtifact(env,f.owner,f.runId,'checkpoint',opts),
      {state:'matches_provider_report',sha256:hash,size_bytes:3});
    assert.equal(f.sqlite.prepare('SELECT provider_result_json,cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).provider_result_json,null);
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?').run(JSON.stringify({state:'uncertain',observed_at:201}),f.runId);
    await assert.rejects(verifyCachedKaggleArtifact(env,f.owner,f.runId,'checkpoint',opts),/RESULT_NOT_READY/);
    assert.equal((await cleanupOwnedKaggleCacheBinding(env,'other',f.runId,reservation.binding)).state,'unknown');
    assert.equal((await cleanupOwnedKaggleCacheBinding(env,f.owner,f.runId,reservation.binding)).state,'cleaned');
    assert.equal(objects.size,0);
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:202,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:'b'.repeat(64),
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    await cacheVerifiedKagglePage(env,f.owner,f.runId,'checkpoint',0,async()=>bytes,opts);
    assert.deepEqual(await verifyCachedKaggleArtifact(env,f.owner,f.runId,'checkpoint',opts),
      {state:'checksum_mismatch',cleanup:'cleaned'});
    assert.equal(objects.size,0);
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:203,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    await cacheVerifiedKagglePage(env,f.owner,f.runId,'checkpoint',0,async()=>bytes,opts);
    const originalGet=bucket.get.bind(bucket); let changed=false;
    bucket.get=async (key)=>{const result=await originalGet(key);if (!changed && result) {
      changed=true;f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
        .run(JSON.stringify({state:'uncertain',observed_at:204}),f.runId);
    } return result;};
    await assert.rejects(verifyCachedKaggleArtifact(env,f.owner,f.runId,'checkpoint',opts),
      error=>error.message==='CACHE_VERIFICATION_STALE' && error.cleanup==='cleaned' && /^[a-f0-9]{64}$/.test(error.binding));
    assert.equal(objects.size,0);
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:205,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    await assert.rejects(cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,async()=>({state:'succeeded',
      kernel_id:'wrong',version:1,runner_sha256:'2'.repeat(64),private:true,binding_verified:true})),
      error=>error.message==='PROVIDER_RESULT_INVALID' && /^[a-f0-9]{64}$/.test(error.binding));
    assert.equal(f.sqlite.prepare("SELECT used_pages FROM cache_verification_budget WHERE scope='provider_fetch'").get().used_pages,2);
    assert.equal(f.sqlite.prepare("SELECT COUNT(*) AS n FROM cache_page_writers WHERE state='writing'").get().n,0);
    assert.equal(objects.size,0);
    f.sqlite.prepare("UPDATE cache_verification_budget SET used_pages=10 WHERE scope='provider_fetch'").run();
    await assert.rejects(cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,async()=>assert.fail()),/CACHE_FETCH_BUDGET_EXCEEDED/);
    assert.equal(f.sqlite.prepare("SELECT COUNT(*) AS n FROM cache_page_writers WHERE state='writing'").get().n,0);
    assert.equal((await cleanupOwnedKaggleCacheBinding(env,f.owner,f.runId,reservation.binding)).state,'cleaned');
  } finally {Date.now=originalNow;restoreDigest();f.sqlite.close();}
});

test('partial checkpoint transport assembles and verifies multiple bounded provider pages', async () => {
  const f=await setup(), originalNow=Date.now, restoreDigest=installTestDigestStream(), objects=new Map();
  const bucket={async put(key,bytes,options){objects.set(key,{bytes:Uint8Array.from(bytes),customMetadata:options.customMetadata});},
    async get(key){const item=objects.get(key);return item?{size:item.bytes.length,customMetadata:item.customMetadata,
      async arrayBuffer(){return item.bytes.slice().buffer;}}:null;},
    async delete(keys){for(const key of Array.isArray(keys)?keys:[keys]) objects.delete(key);}};
  try {
    f.sqlite.exec('PRAGMA foreign_keys=ON');
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql', import.meta.url), 'utf8'));
    const bytes=Uint8Array.from({length:KAGGLE_ARTIFACT_PAGE_BYTES+19},(_,i)=>i%251), hash=await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    Date.now=()=>200000;
    const env={DB:f.db,BUCKET:bucket,KAGGLE_CACHE_MAX_BYTES:String(bytes.length),KAGGLE_CACHE_FETCH_DAILY_PAGES:'3',
      KAGGLE_CACHE_VERIFY_MAX_PAGES:'2',KAGGLE_CACHE_VERIFY_DAILY_PAGES:'2'};
    let calls=0;
    const delegate=async (receipt,{offset,max_bytes,kaggle_page})=>{
      calls++;assert.equal(kaggle_page,true);assert.equal(receipt.descriptor.sha256,hash);
      const data=bytes.subarray(offset,offset+max_bytes);
      return {state:'succeeded',kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),
        private:true,binding_verified:true,chunk:{offset,next_offset:offset+data.length,eof:offset+data.length===bytes.length,
          size_bytes:bytes.length,sha256:hash,integrity:'unverified_until_full_file_sha256_matches',
          data:Buffer.from(data).toString('base64')}};
    };
    const first=await cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,delegate);
    const second=await cachePartialKaggleCheckpointPage(env,f.owner,f.runId,1,delegate);
    assert.equal(first.bytes.length,KAGGLE_ARTIFACT_PAGE_BYTES);assert.equal(second.bytes.length,19);
    await cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,delegate);
    assert.equal(calls,3);
    assert.deepEqual(await verifyCachedKaggleArtifact(env,f.owner,f.runId,'checkpoint',{partial:true}),
      {state:'matches_provider_report',sha256:hash,size_bytes:bytes.length});
    assert.equal((await cleanupOwnedKaggleCacheBinding(env,f.owner,f.runId,first.binding)).state,'cleaned');
    assert.equal(objects.size,0);
  } finally {Date.now=originalNow;restoreDigest();f.sqlite.close();}
});

test('a failed second provider page consumes both fetch allowances without caching partial bytes', async () => {
  const f=await setup(), originalNow=Date.now, objects=new Map();
  const bucket={async put(key,bytes,options){objects.set(key,{bytes,customMetadata:options.customMetadata});},
    async get(key){return objects.get(key) ?? null;}, async delete() {}};
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql', import.meta.url),'utf8'));
    const bytes=new Uint8Array(KAGGLE_ARTIFACT_PAGE_BYTES), hash=await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:bytes.length,checkpoint_reported_sha256:hash,
        partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT'}),f.runId);
    Date.now=()=>200000;
    const env={DB:f.db,BUCKET:bucket,KAGGLE_CACHE_MAX_BYTES:String(bytes.length),KAGGLE_CACHE_FETCH_DAILY_PAGES:'2'};
    let calls=0;
    const delegate=async (_receipt,{offset,max_bytes})=>{
      calls++;
      if (calls===2) throw Error('response lost');
      const part=bytes.subarray(offset,offset+max_bytes);
      return {state:'succeeded',kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),
        private:true,binding_verified:true,chunk:{offset,next_offset:offset+part.length,eof:false,size_bytes:bytes.length,
          sha256:hash,integrity:'unverified_until_full_file_sha256_matches',data:Buffer.from(part).toString('base64')}};
    };
    await assert.rejects(cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,delegate),/PROVIDER_READBACK_UNAVAILABLE/);
    assert.equal(calls,2); assert.equal(objects.size,0);
    assert.equal(f.sqlite.prepare("SELECT used_pages FROM cache_verification_budget WHERE scope='provider_fetch'").get().used_pages,2);
    await assert.rejects(cachePartialKaggleCheckpointPage(env,f.owner,f.runId,0,delegate),/CACHE_FETCH_BUDGET_EXCEEDED/);
    assert.equal(calls,2);
  } finally {Date.now=originalNow;f.sqlite.close();}
});

test('cleanup fences new writers and retains capacity until an in-flight write is finished and removed', async () => {
  const f = await setup(), originalNow = Date.now;
  const objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3' };
    let unblock, started;
    const gate = new Promise((resolve) => { unblock = resolve; });
    const seen = new Promise((resolve) => { started = resolve; });
    const writing = cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => {
      started(); await gate; return Uint8Array.from([1, 2, 3]);
    });
    await seen;
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'writers_pending');
    await assert.rejects(cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0,
      async () => assert.fail('must not start another read')), /CACHE_CAPACITY_UNAVAILABLE/);
    assert.equal(f.sqlite.prepare('SELECT SUM(reserved_bytes) AS n FROM cache_reservations').get().n, 3);
    unblock(); await writing;
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'cleaned');
    assert.equal(objects.size, 0);
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM cache_reservations').get().n, 0);
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('a delayed cleanup cannot delete a newly created cache generation', async () => {
  const f = await setup(), originalNow = Date.now, objects = new Map();
  let releaseDelete, firstDelete, deletes = 0;
  const gate = new Promise((resolve) => { releaseDelete = resolve; });
  const seen = new Promise((resolve) => { firstDelete = resolve; });
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { if (++deletes === 1) { firstDelete(); await gate; }
      for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3' };
    const fetch = async () => Uint8Array.from([1, 2, 3]);
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, fetch);
    const delayed = cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint');
    await seen;
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'cleaned');
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, fetch);
    releaseDelete(); await delayed;
    assert.equal(objects.size, 1);
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM cache_reservations').get().n, 1);
  } finally { releaseDelete?.(); Date.now = originalNow; f.sqlite.close(); }
});

test('unconfirmed storage deletion never releases reserved capacity', async () => {
  const f = await setup(), originalNow = Date.now, objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; }, async delete() {} };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => Uint8Array.from([1, 2, 3]));
    await assert.rejects(cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint'), /CACHE_DELETE_UNCONFIRMED/);
    assert.deepEqual({ ...f.sqlite.prepare('SELECT state,reserved_bytes FROM cache_reservations').get() },
      { state: 'deleting', reserved_bytes: 3 });
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('large cache cleanup is bounded, resumable, and retains capacity across a failed batch', async () => {
  const f = await setup(), objects = new Set(), binding = 'b'.repeat(64), generation = 'c'.repeat(32);
  let failDelete = false, reads = 0;
  const bucket = {
    async delete(keys) { if (failDelete) throw new Error('storage unavailable'); for (const key of keys) objects.delete(key); },
    async get(key) { reads++; return objects.has(key) ? {} : null; },
  };
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql', import.meta.url), 'utf8'));
    f.sqlite.prepare('INSERT INTO cache_reservations VALUES(?,?,?,?,?,?,?,?,?,?)')
      .run(binding, f.owner, f.runId, f.fingerprint, 'd'.repeat(64), 100, 1, 1000, 'active', generation);
    for (let page = 0; page < 65; page++) {
      f.sqlite.prepare('INSERT INTO cache_page_writers VALUES(?,?,?,?,?)')
        .run(binding, generation, page, 'e'.repeat(32), 'written');
      objects.add(`kaggle-cache/${f.runId}/${binding}/${generation}/${page}`);
    }
    const env = { DB: f.db, BUCKET: bucket };
    assert.equal((await cleanupOwnedKaggleCacheBinding(env, f.owner, f.runId, binding)).state, 'cleanup_pending');
    assert.equal(reads, 64);
    assert.equal(objects.size, 1);
    assert.equal(f.sqlite.prepare('SELECT reserved_bytes FROM cache_reservations').get().reserved_bytes, 100);
    failDelete = true;
    await assert.rejects(cleanupOwnedKaggleCacheBinding(env, f.owner, f.runId, binding), /storage unavailable/);
    assert.equal(f.sqlite.prepare('SELECT reserved_bytes FROM cache_reservations').get().reserved_bytes, 100);
    failDelete = false;
    assert.equal((await cleanupOwnedKaggleCacheBinding(env, f.owner, f.runId, binding)).state, 'cleaned');
    assert.equal(objects.size, 0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM cache_reservations').get().n, 0);
  } finally { f.sqlite.close(); }
});

test('expiry sweep skips active writers and preserves unexpired reservations', async () => {
  const f = await setup(), objects = new Set(), generation = 'c'.repeat(32);
  const bucket = { async delete(keys) { for (const key of keys) objects.delete(key); }, async get(key) { return objects.has(key) ? {} : null; } };
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql', import.meta.url), 'utf8'));
    const insert = f.sqlite.prepare('INSERT INTO cache_reservations VALUES(?,?,?,?,?,?,?,?,?,?)');
    const blocked = 'a'.repeat(64), expired = 'b'.repeat(64), fresh = 'c'.repeat(64);
    for (const [binding, expiry] of [[blocked, 10], [expired, 20], [fresh, 200]])
      insert.run(binding, f.owner, f.runId, f.fingerprint, 'd'.repeat(64), 100, 1, expiry, 'active', generation);
    f.sqlite.prepare('INSERT INTO cache_page_writers VALUES(?,?,?,?,?)').run(blocked, generation, 0, 'e'.repeat(32), 'writing');
    for (let page = 0; page < 65; page++) {
      f.sqlite.prepare('INSERT INTO cache_page_writers VALUES(?,?,?,?,?)').run(expired, generation, page, 'e'.repeat(32), 'written');
      objects.add(`kaggle-cache/${f.runId}/${expired}/${generation}/${page}`);
    }
    const env = { DB: f.db, BUCKET: bucket };
    assert.equal((await sweepExpiredKaggleCache(env, 100)).state, 'cleanup_pending');
    assert.equal(objects.size, 1);
    assert.equal((await sweepExpiredKaggleCache(env, 100)).state, 'cleaned');
    assert.equal(objects.size, 0);
    assert.equal((await sweepExpiredKaggleCache(env, 100)).state, 'writers_pending');
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM cache_reservations').get().n, 2);
  } finally { f.sqlite.close(); }
});

test('owner-requested expiry sweep never deletes another owner cache', async () => {
  const f=await setup(), objects=new Set(), generation='c'.repeat(32);
  const bucket={async delete(keys){for(const key of keys)objects.delete(key);},async get(key){return objects.has(key)?{}:null;}};
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql',import.meta.url),'utf8'));
    const insert=f.sqlite.prepare('INSERT INTO cache_reservations VALUES(?,?,?,?,?,?,?,?,?,?)');
    const own='a'.repeat(64), other='b'.repeat(64);
    for(const [binding,owner] of [[own,f.owner],[other,'another-owner']]) {
      insert.run(binding,owner,f.runId,f.fingerprint,'d'.repeat(64),100,1,10,'active',generation);
      f.sqlite.prepare('INSERT INTO cache_page_writers VALUES(?,?,?,?,?)').run(binding,generation,0,'e'.repeat(32),'written');
      objects.add(`kaggle-cache/${f.runId}/${binding}/${generation}/0`);
    }
    assert.equal((await sweepExpiredKaggleCache({DB:f.db,BUCKET:bucket},100,{owner:f.owner})).state,'cleaned');
    assert.equal(objects.size,1);
    assert.equal(f.sqlite.prepare('SELECT owner_id FROM cache_reservations').get().owner_id,'another-owner');
    f.sqlite.prepare("UPDATE cache_page_writers SET state='writing' WHERE binding=?").run(other);
    assert.equal((await sweepExpiredKaggleCache({DB:f.db,BUCKET:bucket},100,{owner:f.owner})).state,'idle');
    assert.equal((await sweepExpiredKaggleCache({DB:f.db,BUCKET:bucket},100)).state,'writers_pending');
    await assert.rejects(sweepExpiredKaggleCache({DB:f.db,BUCKET:bucket},100,{owner:''}),/CACHE_INVALID/);
  } finally {f.sqlite.close();}
});

test('existing reconciliation can clean one expired owner cache only when configured', async () => {
  const f=await setup(), binding='a'.repeat(64), generation='c'.repeat(32), objects=new Set();
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql',import.meta.url),'utf8'));
    f.sqlite.prepare('INSERT INTO cache_reservations VALUES(?,?,?,?,?,?,?,?,?,?)')
      .run(binding,f.owner,f.runId,f.fingerprint,'d'.repeat(64),100,1,2,'active',generation);
    f.sqlite.prepare('INSERT INTO cache_page_writers VALUES(?,?,?,?,?)').run(binding,generation,0,'e'.repeat(32),'written');
    objects.add(`kaggle-cache/${f.runId}/${binding}/${generation}/0`);
    const db={batch:(...args)=>f.db.batch(...args),prepare(sql){
      if (sql.includes('FROM gateway_delegated_plans') || sql.includes('FROM runs r JOIN plans'))
        return {bind(){return {async first(){return null;}}}};
      return f.db.prepare(sql);
    }};
    const env={DB:db,BUCKET:{async delete(keys){for(const key of keys)objects.delete(key);},
      async get(key){return objects.has(key)?{}:null;}}};
    const call=()=>dispatchMcpTool('experiment_reconcile',{},null,env,null,{owner_id:f.owner},{});
    assert.equal((await call()).machine_state.expired_cache_cleanup,undefined);
    assert.equal(objects.size,1);
    env.OWNER_KAGGLE_PARTIAL_CACHE_ENABLED='true';
    assert.equal((await call()).machine_state.expired_cache_cleanup,'cleaned');
    assert.equal(objects.size,0);
    f.sqlite.prepare('INSERT INTO cache_reservations VALUES(?,?,?,?,?,?,?,?,?,?)')
      .run(binding,f.owner,f.runId,f.fingerprint,'d'.repeat(64),100,1,2,'active',generation);
    f.sqlite.prepare('INSERT INTO cache_page_writers VALUES(?,?,?,?,?)').run(binding,generation,0,'e'.repeat(32),'written');
    env.BUCKET.delete=async()=>{throw Error('storage detail must stay private');};
    const failed=await call();
    assert.equal(failed.machine_state.expired_cache_cleanup,'unknown');
    assert.match(failed.human_summary,/削除は未確認/);
    assert.equal(f.sqlite.prepare('SELECT state FROM cache_reservations').get().state,'deleting');
  } finally {f.sqlite.close();}
});

test('an expiry sweep delayed after selection never deletes a replacement generation', async () => {
  const f = await setup(), binding = 'b'.repeat(64), oldGeneration = 'c'.repeat(32), newGeneration = 'd'.repeat(32);
  let release, selected;
  const gate = new Promise((resolve) => { release = resolve; });
  const seen = new Promise((resolve) => { selected = resolve; });
  const db = { batch: (...args) => f.db.batch(...args), prepare(sql) {
    const statement = f.db.prepare(sql);
    return { bind(...args) { const bound = statement.bind(...args);
      if (!sql.includes("UPDATE cache_reservations SET state='deleting'")) return bound;
      return { ...bound, async run() { selected(); await gate; return bound.run(); } };
    } };
  } };
  let deleted = false;
  try {
    f.sqlite.exec(readFileSync(new URL('../drizzle/0058_owner_kaggle_checkpoint_cache.sql', import.meta.url), 'utf8'));
    const insert = f.sqlite.prepare('INSERT INTO cache_reservations VALUES(?,?,?,?,?,?,?,?,?,?)');
    insert.run(binding, f.owner, f.runId, f.fingerprint, 'e'.repeat(64), 100, 1, 50, 'active', oldGeneration);
    const env = { DB: db, BUCKET: { async delete() { deleted = true; }, async get() { return null; } } };
    const delayed = sweepExpiredKaggleCache(env, 100);
    await seen;
    f.sqlite.prepare('DELETE FROM cache_reservations WHERE binding=?').run(binding);
    insert.run(binding, f.owner, f.runId, f.fingerprint, 'e'.repeat(64), 100, 101, 200, 'active', newGeneration);
    release();
    assert.equal((await delayed).state, 'unknown');
    assert.equal(deleted, false);
    assert.equal(f.sqlite.prepare('SELECT generation FROM cache_reservations WHERE binding=?').get(binding).generation, newGeneration);
  } finally { f.sqlite.close(); }
});

test('a missing reservation does not claim that storage cleanup was confirmed', async () => {
  const f = await setup(), originalNow = Date.now;
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: { async get() { return null; }, async delete() {} } };
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'unknown');
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('cleanup delayed before its state transition cannot target a later generation', async () => {
  const f = await setup(), originalNow = Date.now, objects = new Map();
  let releaseUpdate, sawUpdate, paused = false;
  const gate = new Promise((resolve) => { releaseUpdate = resolve; });
  const seen = new Promise((resolve) => { sawUpdate = resolve; });
  const db = { batch: (...args) => f.db.batch(...args), prepare(sql) {
    const statement = f.db.prepare(sql);
    return { bind(...args) { const bound = statement.bind(...args);
      if (!sql.includes("UPDATE cache_reservations SET state='deleting'") || paused) return bound;
      paused = true;
      return { ...bound, async run() { sawUpdate(); await gate; return bound.run(); } };
    } };
  } };
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3' };
    const fetch = async () => Uint8Array.from([1, 2, 3]);
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, fetch);
    const delayed = cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint');
    await seen;
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'cleaned');
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, fetch);
    releaseUpdate(); await delayed;
    assert.equal(objects.size, 1);
    assert.equal(f.sqlite.prepare('SELECT state FROM cache_reservations').get().state, 'active');
  } finally { releaseUpdate?.(); Date.now = originalNow; f.sqlite.close(); }
});

test('an uncertain page write never frees capacity or retries the provider automatically', async () => {
  const f = await setup(), originalNow = Date.now;
  const bucket = { async put() { throw new Error('write outcome unknown'); }, async get() { return null; }, async delete() {} };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3' };
    let calls = 0;
    await assert.rejects(cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => {
      calls++; return Uint8Array.from([1, 2, 3]);
    }), /write outcome unknown/);
    await assert.rejects(cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => {
      calls++; return Uint8Array.from([1, 2, 3]);
    }), /CACHE_PAGE_BUSY/);
    assert.equal(calls, 1);
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'writers_pending');
    assert.equal(f.sqlite.prepare('SELECT reserved_bytes FROM cache_reservations').get().reserved_bytes, 3);
  } finally { Date.now = originalNow; f.sqlite.close(); }
});

test('complete cached artifact is verified against the saved whole-file checksum', async () => {
  const f = await setup(), originalNow = Date.now, originalDigestStream = crypto.DigestStream, objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    crypto.DigestStream = class extends WritableStream {
      constructor() {
        const hash = createHash('sha256'); let finish;
        const digest = new Promise((resolve) => { finish = resolve; });
        super({ write(bytes) { hash.update(bytes); }, close() { finish(Uint8Array.from(hash.digest()).buffer); } });
        this.digest = digest;
      }
    };
    const bytes = Uint8Array.from([1, 2, 3]);
    f.checkpoint.sha256 = await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?').run(JSON.stringify(f.result), f.runId);
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '10', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '10' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => bytes);
    const result = await verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint');
    assert.equal(result.state, 'verified');
    assert.equal(result.sha256, f.checkpoint.sha256);
    await assert.rejects(verifyCachedKaggleArtifact(env, 'other', f.runId, 'checkpoint'), /RUN_NOT_FOUND/);
  } finally { crypto.DigestStream = originalDigestStream; Date.now = originalNow; f.sqlite.close(); }
});

test('whole-file checksum mismatch invalidates only that cache and never reports success', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '10', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '10' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => Uint8Array.from([1, 2, 3]));
    assert.deepEqual(await verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'),
      { state: 'checksum_mismatch', cleanup: 'cleaned' });
    assert.equal(objects.size, 0);
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM cache_reservations').get().n, 0);
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('verification cannot certify a generation removed while hashing', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  let blockRead = false, releaseRead, readStarted;
  const gate = new Promise((resolve) => { releaseRead = resolve; });
  const seen = new Promise((resolve) => { readStarted = resolve; });
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); if (value && blockRead) { blockRead = false; readStarted(); await gate; }
      return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
        async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const bytes = Uint8Array.from([1, 2, 3]);
    f.checkpoint.sha256 = await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?').run(JSON.stringify(f.result), f.runId);
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '10', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '10' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => bytes);
    blockRead = true;
    const verifying = verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint');
    await seen;
    assert.equal((await cleanupVerifiedKaggleCache(env, f.owner, f.runId, 'checkpoint')).state, 'cleaned');
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => bytes);
    releaseRead();
    await assert.rejects(verifying, /CACHE_VERIFICATION_STALE/);
    assert.equal(objects.size, 1);
  } finally { releaseRead?.(); restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('multi-page verification hashes exact ordered bytes and honors the server page limit', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  let reads = 0;
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { reads++; const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const bytes = Uint8Array.from({ length: KAGGLE_ARTIFACT_PAGE_BYTES + 13 }, (_, i) => i % 251);
    f.checkpoint.size_bytes = bytes.length; f.checkpoint.sha256 = await sha256Hex(bytes);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=? WHERE id=?').run(JSON.stringify(f.result), f.runId);
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: String(bytes.length), KAGGLE_CACHE_VERIFY_MAX_PAGES: '2', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '3' };
    const fetch = async ({ offset, max_bytes }) => bytes.slice(offset, offset + max_bytes);
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, fetch);
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 1, fetch);
    const result = await verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint');
    assert.equal(result.state, 'verified'); assert.equal(result.sha256, f.checkpoint.sha256);
    reads = 0;
    await assert.rejects(verifyCachedKaggleArtifact({ ...env, KAGGLE_CACHE_VERIFY_MAX_PAGES: '1' },
      f.owner, f.runId, 'checkpoint'), /CACHE_VERIFICATION_LIMIT/);
    assert.equal(reads, 0);
    await assert.rejects(verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'), /CACHE_VERIFICATION_BUDGET_EXCEEDED/);
    assert.equal(reads, 0);
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('verifying an absent cache does not reserve storage', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream();
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: { async get() { return null; } }, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '10', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '10' };
    await assert.rejects(verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'), /CACHE_PAGE_NOT_READY/);
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM cache_reservations').get().n, 0);
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('checksum mismatch with unconfirmed deletion keeps its reservation', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; }, async delete() {} };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '10', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '10' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => Uint8Array.from([1, 2, 3]));
    assert.deepEqual(await verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'),
      { state: 'checksum_mismatch', cleanup: 'unknown' });
    assert.equal(f.sqlite.prepare('SELECT state FROM cache_reservations').get().state, 'deleting');
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('a failed verification retains its daily page budget', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  let failReads = false;
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { if (failReads) throw new Error('storage unavailable'); const value = objects.get(key);
      return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
        async arrayBuffer() { return value.bytes.slice().buffer; } } : null; }, async delete() {} };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '1', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '1' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => Uint8Array.from([1, 2, 3]));
    failReads = true;
    await assert.rejects(verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'), /storage unavailable/);
    failReads = false;
    await assert.rejects(verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'), /CACHE_VERIFICATION_BUDGET_EXCEEDED/);
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('a corrupt cached page invalidates the same generation instead of blocking every later verification', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; },
    async delete(keys) { for (const key of Array.isArray(keys) ? keys : [keys]) objects.delete(key); } };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '1', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '2' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => Uint8Array.from([1, 2, 3]));
    [...objects.values()][0].bytes = Uint8Array.from([9, 2, 3]);
    assert.deepEqual(await verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'),
      { state: 'page_corrupt', cleanup: 'cleaned' });
    assert.equal(objects.size, 0);
    assert.equal(f.sqlite.prepare('SELECT COUNT(*) AS n FROM cache_reservations').get().n, 0);
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('a corrupt page with unconfirmed deletion reports unknown cleanup and retains capacity', async () => {
  const f = await setup(), originalNow = Date.now, restoreDigest = installTestDigestStream(), objects = new Map();
  const bucket = { async put(key, bytes, options) { objects.set(key, { bytes: Uint8Array.from(bytes), customMetadata: options.customMetadata }); },
    async get(key) { const value = objects.get(key); return value ? { size: value.bytes.length, customMetadata: value.customMetadata,
      async arrayBuffer() { return value.bytes.slice().buffer; } } : null; }, async delete() {} };
  try {
    f.sqlite.exec(`CREATE TABLE cache_reservations (binding TEXT PRIMARY KEY, owner_id TEXT, run_id TEXT,
      fingerprint TEXT, artifact_sha256 TEXT, reserved_bytes INTEGER, created_at INTEGER, expires_at INTEGER, state TEXT, generation TEXT);
      CREATE TABLE cache_page_writers (binding TEXT, generation TEXT, page INTEGER, writer_id TEXT, state TEXT, PRIMARY KEY(binding,generation,page));
      CREATE TABLE cache_verification_budget (scope TEXT PRIMARY KEY, window_started_at INTEGER, used_pages INTEGER);`);
    Date.now = () => 200000;
    const env = { DB: f.db, BUCKET: bucket, KAGGLE_CACHE_MAX_BYTES: '3', KAGGLE_CACHE_VERIFY_MAX_PAGES: '1', KAGGLE_CACHE_VERIFY_DAILY_PAGES: '2' };
    await cacheVerifiedKagglePage(env, f.owner, f.runId, 'checkpoint', 0, async () => Uint8Array.from([1, 2, 3]));
    [...objects.values()][0].bytes = Uint8Array.from([9, 2, 3]);
    assert.deepEqual(await verifyCachedKaggleArtifact(env, f.owner, f.runId, 'checkpoint'),
      { state: 'page_corrupt', cleanup: 'unknown' });
    assert.deepEqual({ ...f.sqlite.prepare('SELECT state,reserved_bytes FROM cache_reservations').get() },
      { state: 'deleting', reserved_bytes: 3 });
  } finally { restoreDigest(); Date.now = originalNow; f.sqlite.close(); }
});

test('accepts other safe manifest checkpoint paths under the existing contract', async () => {
  const f = await setup('outputs/checkpoints/latest.pt');
  try {
    const context = await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200);
    assert.deepEqual(context.descriptor, f.checkpoint);
  } finally { f.sqlite.close(); }
});

test('completed output remains readable after cleanup without claiming GPU use', async () => {
  const f = await setup();
  try {
    const result = { ...f.result, state: 'completed_gpu_unverified', gpu_used: null, exit_code: 0 };
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?').run(JSON.stringify(result));
    assert.deepEqual((await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200)).descriptor, f.checkpoint);
    assert.deepEqual((await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, f.artifact.artifact_id, 200)).descriptor, f.artifact);
    const status = await handleTrainingTool('training_status', { run_id: f.runId },
      { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
        delegate: async () => assert.fail('completed run must not be re-submitted or polled') });
    assert.equal(status.machine_state.state, 'completed_gpu_unverified');
    assert.equal(status.machine_state.gpu_used, null);
    assert.equal(status.machine_state.provider_dataset_version, 'unverified');
    assert.equal(status.machine_state.input_integrity, 'runner_checks_before_execution_not_independently_verified');
    assert.match(status.human_summary, /実GPUの使用は確認できていません/);
    assert.ok(status.next_allowed_actions.includes('training_checkpoint'));
    f.sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=NULL').run();
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200), /RESULT_NOT_READY/);
  } finally { f.sqlite.close(); }
});

test('status uses only the exact saved owner and provider version without a second submit', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL').run();
    const receipt = await loadOwnerKaggleStatusContext(f.db, f.owner, f.runId, 200);
    assert.equal(receipt.runner_sha256, '2'.repeat(64));
    await assert.rejects(loadOwnerKaggleStatusContext(f.db, 'other', f.runId, 200), /RUN_NOT_FOUND/);
    let providerState = 'queued', calls = 0;
    const services = { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async (_env, owner, name, args) => {
        calls++;
        assert.equal(owner, f.owner);
        assert.equal(name, 'training_status');
        assert.deepEqual(args.kaggle_status_receipt, receipt);
        return { state: providerState === 'complete' ? 'cleanup_pending' : providerState === 'queued' ? 'staging' : 'running', provider_state: providerState,
          kernel_id: `example/gc-run-${f.runId}`, version: 1, runner_sha256: '2'.repeat(64),
          binding_verified: true, private: true };
      } };
    const queued = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(queued.machine_state.state, 'staging');
    assert.equal(queued.machine_state.provider_state, 'queued');
    assert.match(queued.human_summary,/順番待ち/);
    assert.equal(queued.machine_state.provider_kernel_version,1);
    assert.equal(queued.machine_state.resubmit_allowed,false);
    const phase=await trainingPlanState(services.env,f.owner,f.runId,false,()=>true);
    assert.equal(phase.machine_state.provider_state,'queued');
    assert.equal(phase.machine_state.suggested_poll_seconds,180);
    assert.equal(phase.machine_state.provider_session_state,'queued');
    assert.equal(queued.machine_state.cleanup_state, 'unknown');
    assert.deepEqual(queued.next_allowed_actions, ['training_status']);
    const cancelled = await handleTrainingTool('training_cancel', { run_id: f.runId }, services);
    assert.equal(cancelled.blocking_reason, 'PROVIDER_CANCEL_UNSUPPORTED');
    assert.equal(f.sqlite.prepare('SELECT cancel_requested_at FROM training_plans').get().cancel_requested_at, null);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?')
      .run(JSON.stringify({ state: 'cancelled' }));
    const alreadyCancelled = await handleTrainingTool('training_cancel', { run_id: f.runId },
      { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
        delegate: async () => assert.fail('must not send a provider cancellation') });
    assert.equal(alreadyCancelled.blocking_reason, 'PROVIDER_CANCEL_UNSUPPORTED');
    assert.equal(f.sqlite.prepare('SELECT cancel_requested_at FROM training_plans').get().cancel_requested_at, null);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    providerState = 'complete';
    const completed = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(completed.machine_state.state, 'cleanup_pending');
    assert.equal(completed.machine_state.provider_state, 'complete');
    const snapshot=await trainingPlanState(services.env,f.owner,f.runId,false,()=>true);
    assert.equal(snapshot.machine_state.provider_kernel_version,1);
    assert.equal(snapshot.machine_state.provider_terminal_state,'complete');
    assert.equal(snapshot.machine_state.resource_release_verified,false);
    assert.equal(snapshot.machine_state.cleanup_state,'unknown');
    assert.equal(completed.machine_state.cleanup_state, 'unknown');
    assert.deepEqual(completed.next_allowed_actions, ['training_status']);
    assert.equal(calls, 2);
  } finally { f.sqlite.close(); }
});

test('terminal kernel observations are bound, monotonic and revoked by newer running state', async () => {
  const f=await setup();
  try {
    const record=(owner,value,now)=>recordOwnerKaggleKernelObservation(f.db,owner,f.runId,f.fingerprint,value,now);
    await record('other',{state:'cleanup_pending',provider_state:'complete'},200);
    assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_kaggle_kernel_observations').get().n,0);
    await assert.rejects(record(f.owner,{state:'running',provider_state:'complete'},200),/PROVIDER_RESULT_INVALID/);
    await record(f.owner,{state:'cleanup_pending',provider_state:'complete'},200);
    assert.equal(f.sqlite.prepare('SELECT provider_state FROM owner_kaggle_kernel_observations').get().provider_state,'complete');
    await record(f.owner,{state:'running',provider_state:'running'},201);
    await record(f.owner,{state:'cleanup_pending',provider_state:'complete'},200);
    await record(f.owner,{state:'cleanup_pending',provider_state:'complete'},201);
    const row=f.sqlite.prepare('SELECT provider_state,observed_at FROM owner_kaggle_kernel_observations').get();
    assert.equal(row.provider_state,'running'); assert.equal(row.observed_at,201);
    await record(f.owner,{state:'cleanup_pending',provider_state:'complete'},202);
    await record(f.owner,{state:'running',provider_state:'running'},202);
    assert.equal(f.sqlite.prepare('SELECT provider_state FROM owner_kaggle_kernel_observations').get().provider_state,'running');
  } finally { f.sqlite.close(); }
});

test('status saves a verified terminal kernel observation only with the release flag', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL').run();
    const services={env:{DB:f.db,OWNER_KAGGLE_STOPPED_FENCE_ENABLED:'true'},owner:f.owner,isConfigured:()=>true,
      delegate:async()=>({state:'cleanup_pending',provider_state:'complete',kernel_id:`example/gc-run-${f.runId}`,
        version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true})};
    const result=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.equal(f.sqlite.prepare('SELECT provider_state FROM owner_kaggle_kernel_observations').get().provider_state,'complete');
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
  } finally { f.sqlite.close(); }
});

test('saved version-bound Kaggle output does not consume another status slot or imply resource release',async()=>{
  const f=await setup();
  try {
    const obs={state:'cleanup_pending',kaggle_phase:'complete',observed_at:190};
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify(obs));
    await recordOwnerKaggleKernelObservation(f.db,f.owner,f.runId,f.fingerprint,
      {state:'cleanup_pending',provider_state:'complete'},190);
    const env={DB:f.db,OWNER_KAGGLE_STOPPED_FENCE_ENABLED:'true',OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'};
    let calls=0;
    const services={env,owner:f.owner,isConfigured:()=>true,delegate:async(_env,_owner,tool,args)=>{
      assert.equal(++calls,1);
      assert.equal(args.kaggle_output_receipt.run_id,f.runId);
      return {state:'completed_gpu_unverified',gpu_used:null,exit_code:0,checkpoint:f.checkpoint,
        metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
        artifacts:[f.artifact],output:'ok',output_truncated:false,kernel_id:`example/gc-run-${f.runId}`,
        version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true,kaggle_process_sm_observed:true};
    }};
    for (let i=0;i<3;i++) {
      const x=await handleTrainingTool('training_status',{run_id:f.runId},services);
      assert.equal(x.machine_state.result_source,'saved_kaggle_output');
      assert.equal(x.machine_state.metrics.values.loss,0.5);
      assert.equal(x.machine_state.kaggle_process_sm_observed,true);
      assert.equal(x.machine_state.gpu_used,null);
      assert.equal(x.machine_state.cleanup_state,'unknown');
      assert.equal(x.machine_state.resource_release_verified,false);
      assert.equal(x.machine_state.provider_poll_required,false);
      assert.deepEqual(x.next_allowed_actions,['training_checkpoint','training_artifact']);
    }
    assert.equal(calls,1);
    await recordOwnerKaggleKernelObservation(f.db,f.owner,f.runId,f.fingerprint,
      {state:'running',provider_state:'running'},191);
    const revoked=await trainingPlanState(env,f.owner,f.runId,false,()=>true);
    assert.equal(revoked.machine_state.result_source,undefined);
    assert.ok(revoked.next_allowed_actions.includes('training_status'));
  } finally {f.sqlite.close();}
});

test('terminal status retrieves and saves the same Kaggle output without claiming cleanup', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const calls = [];
    const output = { state:'completed_gpu_unverified', gpu_used:null, exit_code:0, checkpoint:f.checkpoint,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
      artifacts:[f.artifact], output:'ok', output_truncated:false, kernel_id:`example/gc-run-${f.runId}`,
      version:1, runner_sha256:'2'.repeat(64), binding_verified:true, private:true };
    const status = await handleTrainingTool('training_status', { run_id:f.runId }, {
      env:{DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'}, owner:f.owner, isConfigured:()=>true,
      delegate:async (_env, owner, tool, args)=>{ calls.push(tool); assert.equal(owner,f.owner);
        assert.equal(args.kaggle_output_receipt.run_id,f.runId); return output; },
    });
    assert.deepEqual(calls,['training_status']);
    assert.equal(status.machine_state.state,'completed_gpu_unverified');
    assert.equal(status.machine_state.gpu_used,null);
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.equal(status.machine_state.metrics.values.loss,0.5);
    assert.deepEqual(status.next_allowed_actions,['training_checkpoint','training_artifact','training_status']);
    const row=f.sqlite.prepare('SELECT provider_result_json,cleanup_confirmed_at FROM training_plans').get();
    assert.equal(JSON.parse(row.provider_result_json).state,'completed_gpu_unverified');
    assert.equal(row.cleanup_confirmed_at,null);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const chatResult=await dispatchMcpTool('experiment_result',{run_id:f.runId},new Request('https://site.invalid/mcp'),
      {DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'},{},{owner_id:f.owner},{
        trainingAdapterConfigured:()=>true,
        trainingDelegate:async (_env,_owner,tool,args)=>{assert.equal(tool,'training_status');assert.ok(args.kaggle_status_receipt);
          return {state:'cleanup_pending',provider_state:'complete',kernel_id:`example/gc-run-${f.runId}`,
            version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};},
      });
    assert.equal(chatResult.machine_state.state,'completed_gpu_unverified');
    assert.equal(chatResult.machine_state.metrics.values.loss,0.5);
    assert.equal(chatResult.machine_state.cleanup_state,'unknown');
  } finally { f.sqlite.close(); }
});

test('large checkpoint preserves verified metrics without claiming checkpoint, GPU or cleanup', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const partial={state:'cleanup_pending',provider_state:'complete',checkpoint_state:'unverified',
      checkpoint_reported_size_bytes:200_000_000,checkpoint_reported_sha256:'b'.repeat(64),
      partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT',gpu_used:null,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
      kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
    const env={DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'};
    const status=await handleTrainingTool('training_status',{run_id:f.runId},{env,owner:f.owner,isConfigured:()=>true,
      delegate:async()=>partial});
    assert.equal(status.machine_state.state,'cleanup_pending');
    assert.equal(status.machine_state.metrics.values.loss,0.5);
    assert.equal(status.machine_state.checkpoint_state,'unverified');
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.equal(status.machine_state.gpu_used,null);
    assert.ok(!status.next_allowed_actions.includes('training_checkpoint'));
    const saved=await trainingPlanState(env,f.owner,f.runId);
    assert.equal(saved.machine_state.metrics.values.loss,0.5);
    assert.equal(saved.machine_state.checkpoint_state,'unverified');
    assert.equal(saved.machine_state.gpu_usage_evidence,'unverified');
    assert.equal(saved.machine_state.checkpoint_reported_sha256,'b'.repeat(64));
    const candidate = await loadOwnerKagglePartialCheckpointContext(f.db,f.owner,f.runId,Math.floor(Date.now()/1000));
    assert.equal(candidate.integrity,'unverified_provider_report');
    assert.deepEqual(candidate.descriptor,{filename:'checkpoint.pt',size_bytes:200_000_000,sha256:'b'.repeat(64)});
    await assert.rejects(loadOwnerKagglePartialCheckpointContext(f.db,'other',f.runId,Math.floor(Date.now()/1000)),/RUN_NOT_FOUND/);
    assert.equal(await persistTrainingProviderObservation(f.db,f.owner,f.runId,saved.machine_state.plan_fingerprint,
      {state:'cleanup_pending',observed_at:191}),false);
    assert.equal((await trainingPlanState(env,f.owner,f.runId)).machine_state.metrics.values.loss,0.5);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const rechecked=await handleTrainingTool('training_status',{run_id:f.runId},{env,owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,_tool,args)=>{
        assert.ok(args.kaggle_status_receipt);
        assert.equal(args.kaggle_output_receipt,undefined);
        return {state:'cleanup_pending',provider_state:'complete',kernel_id:`example/gc-run-${f.runId}`,
          version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
      }});
    assert.equal(rechecked.machine_state.metrics.values.loss,0.5);
    assert.equal((await trainingPlanState(env,f.owner,f.runId)).machine_state.metrics.values.loss,0.5);
    // A cached result must not spend another provider call even when the
    // rate limiter would allow it. Explicit status remains the refresh path.
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const chat=await dispatchMcpTool('experiment_result',{run_id:f.runId},new Request('https://site.invalid/mcp'),
      env,{}, {owner_id:f.owner},{trainingAdapterConfigured:()=>true,trainingDelegate:async()=>assert.fail('result read must not call provider')});
    assert.equal(chat.status,'pending');
    assert.equal(chat.blocking_reason,'CHECKPOINT_VERIFICATION_PENDING');
    assert.equal(chat.machine_state.metrics.values.loss,0.5);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_status_limits').get().n,0);
    assert.equal(f.sqlite.prepare('SELECT provider_result_json,cleanup_confirmed_at FROM training_plans').get().provider_result_json,null);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('unavailable terminal output retains the known run without submitting again', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const calls=[];
    const status=await handleTrainingTool('training_status',{run_id:f.runId},{
      env:{DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'},owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,tool,args)=>{calls.push(tool);assert.ok(args.kaggle_output_receipt);throw new Error('unavailable');},
    });
    assert.deepEqual(calls,['training_status']);
    assert.equal(status.machine_state.state,'cleanup_pending');
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.equal(status.blocking_reason,'PROVIDER_RESULT_UNAVAILABLE');
    assert.equal(f.sqlite.prepare('SELECT provider_result_json FROM training_plans').get().provider_result_json,null);
  } finally { f.sqlite.close(); }
});

test('legacy partial result without reported digest refreshes only the same bound output', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190,checkpoint_state:'unverified',
        checkpoint_reported_size_bytes:200_000_000,partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT',
        metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}}}));
    const env={DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'};
    await assert.rejects(loadOwnerKagglePartialCheckpointContext(f.db,f.owner,f.runId,Math.floor(Date.now()/1000)),/RESULT_NOT_READY/);
    const response=await handleTrainingTool('training_status',{run_id:f.runId},{env,owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,_tool,args)=>{
        assert.ok(args.kaggle_output_receipt);
        return {state:'cleanup_pending',provider_state:'complete',checkpoint_state:'unverified',
          checkpoint_reported_size_bytes:200_000_000,checkpoint_reported_sha256:'b'.repeat(64),
          partial_result_reason:'CHECKPOINT_EXCEEDS_READ_LIMIT',gpu_used:null,
          metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
          kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
      }});
    assert.equal(response.machine_state.checkpoint_reported_sha256,'b'.repeat(64));
    assert.equal(response.machine_state.checkpoint_state,'unverified');
  } finally {f.sqlite.close();}
});

test('failed terminal result persistence leaves the same run recoverable', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const output={state:'completed_gpu_unverified',gpu_used:null,exit_code:0,checkpoint:f.checkpoint,
      metrics:{filename:'metrics.json',size_bytes:10,sha256:'a'.repeat(64),values:{loss:0.5}},
      artifacts:[f.artifact],output:'ok',output_truncated:false,kernel_id:`example/gc-run-${f.runId}`,
      version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
    let failOnce=true;
    const db={...f.db,prepare(sql){const statement=f.db.prepare(sql);return {bind(...args){const bound=statement.bind(...args);
      if(!sql.includes('provider_result_json=COALESCE') || !failOnce) return bound;
      return {...bound,async run(){failOnce=false;return {meta:{changes:0}};}};
    }};}};
    const services={env:{DB:db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'},owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,tool,args)=>{assert.equal(tool,'training_status');assert.ok(args.kaggle_output_receipt);return output;}};
    await assert.rejects(handleTrainingTool('training_status',{run_id:f.runId},services),/TRAINING_CLEANUP_PERSIST_FAILED/);
    const row=f.sqlite.prepare('SELECT provider_observation_json,provider_result_json FROM training_plans').get();
    assert.equal(JSON.parse(row.provider_observation_json).state,'cleanup_pending');
    assert.equal(row.provider_result_json,null);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const recovered=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(recovered.machine_state.state,'completed_gpu_unverified');
    assert.equal(recovered.machine_state.cleanup_state,'unknown');
  } finally { f.sqlite.close(); }
});

test('a saved Kaggle failure remains a failure while cleanup is rechecked', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'cleanup_pending',observed_at:190}));
    const calls=[];
    const services={env:{DB:f.db,OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'},owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,tool,args)=>{
        calls.push(tool);
        if(args.kaggle_output_receipt) return {state:'failed',gpu_used:null,exit_code:1,checkpoint:null,metrics:null,
          artifacts:[],output:'failed',output_truncated:false,kernel_id:`example/gc-run-${f.runId}`,
          version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
        return {state:'cleanup_pending',provider_state:'error',kernel_id:`example/gc-run-${f.runId}`,
          version:1,runner_sha256:'2'.repeat(64),binding_verified:true,private:true};
      }};
    const first=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(first.machine_state.state,'failed');
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const second=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(second.machine_state.state,'failed');
    assert.equal(second.machine_state.cleanup_state,'unknown');
    assert.deepEqual(calls,['training_status','training_status']);
  } finally { f.sqlite.close(); }
});

test('status fails closed when provider identity is changed or claims are unavailable', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL').run();
    let calls = 0;
    const services = { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => { calls++; return { state: 'running', provider_state: 'running',
        kernel_id: 'other/gc-run-' + f.runId, version: 1, runner_sha256: '2'.repeat(64),
        binding_verified: true, private: true }; } };
    const status = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(status.machine_state.state, 'uncertain');
    assert.equal(status.machine_state.cleanup_state, 'unknown');
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE operation='kaggle_kernel_push'").run();
    const noClaim = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(noClaim.machine_state.state, 'uncertain');
    assert.equal(calls, 1);
  } finally { f.sqlite.close(); }
});

test('a previously persisted Kaggle cancel intent cannot be sent to the Modal adapter', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,cancel_requested_at=12').run();
    const calls = [];
    const status = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async (_env, _owner, tool) => {
        calls.push(tool);
        return { state: 'running', provider_state: 'running', kernel_id: `example/gc-run-${f.runId}`,
          version: 1, runner_sha256: '2'.repeat(64), binding_verified: true, private: true };
      },
    });
    assert.deepEqual(calls, ['training_status']);
    assert.equal(status.machine_state.state, 'running');
    assert.deepEqual(status.next_allowed_actions, ['training_status']);
  } finally { f.sqlite.close(); }
});

test('status calls have a shared cooldown and bounded 24-hour count', async () => {
  const f = await setup();
  try {
    let calls = 0;
    const observe = async () => { calls++; return { state: 'running', provider_state: 'running',
      kernel_id: `example/gc-run-${f.runId}`, version: 1, runner_sha256: '2'.repeat(64),
      binding_verified: true, private: true }; };
    assert.equal((await readOwnerKaggleStatus(f.db, f.owner, f.runId, 100, observe)).state, 'running');
    await assert.rejects(readOwnerKaggleStatus(f.db, f.owner, f.runId, 104, observe), /PROVIDER_STATUS_RATE_LIMITED/);
    assert.equal((await readOwnerKaggleStatus(f.db, f.owner, f.runId, 105, observe)).state, 'running');
    f.sqlite.prepare('UPDATE owner_kaggle_status_limits SET call_count=60').run();
    await assert.rejects(readOwnerKaggleStatus(f.db, f.owner, f.runId, 120, observe), /PROVIDER_STATUS_RATE_LIMITED/);
    assert.equal((await readOwnerKaggleStatus(f.db, f.owner, f.runId, 86500, observe)).state, 'running');
    assert.equal(calls, 3);
  } finally { f.sqlite.close(); }
});

test('status returns saved state without contacting provider if the guard is missing or exhausted', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({ state: 'running', observed_at: 100 }));
    let calls = 0;
    const services = { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => { calls++; return {}; } };
    f.sqlite.prepare("INSERT INTO owner_kaggle_status_limits VALUES ('workspace',?,?,60)")
      .run(Math.floor(Date.now() / 1000), Math.floor(Date.now() / 1000));
    let status = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(status.machine_state.state, 'running');
    assert.equal(status.machine_state.provider_sync_skipped, 'PROVIDER_STATUS_RATE_LIMITED');
    f.sqlite.exec('DROP TABLE owner_kaggle_status_limits');
    status = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(status.machine_state.provider_sync_skipped, 'PROVIDER_STATUS_BUDGET_UNAVAILABLE');
    assert.equal(calls, 0);
  } finally { f.sqlite.close(); }
});

test('saved unverified GPU output remains unavailable for artifact reads until cleanup', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL').run();
    const result = { state: 'completed_gpu_unverified', execution_kind: 'owner_selected_python', gpu_used: null, exit_code: 0,
      checkpoint: f.checkpoint, artifacts: [f.artifact],
      metrics: { filename: 'metrics.json', size_bytes: 10, sha256: 'a'.repeat(64), values: { loss: 1 } },
      gpu_usage_evidence: 'provider-claim-must-not-override', output: '', output_truncated: false };
    assert.equal(await persistTrainingTerminalResult(f.db, f.owner, f.runId, f.fingerprint,
      { ...result, cleanup: 'unknown' }, 100), true);
    const services = { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => ({ state: 'uncertain' }) };
    const first = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(first.machine_state.state, 'completed_gpu_unverified');
    assert.equal(first.machine_state.gpu_used, null);
    assert.equal(first.machine_state.gpu_usage_evidence, 'unverified');
    assert.equal(first.machine_state.cleanup_state, 'unknown');
    assert.deepEqual(first.next_allowed_actions, ['training_status']);
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200), /RESULT_NOT_READY/);
    assert.equal(await persistTrainingTerminalResult(f.db, f.owner, f.runId, f.fingerprint,
      { ...result, cleanup: 'confirmed' }, 101), true);
    const second = await handleTrainingTool('training_status', { run_id: f.runId }, services);
    assert.equal(second.machine_state.cleanup_state, 'confirmed');
    assert.ok(second.next_allowed_actions.includes('training_checkpoint'));
    assert.deepEqual((await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200)).descriptor, f.checkpoint);
    const stored = JSON.parse(f.sqlite.prepare('SELECT provider_result_json FROM training_plans').get().provider_result_json);
    assert.equal(stored.state, 'completed_gpu_unverified');
    assert.equal(stored.gpu_used, null);
    assert.equal(stored.gpu_usage_evidence, undefined);
  } finally { f.sqlite.close(); }
});

test('HF evaluation can bind a successful owner Kaggle checkpoint without misreporting cleanup', async () => {
  const f=await setup();
  try {
    const result={...f.result,state:'completed_gpu_unverified',gpu_used:null,exit_code:0};
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?,cleanup_confirmed_at=NULL').run(JSON.stringify(result));
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId),/CHECKPOINT_SOURCE_NOT_READY/);
    const bound=await resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId,{allowKaggleEarlyRead:true,now:200});
    assert.equal(bound.cleanup_state,'unknown');
    assert.equal(bound.reference.plan_fingerprint,f.fingerprint);
    assert.equal(bound.reference.sha256,f.checkpoint.sha256);
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,'other',f.runId,{allowKaggleEarlyRead:true,now:200}),/CHECKPOINT_SOURCE_NOT_FOUND/);
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE operation='kaggle_kernel_push'").run();
    await assert.rejects(resolveOwnerEvaluationCheckpoint(f.db,f.owner,f.runId,{allowKaggleEarlyRead:true,now:200}),/CHECKPOINT_SOURCE_NOT_READY/);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('owner can read terminal Kaggle checkpoint with cleanup unknown when readback is enabled', async () => {
  const f = await setup();
  try {
    const result = { ...f.result, state: 'completed_gpu_unverified', gpu_used: null, exit_code: 0 };
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?,cleanup_confirmed_at=NULL')
      .run(JSON.stringify(result));
    const env = { DB: f.db, OWNER_KAGGLE_OUTPUT_READ_ENABLED: 'true' };
    let calls = 0;
    const services = { env, owner:f.owner, isConfigured:()=>true, delegate:async (_env, _owner, name, args) => {
      calls++;
      assert.equal(name, 'training_checkpoint');
      assert.deepEqual(args.kaggle_receipt.descriptor, f.checkpoint);
      return { state:'succeeded', kernel_id:`example/gc-run-${f.runId}`, version:1,
        runner_sha256:'2'.repeat(64), private:true, binding_verified:true,
        chunk:{ offset:0, next_offset:3, eof:true, data:'YWJj', size_bytes:3,
          sha256:f.checkpoint.sha256, integrity:'unverified_until_full_file_sha256_matches' } };
    }};
    const chunk = await handleTrainingTool('training_checkpoint', {run_id:f.runId,offset:0,max_bytes:3}, services);
    assert.equal(chunk.machine_state.data, 'YWJj');
    assert.equal(chunk.machine_state.cleanup_state, 'unknown');
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans').get().cleanup_confirmed_at, null);
    await assert.rejects(handleTrainingTool('training_checkpoint', {run_id:f.runId,offset:0,max_bytes:3}, services),
      /PROVIDER_STATUS_RATE_LIMITED/);
    assert.equal(calls, 1);
    await assert.rejects(handleTrainingTool('training_checkpoint', {run_id:f.runId,offset:0,max_bytes:3},
      {...services,owner:'other'}), /RUN_NOT_FOUND/);
    await assert.rejects(handleTrainingTool('training_checkpoint', {run_id:f.runId,offset:0,max_bytes:3},
      {...services,env:{DB:f.db}}), /RESULT_NOT_READY/);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?').run(JSON.stringify({...result,state:'failed'}));
    await assert.rejects(loadOwnerKaggleChunkContext(f.db,f.owner,f.runId,'checkpoint',200,true), /RESULT_NOT_READY/);
  } finally { f.sqlite.close(); }
});

test('an unavailable adapter cannot erase an already saved unverified terminal result', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?,cleanup_confirmed_at=NULL')
      .run(JSON.stringify({ ...f.result, state: 'completed_gpu_unverified', gpu_used: null, exit_code: 0 }));
    for (const state of ['uncertain', 'not_found']) {
      f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
      const status = await handleTrainingTool('training_status', { run_id: f.runId },
        { env: { DB: f.db }, owner: f.owner, isConfigured: () => true, delegate: async () => ({ state }) });
      assert.equal(status.machine_state.state, 'completed_gpu_unverified');
      assert.equal(status.machine_state.gpu_used, null);
      assert.equal(status.machine_state.cleanup_state, 'unknown');
      assert.equal(status.blocking_reason, 'SUBMISSION_OUTCOME_UNCONFIRMED');
      assert.deepEqual(status.next_allowed_actions, ['training_status']);
    }
    const cancelled = await handleTrainingTool('training_cancel', { run_id: f.runId },
      { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
        delegate: async () => assert.fail('must not send cancel to any provider') });
    assert.equal(cancelled.blocking_reason, 'PROVIDER_CANCEL_UNSUPPORTED');
    assert.equal(f.sqlite.prepare('SELECT cancel_requested_at FROM training_plans').get().cancel_requested_at, null);
  } finally { f.sqlite.close(); }
});

test('refuses unconfirmed cleanup, missing GPU evidence and modified plan', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=NULL').run();
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200), /RESULT_NOT_READY/);
    f.sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=10, provider_result_json=?')
      .run(JSON.stringify({ ...f.result, gpu_used: false }));
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200), /RESULT_NOT_READY/);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?, plan_json=?')
      .run(JSON.stringify(f.result), JSON.stringify({ ...f.plan, commit: '0'.repeat(40) }));
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200), /TRAINING_PLAN_INVALID/);
  } finally { f.sqlite.close(); }
});

test('delegates only the owner-bound saved receipt and validates the returned range', async () => {
  const f = await setup();
  try {
    let called = 0;
    const delegate = async (context, range) => {
      called++;
      assert.deepEqual(context.descriptor, f.checkpoint);
      assert.equal(context.fingerprint, f.fingerprint);
      assert.deepEqual(range, { offset: 0, max_bytes: 3 });
      return { state: 'succeeded', kernel_id: `example/gc-run-${f.runId}`, version: 1,
        runner_sha256: '2'.repeat(64), private: true, binding_verified: true,
        chunk: { offset: 0, next_offset: 3, eof: true, data: 'YWJj', size_bytes: 3,
          sha256: f.checkpoint.sha256, integrity: 'unverified_until_full_file_sha256_matches' } };
    };
    const chunk = await readOwnerKaggleChunk(f.db, f.owner, f.runId, 'checkpoint', 0, 3, 200, delegate);
    assert.equal(chunk.data, 'YWJj');
    await assert.rejects(readOwnerKaggleChunk(f.db, 'other', f.runId, 'checkpoint', 0, 3, 200, delegate), /RUN_NOT_FOUND/);
    assert.equal(called, 1);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    await assert.rejects(readOwnerKaggleChunk(f.db, f.owner, f.runId, 'checkpoint', 0, 3, 200,
      async (...args) => ({ ...await delegate(...args), runner_sha256: '0'.repeat(64) })), /PROVIDER_RESULT_INVALID/);
  } finally { f.sqlite.close(); }
});

test('permits a bound partial checkpoint after cleanup, but no failed-run artifact', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=?')
      .run(JSON.stringify({ ...f.result, state: 'failed', gpu_used: false, failure_code: 'TRAINING_RUNTIME_LIMIT' }));
    assert.deepEqual((await loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, 'checkpoint', 200)).descriptor, f.checkpoint);
    await assert.rejects(loadOwnerKaggleChunkContext(f.db, f.owner, f.runId, f.artifact.artifact_id, 200),
      /ARTIFACT_NOT_AVAILABLE/);
  } finally { f.sqlite.close(); }
});

test('rejects provider data that does not match the saved chunk receipt', async () => {
  const f = await setup();
  try {
    const base = { state: 'succeeded', kernel_id: `example/gc-run-${f.runId}`, version: 1,
      runner_sha256: '2'.repeat(64), private: true, binding_verified: true,
      chunk: { offset: 0, next_offset: 3, eof: true, data: 'YWJj', size_bytes: 3,
        sha256: f.checkpoint.sha256, integrity: 'unverified_until_full_file_sha256_matches' } };
    for (const change of [{ data: 'YWJjAA==' }, { data: 'YWJj=' }, { offset: 1 },
      { sha256: '0'.repeat(64) }, { integrity: 'verified' }, { eof: false }]) {
      f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
      await assert.rejects(readOwnerKaggleChunk(f.db, f.owner, f.runId, 'checkpoint', 0, 3, 200,
        async () => ({ ...base, chunk: { ...base.chunk, ...change } })), /PROVIDER_RESULT_INVALID/);
    }
  } finally { f.sqlite.close(); }
});

test('unified experiment artifact reads the owned Kaggle checkpoint through its saved receipt', async () => {
  const f=await setup();
  try {
    const args={run_id:f.runId,artifact_id:'checkpoint',offset:0,max_bytes:2};
    const services={trainingAdapterConfigured:()=>true,trainingDelegate:async (_env,owner,name,request)=>{
      assert.equal(owner,f.owner);assert.equal(name,'training_checkpoint');
      assert.deepEqual(request.kaggle_receipt.descriptor,f.checkpoint);
      return {state:'succeeded',kernel_id:`example/gc-run-${f.runId}`,version:1,runner_sha256:'2'.repeat(64),
        private:true,binding_verified:true,chunk:{offset:0,next_offset:2,eof:false,data:'YWI=',size_bytes:3,
          sha256:f.checkpoint.sha256,integrity:'unverified_until_full_file_sha256_matches'}};
    }};
    const result=await dispatchMcpTool('experiment_artifact',args,new Request('https://site.invalid/mcp'),
      {DB:f.db},{},{owner_id:f.owner},services);
    assert.equal(result.machine_state.artifact_id,'checkpoint');
    assert.equal(result.machine_state.data,'YWI=');
    assert.equal(result.machine_state.integrity,'unverified_until_full_file_sha256_matches');
    assert.deepEqual(result.next_allowed_actions,['experiment_artifact']);
    await assert.rejects(dispatchMcpTool('experiment_artifact',{...args,artifact_id:'other'},
      new Request('https://site.invalid/mcp'),{DB:f.db},{},{owner_id:f.owner},services),/ARTIFACT_NOT_AVAILABLE/);
  } finally {f.sqlite.close();}
});

test('existing training checkpoint tool delegates only its saved Kaggle receipt', async () => {
  const f = await setup();
  try {
    let calls = 0;
    const services = { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async (_env, owner, name, args) => {
        calls++;
        assert.equal(owner, f.owner);
        assert.equal(name, 'training_checkpoint');
        assert.equal(args.run_id, f.runId);
        assert.deepEqual(args.kaggle_receipt.descriptor, f.checkpoint);
        assert.equal(args.kaggle_receipt.fingerprint, f.fingerprint);
        return { state: 'succeeded', kernel_id: `example/gc-run-${f.runId}`, version: 1,
          runner_sha256: '2'.repeat(64), private: true, binding_verified: true,
          chunk: { offset: 0, next_offset: 3, eof: true, data: 'YWJj', size_bytes: 3,
            sha256: f.checkpoint.sha256, integrity: 'unverified_until_full_file_sha256_matches' } };
      } };
    const result = await handleTrainingTool('training_checkpoint',
      { run_id: f.runId, offset: 0, max_bytes: 3, kaggle_receipt: { owner: 'attacker' } }, services);
    assert.equal(result.machine_state.data, 'YWJj');
    assert.equal(result.machine_state.integrity, 'unverified_until_full_file_sha256_matches');
    assert.equal(calls, 1);
    await assert.rejects(handleTrainingTool('training_checkpoint', { run_id: f.runId, offset: 0, max_bytes: 3 },
      { ...services, owner: 'other' }), /RUN_NOT_FOUND/);
    assert.equal(calls, 1);
  } finally { f.sqlite.close(); }
});

test('existing training artifact tool uses the saved declared artifact, never caller metadata', async () => {
  const f = await setup();
  try {
    const services = { env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async (_env, _owner, name, args) => {
        assert.equal(name, 'training_artifact');
        assert.deepEqual(args.kaggle_receipt.descriptor, f.artifact);
        return { state: 'succeeded', kernel_id: `example/gc-run-${f.runId}`, version: 1,
          runner_sha256: '2'.repeat(64), private: true, binding_verified: true,
          chunk: { offset: 0, next_offset: 4, eof: true, data: 'dGVzdA==', size_bytes: 4,
            sha256: f.artifact.sha256, artifact_id: f.artifact.artifact_id, path: f.artifact.path,
            integrity: 'unverified_until_full_file_sha256_matches' } };
      } };
    const response = await handleTrainingTool('training_artifact', { run_id: f.runId,
      artifact_id: f.artifact.artifact_id, offset: 0, max_bytes: 4,
      kaggle_receipt: { descriptor: { path: 'artifacts/forged.txt' } } }, services);
    assert.equal(response.machine_state.data, 'dGVzdA==');
    assert.equal(response.machine_state.path, f.artifact.path);
  } finally { f.sqlite.close(); }
});

test('status before kernel submission inspects the same owner-bound source stage only', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL, cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const calls = [];
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async (_env, owner, tool, args) => {
        calls.push({ owner, tool, args });
        return { state: 'staging', phase: 'source_ready', stage_binding: {
          commit:f.plan.commit, repository:f.plan.repository, manifest_sha256:f.plan.manifest_sha256,
          lock_sha256:f.plan.lock_sha256, dependencies_lock:f.plan.dependencies_lock,
          entrypoint:f.plan.command[1], runtime_seconds:f.plan.runtime_seconds,
          source_sha256:'f'.repeat(64), wheelhouse_sha256:'1'.repeat(64), runner_sha256:'2'.repeat(64),
          dataset_id:`example/gc-source-${f.runId}`, kernel_id:`example/gc-run-${f.runId}` },
          stage_stop:{sandbox_id:'sb-12345678',commit:f.plan.commit,exit_code:0} };
      },
    });
    assert.equal(result.machine_state.state, 'staging');
    assert.equal(result.machine_state.phase, 'source_ready');
    assert.equal(result.machine_state.cleanup_state, 'unknown');
    assert.equal(calls.length, 1);
    assert.equal(calls[0].owner, f.owner);
    assert.equal(calls[0].tool, 'training_status');
    assert.equal(calls[0].args.run_id, f.runId);
    assert.equal(calls[0].args.plan_fingerprint, f.fingerprint);
    assert.deepEqual(calls[0].args.approved_plan, { ...f.plan, run_id: f.runId });
    assert.equal('kaggle_status_receipt' in calls[0].args, false);
    assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_kaggle_stage_receipts WHERE plan_id=?').get(f.runId).n, 1);
    assert.deepEqual({...f.sqlite.prepare('SELECT sandbox_id,source_commit FROM owner_kaggle_stage_stops WHERE plan_id=?').get(f.runId)},
      {sandbox_id:'sb-12345678',source_commit:f.plan.commit});
    assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_provider_operation_claims WHERE plan_id=?').get(f.runId).n, 0);
    assert.equal('stage_binding' in result.machine_state, false);
    await assert.rejects(handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: 'other', isConfigured: () => true,
      delegate: async () => assert.fail('another owner cannot inspect the stage'),
    }), /RUN_NOT_FOUND/);
  } finally { f.sqlite.close(); }
});

test('stage receipt is owner-bound, immutable and never creates a provider claim', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const binding={commit:f.plan.commit,repository:f.plan.repository,manifest_sha256:f.plan.manifest_sha256,
      lock_sha256:f.plan.lock_sha256,dependencies_lock:f.plan.dependencies_lock,entrypoint:f.plan.command[1],
      runtime_seconds:f.plan.runtime_seconds,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64),
      runner_sha256:'2'.repeat(64),dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`};
    const record=(owner,value)=>recordOwnerKaggleStageReceipt(f.db,owner,f.runId,f.fingerprint,f.plan,value,200);
    await assert.rejects(record('other',binding),/OWNER_PROVIDER_BINDING_INVALID/);
    const first=await record(f.owner,binding);
    assert.deepEqual(await record(f.owner,binding),first);
    await assert.rejects(record(f.owner,{...binding,source_sha256:'5'.repeat(64)}),/OWNER_PROVIDER_BINDING_INVALID/);
    await assert.rejects(record(f.owner,{...binding,commit:'5'.repeat(40)}),/OWNER_PROVIDER_BINDING_INVALID/);
    assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_kaggle_stage_receipts').get().n,1);
    assert.equal(f.sqlite.prepare('SELECT count(*) n FROM owner_provider_operation_claims').get().n,0);
    f.sqlite.prepare('UPDATE training_plans SET cancel_requested_at=201 WHERE id=?').run(f.runId);
    await assert.rejects(record(f.owner,binding),/OWNER_PROVIDER_BINDING_INVALID/);
  } finally { f.sqlite.close(); }
});

test('stage stop evidence is owner-bound, exact and immutable', async () => {
  const f=await setup();
  try {
    const evidence={sandbox_id:'sb-12345678',commit:f.plan.commit,exit_code:0};
    const record=(owner,value)=>recordOwnerKaggleStageStop(f.db,owner,f.runId,f.fingerprint,f.plan,value,200);
    await assert.rejects(record('other',evidence),/STAGE_STOP_INVALID/);
    await assert.rejects(record(f.owner,{...evidence,exit_code:1}),/STAGE_STOP_INVALID/);
    await assert.rejects(record(f.owner,{...evidence,commit:'9'.repeat(40)}),/STAGE_STOP_INVALID/);
    await assert.rejects(record(f.owner,{...evidence,extra:true}),/STAGE_STOP_INVALID/);
    assert.equal(await record(f.owner,evidence),true);
    assert.equal(await record(f.owner,evidence),true);
    await assert.rejects(record(f.owner,{...evidence,sandbox_id:'sb-87654321'}),/STAGE_STOP_INVALID/);
  } finally { f.sqlite.close(); }
});

test('verified stage binds a one-shot dataset claim and status recovers a lost response', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const binding={commit:f.plan.commit,repository:f.plan.repository,manifest_sha256:f.plan.manifest_sha256,
      lock_sha256:f.plan.lock_sha256,dependencies_lock:f.plan.dependencies_lock,entrypoint:f.plan.command[1],
      runtime_seconds:f.plan.runtime_seconds,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64),
      runner_sha256:'2'.repeat(64),dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`};
    const receipt=await recordOwnerKaggleStageReceipt(f.db,f.owner,f.runId,f.fingerprint,f.plan,binding,200);
    const identity={owner:f.owner,runId:f.runId,fingerprint:f.fingerprint,operation:'kaggle_dataset_create',
      datasetId:binding.dataset_id,datasetVersion:null,bindingSha256:receipt.dataset_binding_sha256,now:201};
    const descriptor={resource:binding.dataset_id,source_sha256:binding.source_sha256,wheelhouse_sha256:binding.wheelhouse_sha256};
    let sends=0;
    const send=async()=>{sends++;throw new Error('response lost');};
    assert.deepEqual(await dispatchOwnerProviderOperation(f.db,identity,descriptor,send),{state:'uncertain'});
    assert.deepEqual(await dispatchOwnerProviderOperation(f.db,identity,descriptor,send),{state:'uncertain'});
    assert.equal(sends,1);
    f.sqlite.prepare(`INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256,sandbox_id,stopped_at)
      SELECT plan_id,owner_id,fingerprint,operation,binding_sha256,'sb-Abcdefgh1234',100 FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_dataset_create'`).run(f.runId);
    let reads=0;
    const status=await handleTrainingTool('training_status',{run_id:f.runId}, {env:{DB:f.db},owner:f.owner,
      isConfigured:()=>true,delegate:async (_env, owner, tool, args)=>{
        reads++; assert.equal(tool,'training_status'); assert.equal(owner,f.owner);
        assert.equal(args.kaggle_dataset_receipt.dataset_id,binding.dataset_id);
        assert.equal(args.kaggle_dataset_receipt.source_sha256,binding.source_sha256);
        return {state:'verified',dataset_id:binding.dataset_id,private:true,status:'ready',version:1,
          binding_verified:true,source_sha256:binding.source_sha256,wheelhouse_sha256:binding.wheelhouse_sha256};
      }});
    assert.equal(reads,1); assert.equal(sends,1);
    assert.equal(status.machine_state.phase,'dataset_ready');
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_dataset_create'").get(f.runId).state,'completed');
  } finally {f.sqlite.close();}
});

for (const datasetState of ['completed', 'sending', 'claimed']) test(`status restores ${datasetState} dataset without upload`, async () => {
  const f = await setup();
  try {
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state=?,provider_version=? WHERE plan_id=? AND operation='kaggle_dataset_create'")
      .run(datasetState, datasetState === 'completed' ? 1 : null, f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL, cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => assert.fail('dataset recovery never creates or uploads'),
    });
    assert.equal(result.machine_state.state, datasetState === 'completed' ? 'staging' : 'uncertain');
    assert.equal(result.machine_state.phase, datasetState === 'completed' ? 'dataset_ready' : 'dataset_unconfirmed');
    assert.equal(result.machine_state.cleanup_state, 'unknown');
    assert.match(result.human_summary, datasetState === 'completed' ? /Kaggle.*Dataset.*照合済み/ : /Kaggle.*Dataset.*未確認/);
    assert.doesNotMatch(result.human_summary, /Modal/);
    assert.deepEqual(result.next_allowed_actions, ['training_status']);
    assert.equal(result.machine_state.provider_kernel_version, undefined);
  } finally { f.sqlite.close(); }
});

test('legacy dataset claim without descriptor never falls back to source stage', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET descriptor_json=NULL WHERE plan_id=? AND operation='kaggle_dataset_create'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL, cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => assert.fail('legacy dataset claim must not trigger a stage or send'),
    });
    assert.equal(result.machine_state.state, 'uncertain');
  } finally { f.sqlite.close(); }
});

test('late stage result cannot overwrite a newly claimed dataset', async () => {
  const f = await setup();
  try {
    const dataset = f.sqlite.prepare("SELECT * FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_dataset_create'").get(f.runId);
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => {
        const names = Object.keys(dataset);
        f.sqlite.prepare(`INSERT INTO owner_provider_operation_claims (${names.join(',')}) VALUES (${names.map(() => '?').join(',')})`)
          .run(...names.map((name) => dataset[name]));
        f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
          .run(JSON.stringify({state:'running',observed_at:100}),f.runId);
        return {state:'staging',phase:'source_ready'};
      },
    });
    assert.equal(result.machine_state.state,'running');
  } finally { f.sqlite.close(); }
});

test('dataset recovery cannot overwrite a concurrently claimed kernel', async () => {
  const f = await setup();
  try {
    const kernel = f.sqlite.prepare("SELECT * FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId);
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    let injected = false;
    const db = { prepare(sql) {
      const original = f.db.prepare(sql);
      if (!sql.includes('UPDATE training_plans SET provider_observation_json')) return original;
      return { bind(...params) {
        const bound = original.bind(...params);
        return { ...bound, async run() {
          assert.equal(injected, false);
          injected = true;
          const names = Object.keys(kernel);
          f.sqlite.prepare(`INSERT INTO owner_provider_operation_claims (${names.join(',')}) VALUES (${names.map(() => '?').join(',')})`)
            .run(...names.map((name) => kernel[name]));
          f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
            .run(JSON.stringify({state:'running',observed_at:100}),f.runId);
          return bound.run();
        } };
      } };
    } };
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => assert.fail('dataset recovery must not call provider'),
    });
    assert.equal(injected, true);
    assert.equal(result.machine_state.state, 'running');
    assert.equal(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans WHERE id=?')
      .get(f.runId).provider_observation_json).state, 'running');
  } finally { f.sqlite.close(); }
});

test('uncertain kernel claim never falls back to source-stage status or re-submits', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare(`UPDATE owner_provider_operation_claims SET state='sending', provider_version=NULL
      WHERE plan_id=? AND operation='kaggle_kernel_push'`).run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL, cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => assert.fail('ambiguous kernel cannot use stage or submit route'),
    });
    assert.equal(result.machine_state.state, 'uncertain');
    assert.equal(result.machine_state.cleanup_state, 'unknown');
  } finally { f.sqlite.close(); }
});

for (const fails of [false, true]) test(`late stage ${fails ? 'failure' : 'response'} cannot overwrite a claimed kernel`, async () => {
  const f = await setup();
  try {
    const claim = f.sqlite.prepare(`SELECT * FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_kernel_push'`).get(f.runId);
    const dataset = f.sqlite.prepare(`SELECT * FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_dataset_create'`).get(f.runId);
    f.sqlite.prepare(`DELETE FROM owner_provider_operation_claims
      WHERE plan_id=?`).run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL, cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: f.db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => {
        const datasetNames = Object.keys(dataset);
        f.sqlite.prepare(`INSERT INTO owner_provider_operation_claims (${datasetNames.join(',')})
          VALUES (${datasetNames.map(() => '?').join(',')})`).run(...datasetNames.map((name) => dataset[name]));
        const names = Object.keys(claim);
        f.sqlite.prepare(`INSERT INTO owner_provider_operation_claims (${names.join(',')})
          VALUES (${names.map(() => '?').join(',')})`).run(...names.map((name) => claim[name]));
        f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
          .run(JSON.stringify({ state: 'running', observed_at: 100 }), f.runId);
        if (fails) throw new Error('timeout');
        return { state: 'staging', phase: 'source_ready' };
      },
    });
    assert.equal(result.machine_state.state, 'running');
    assert.equal(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans WHERE id=?')
      .get(f.runId).provider_observation_json).state, 'running');
  } finally { f.sqlite.close(); }
});

test('failed kernel-claim lookup never replaces durable running status', async () => {
  const f = await setup();
  try {
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL, cleanup_confirmed_at=NULL, provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({ state: 'running', observed_at: 100 }), f.runId);
    const db = { prepare(sql) {
      if (sql.includes('SELECT state FROM owner_provider_operation_claims')) throw new Error('temporary D1 failure');
      return f.db.prepare(sql);
    } };
    const result = await handleTrainingTool('training_status', { run_id: f.runId }, {
      env: { DB: db }, owner: f.owner, isConfigured: () => true,
      delegate: async () => assert.fail('lookup failed'),
    });
    assert.equal(result.machine_state.state, 'running');
    assert.equal(result.blocking_reason, 'SUBMISSION_OUTCOME_UNCONFIRMED');
    assert.equal(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans WHERE id=?')
      .get(f.runId).provider_observation_json).state, 'running');
  } finally { f.sqlite.close(); }
});

function enabledKaggleEnv(db) {
  return {DB:db,OWNER_KAGGLE_RELEASE_ENABLED:'true',OWNER_KAGGLE_ADMISSION_ENABLED:'true',
    OWNER_KAGGLE_DATASET_ADMISSION_ENABLED:'true',OWNER_KAGGLE_KERNEL_ADMISSION_ENABLED:'true',
    OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true',OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'100',
    OWNER_TRAINING_QUOTE_EXPIRES_AT:'2000000000'};
}

function installCurrentBudget(f) {
  f.sqlite.exec(`ALTER TABLE modal_compute_budget_reservations ADD COLUMN period_key TEXT;
    CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
    INSERT INTO modal_compute_budget_policy VALUES('workspace',1000000,30000000);`);
  f.sqlite.prepare('UPDATE modal_compute_budget_reservations SET period_key=?').run(utcMonthKey(Math.floor(Date.now()/1000)));
}

test('large-input run recovers one verifier and advances the same dataset before kernel dispatch', async () => {
  const f=await setup();
  try {
    for (const file of ['0062_kaggle_dataset_verification.sql','0063_kaggle_verification_observations.sql'])
      f.sqlite.exec(readFileSync(new URL(`../drizzle/${file}`,import.meta.url),'utf8'));
    f.sqlite.exec(`ALTER TABLE modal_compute_budget_reservations ADD COLUMN period_key TEXT;
      CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
      INSERT INTO modal_compute_budget_policy VALUES('workspace',1000000,30000000);`);
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    const plan={...f.plan,dataset_upload_runtime_seconds:300,dataset_verification_runtime_seconds:300,
      dataset_source_wheel_bytes_limit:1024**3,estimated_total_sandbox_cost_microusd:39};
    const json=JSON.stringify(plan), fingerprint=await sha256Hex(JSON.stringify([f.owner,json]));
    f.sqlite.prepare(`UPDATE training_plans SET fingerprint=?,plan_json=?,provider_result_json=NULL,
      cleanup_confirmed_at=NULL,provider_observation_json=NULL WHERE id=?`).run(fingerprint,json,f.runId);
    const now=Math.floor(Date.now()/1000), period=new Date(now*1000).toISOString().slice(0,7);
    f.sqlite.prepare('UPDATE modal_compute_budget_reservations SET plan_fingerprint=?,period_key=? WHERE run_id=?')
      .run(fingerprint,period,f.runId);
    const dataset={owner:f.owner,runId:f.runId,fingerprint,operation:'kaggle_dataset_create',datasetVersion:null,
      datasetId:`example/gc-source-${f.runId}`,now};
    const descriptor={resource:dataset.datasetId,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64)};
    dataset.bindingSha256=await ownerProviderBindingDigest(dataset,descriptor);
    const binding={dataset_id:dataset.datasetId,kernel_id:`example/gc-run-${f.runId}`,
      runner_sha256:'2'.repeat(64),commit:plan.commit};
    f.sqlite.prepare('INSERT INTO owner_kaggle_stage_receipts VALUES(?,?,?,?,?,?)')
      .run(f.runId,f.owner,fingerprint,dataset.bindingSha256,JSON.stringify(binding),now);
    await dispatchOwnerProviderOperation(f.db,dataset,descriptor,async()=>{throw Error('lost dataset send');});
    f.sqlite.prepare(`INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256,sandbox_id,stopped_at)
      VALUES(?,?,?,'kaggle_dataset_create',?,'sb-12345678',?)`).run(f.runId,f.owner,fingerprint,dataset.bindingSha256,now);
    const env={...enabledKaggleEnv(f.db),OWNER_KAGGLE_ADMISSION_ENABLED:'false',OWNER_KAGGLE_VERIFY_SENDER_ENABLED:'true',
      OWNER_TRAINING_STAGING_HOURLY_MICROUSD:String(plan.staging_hourly_microusd),
      OWNER_TRAINING_QUOTE_EXPIRES_AT:String(plan.quote_expires_at)};
    let verifySends=0, inspections=0, kernelSends=0;
    const delegate=async (_env,owner,tool,args)=>{
      assert.equal(owner,f.owner);
      if (args.kaggle_verify_ticket) { verifySends++; assert.equal(tool,'training_submit'); throw Error('lost verifier response'); }
      if (args.kaggle_verify_receipt) { inspections++; assert.equal(tool,'training_status');
        return {state:'verified',sandbox_state:'stopped',sandbox_id:'sb-87654321',cleanup:'unknown',
          dataset_id:dataset.datasetId,dataset_version:1,binding_sha256:dataset.bindingSha256,
          source_sha256:descriptor.source_sha256,wheelhouse_sha256:descriptor.wheelhouse_sha256}; }
      if (args.kaggle_kernel_readiness) return {ready:true};
      if (args.kaggle_kernel_send_ticket) {kernelSends++;return {state:'uncertain'};}
      if (args.kaggle_sandbox_receipt) return {state:'unknown'};
      assert.fail('unexpected provider operation');
    };
    const status=()=>handleTrainingTool('training_status',{run_id:f.runId},{env,owner:f.owner,isConfigured:()=>true,delegate});
    assert.equal((await status()).machine_state.phase,'dataset_unconfirmed');
    assert.equal(verifySends,0); assert.equal(inspections,0); assert.equal(kernelSends,0);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    env.OWNER_KAGGLE_ADMISSION_ENABLED='true';
    env.OWNER_KAGGLE_VERIFY_SENDER_ENABLED='false';
    assert.equal((await status()).machine_state.phase,'dataset_unconfirmed');
    assert.equal(verifySends,0); assert.equal(inspections,0); assert.equal(kernelSends,0);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    env.OWNER_KAGGLE_VERIFY_SENDER_ENABLED='true';
    env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD='101';
    assert.equal((await status()).machine_state.phase,'dataset_unconfirmed');
    assert.equal(verifySends,0);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD=String(plan.staging_hourly_microusd);
    assert.equal((await status()).machine_state.phase,'dataset_unconfirmed');
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    env.OWNER_KAGGLE_VERIFY_SENDER_ENABLED='false';
    const ready=await status();
    assert.equal(ready.machine_state.phase,'dataset_ready');
    assert.match(ready.human_summary,/Kaggle.*Dataset.*照合済み.*Notebook.*未確認/);
    assert.equal(ready.blocking_reason,'SUBMISSION_OUTCOME_UNCONFIRMED');
    assert.deepEqual(ready.next_allowed_actions,['training_status']);
    assert.equal(verifySends,1); assert.equal(inspections,1); assert.equal(kernelSends,0);
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET provider_version=2 WHERE plan_id=? AND operation='kaggle_dataset_create'").run(f.runId);
    const conflict=await status();
    assert.equal(conflict.blocking_reason,'KAGGLE_DATASET_VERSION_CONFLICT');
    assert.equal(conflict.machine_state.phase,'dataset_version_conflict');
    assert.equal(conflict.machine_state.verified_dataset_version,2);
    assert.equal(conflict.machine_state.cleanup_state,'unknown');
    assert.equal(conflict.machine_state.automatic_retry_recommended,false);
    assert.deepEqual(conflict.next_allowed_actions,['training_status']);
    assert.equal(conflict.machine_state.state,'uncertain');
    assert.equal(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans WHERE id=?')
      .get(f.runId).provider_observation_json).state,'uncertain');
    const restored=await trainingPlanState(env,f.owner,f.runId,false,()=>true);
    assert.equal(restored.machine_state.state,'uncertain');
    assert.equal(restored.machine_state.cleanup_state,'unknown');
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'running',observed_at:now}),f.runId);
    assert.equal(await persistTrainingProviderObservation(f.db,f.owner,f.runId,fingerprint,
      {state:'uncertain',observed_at:now+1},{requireNoKaggleKernelOnly:true,requireNotRunning:true}),false);
    const runningConflict=await status();
    assert.equal(runningConflict.machine_state.state,'running');
    assert.equal(JSON.parse(f.sqlite.prepare('SELECT provider_observation_json FROM training_plans WHERE id=?')
      .get(f.runId).provider_observation_json).state,'running');
    f.sqlite.prepare('UPDATE training_plans SET provider_observation_json=? WHERE id=?')
      .run(JSON.stringify({state:'uncertain',observed_at:now}),f.runId);
    assert.equal(kernelSends,0);
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET provider_version=1 WHERE plan_id=? AND operation='kaggle_dataset_create'").run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const third=await status();
    assert.equal(third.machine_state.state,'uncertain');
    assert.equal(third.machine_state.phase,'kernel_unconfirmed');
    assert.equal(third.machine_state.cleanup_state,'unknown');
    assert.equal(verifySends,1); assert.equal(inspections,1); assert.equal(kernelSends,1);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    assert.equal((await status()).machine_state.cleanup_state,'unknown');
    assert.equal(kernelSends,1);
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('status resumes an unsent dataset claim once after fresh readiness and budget checks', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    f.sqlite.exec(`ALTER TABLE modal_compute_budget_reservations ADD COLUMN period_key TEXT;
      CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
      INSERT INTO modal_compute_budget_policy VALUES('workspace',100,100);`);
    const now=Math.floor(Date.now()/1000);
    f.sqlite.prepare('UPDATE modal_compute_budget_reservations SET period_key=?').run(utcMonthKey(now));
    const binding={commit:f.plan.commit,repository:f.plan.repository,manifest_sha256:f.plan.manifest_sha256,
      lock_sha256:f.plan.lock_sha256,dependencies_lock:f.plan.dependencies_lock,entrypoint:f.plan.command[1],
      runtime_seconds:f.plan.runtime_seconds,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64),
      runner_sha256:'2'.repeat(64),dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`};
    const receipt=await recordOwnerKaggleStageReceipt(f.db,f.owner,f.runId,f.fingerprint,f.plan,binding,now);
    const identity={owner:f.owner,runId:f.runId,fingerprint:f.fingerprint,operation:'kaggle_dataset_create',
      datasetId:binding.dataset_id,datasetVersion:null,bindingSha256:receipt.dataset_binding_sha256,now};
    const descriptor={resource:binding.dataset_id,source_sha256:binding.source_sha256,wheelhouse_sha256:binding.wheelhouse_sha256};
    assert.equal((await claimOwnerProviderOperation(f.db,identity,canonicalJson(descriptor))).created,true);
    let sends=0;
    const delegate=async (_env,_owner,tool,args)=>{
      if (tool==='training_status') return {state:'staging',phase:'source_ready',stage_binding:binding,dataset_upload_ready:true};
      assert.ok(args.kaggle_dataset_send_ticket); sends++; throw Error('lost response');
    };
    const services={env:{...enabledKaggleEnv(f.db),OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'101',
      OWNER_TRAINING_QUOTE_EXPIRES_AT:String(f.plan.quote_expires_at)},owner:f.owner,isConfigured:()=>true,delegate};
    await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(sends,0); // A changed price cannot use the old reservation.
    services.env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD='100';
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(sends,1);
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE operation='kaggle_dataset_create'").get().state,'sending');
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(sends,1);
  } finally {f.sqlite.close();}
});

test('only a durable sending claim can produce the short-lived dataset grant', async () => {
  const f=await setup();
  try {
    installCurrentBudget(f);
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const binding={commit:f.plan.commit,repository:f.plan.repository,manifest_sha256:f.plan.manifest_sha256,
      lock_sha256:f.plan.lock_sha256,dependencies_lock:f.plan.dependencies_lock,entrypoint:f.plan.command[1],
      runtime_seconds:f.plan.runtime_seconds,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64),
      runner_sha256:'2'.repeat(64),dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`};
    let grants=0;
    const delegate=async (_env, owner, tool, args) => {
      if (tool === 'training_status') return {state:'staging',phase:'source_ready',stage_binding:binding,dataset_upload_ready:true};
      assert.equal(tool,'training_submit'); assert.equal(owner,f.owner);
      const row=f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_dataset_create'").get(f.runId);
      assert.equal(row.state,'sending');
      assert.equal(args.kaggle_dataset_send_ticket.owner,f.owner);
      assert.equal(args.kaggle_dataset_send_ticket.expires_at-args.kaggle_dataset_send_ticket.issued_at,30);
      assert.equal(args.kaggle_dataset_send_ticket.binding_sha256,
        f.sqlite.prepare('SELECT dataset_binding_sha256 FROM owner_kaggle_stage_receipts WHERE plan_id=?').get(f.runId).dataset_binding_sha256);
      grants++; return {state:'blocked',reason:'OWNER_KAGGLE_DATASET_WORKER_NOT_DEPLOYED'};
    };
    const stopped={...enabledKaggleEnv(f.db),OWNER_KAGGLE_RELEASE_ENABLED:'false'};
    await handleTrainingTool('training_status',{run_id:f.runId},{env:stopped,owner:f.owner,isConfigured:()=>true,delegate});
    assert.equal(grants,0);
    assert.equal(f.sqlite.prepare("SELECT count(*) AS n FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_dataset_create'").get(f.runId).n,0);
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    f.sqlite.exec('UPDATE modal_compute_budget_policy SET monthly_limit_microusd=99');
    await handleTrainingTool('training_status',{run_id:f.runId},{env:enabledKaggleEnv(f.db),owner:f.owner,isConfigured:()=>true,delegate});
    assert.equal(grants,0); // A newly created claim cannot bypass the current limit.
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE operation='kaggle_dataset_create'").get().state,'claimed');
    f.sqlite.exec('UPDATE modal_compute_budget_policy SET monthly_limit_microusd=30000000');
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:enabledKaggleEnv(f.db),owner:f.owner,isConfigured:()=>true,delegate});
    assert.equal(grants,1); assert.equal(result.machine_state.state,'uncertain');
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_dataset_create'").get(f.runId).state,'sending');
    // Adapter rejection is not sufficient proof to release an in-flight claim.
    // A later status may only reconcile; it may never emit a second grant.
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    const observed=[];
    const again=await handleTrainingTool('training_status',{run_id:f.runId},{env:{DB:f.db,OWNER_KAGGLE_DATASET_ADMISSION_ENABLED:'true'},
      owner:f.owner,isConfigured:()=>true,delegate:async (_env,_owner,tool)=>{observed.push(tool);return {state:'not_found'};}});
    assert.equal(again.machine_state.state,'uncertain');
    assert.deepEqual(observed,['training_status']);
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_dataset_create'").get(f.runId).state,'sending');
    assert.equal(grants,1);
  } finally {f.sqlite.close();}
});

test('an immediate exact sender tombstone is reported without claiming run cleanup', async () => {
  const f=await setup();
  try {
    installCurrentBudget(f);
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('DELETE FROM owner_kaggle_stage_receipts WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const binding={commit:f.plan.commit,repository:f.plan.repository,manifest_sha256:f.plan.manifest_sha256,
      lock_sha256:f.plan.lock_sha256,dependencies_lock:f.plan.dependencies_lock,entrypoint:f.plan.command[1],
      runtime_seconds:f.plan.runtime_seconds,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64),
      runner_sha256:'2'.repeat(64),dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`};
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:enabledKaggleEnv(f.db),
      owner:f.owner,isConfigured:()=>true,delegate:async (_env,owner,tool,args)=>{
        if(tool==='training_status') return {state:'staging',phase:'source_ready',stage_binding:binding,dataset_upload_ready:true};
        const ticket=args.kaggle_dataset_send_ticket;
        return {state:'precreate_blocked',owner,run_id:ticket.run_id,fingerprint:ticket.fingerprint,
          operation:'kaggle_dataset_create',binding_sha256:ticket.binding_sha256};
      }});
    assert.equal(result.blocking_reason,'SENDER_NOT_CREATED');
    assert.equal(result.machine_state.control_sandbox.state,'not_created');
    assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations WHERE run_id=?').get(f.runId).n,1);
  } finally {f.sqlite.close();}
});

test('ambiguous kernel push reconciles exact private runner without another submit', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    f.sqlite.prepare(`INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256,sandbox_id,stopped_at)
      SELECT plan_id,owner_id,fingerprint,operation,binding_sha256,'sb-Abcdefgh1234',100 FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_kernel_push'`).run(f.runId);
    const calls=[];
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:{DB:f.db},owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,_owner,tool,args)=>{calls.push(tool);assert.ok(args.kaggle_status_receipt);
        return {state:'running',provider_state:'running',kernel_id:`example/gc-run-${f.runId}`,version:1,
          runner_sha256:'2'.repeat(64),private:true,binding_verified:true};}});
    assert.deepEqual(calls,['training_status']);
    assert.equal(result.machine_state.state,'running');
    assert.equal(result.machine_state.provider_dataset_version,'unverified');
    assert.equal(result.machine_state.cleanup_state,'unknown');
    const claim=f.sqlite.prepare("SELECT state,provider_version FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId);
    assert.equal(claim.state,'completed'); assert.equal(claim.provider_version,1);
  } finally {f.sqlite.close();}
});

test('lost sender rejection is recovered from exact tombstone without confirming whole-run cleanup', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    f.sqlite.prepare(`INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256)
      SELECT plan_id,owner_id,fingerprint,operation,binding_sha256 FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_kernel_push'`).run(f.runId);
    let calls=0;
    const services={env:{DB:f.db},owner:f.owner,isConfigured:()=>true,delegate:async (_env,_owner,tool,args)=>{
      calls++;assert.equal(tool,'training_status');const receipt=args.kaggle_sandbox_receipt;
      return {state:'precreate_blocked',owner:receipt.owner,run_id:receipt.run_id,fingerprint:receipt.fingerprint,
        operation:receipt.operation,binding_sha256:receipt.binding_sha256};
    }};
    const {recordOwnerKagglePrecreateBlock}=await import('./owner_provider_claims.js');
    const current=await loadOwnerKaggleStatusContext(f.db,f.owner,f.runId,Math.floor(Date.now()/1000));
    const saved=await (await import('./owner_provider_dispatch.js')).restoreOwnerProviderOperation(
      f.db,f.owner,f.runId,current.fingerprint,'kaggle_kernel_push',Math.floor(Date.now()/1000));
    const fake={state:'precreate_blocked',owner:'other',run_id:f.runId,fingerprint:f.fingerprint,
      operation:'kaggle_kernel_push',binding_sha256:saved.identity.bindingSha256};
    assert.equal(await recordOwnerKagglePrecreateBlock(f.db,saved.identity,fake,Math.floor(Date.now()/1000)),false);
    f.sqlite.prepare("UPDATE owner_kaggle_sandboxes SET sandbox_id='sb-Abcdefgh1234' WHERE plan_id=?").run(f.runId);
    assert.equal(await recordOwnerKagglePrecreateBlock(f.db,saved.identity,{...fake,owner:f.owner},Math.floor(Date.now()/1000)),false);
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId).state,'sending');
    f.sqlite.prepare('UPDATE owner_kaggle_sandboxes SET sandbox_id=NULL WHERE plan_id=?').run(f.runId);
    const status=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(status.machine_state.control_sandbox.state,'not_created');
    assert.equal(status.machine_state.cleanup_state,'unknown');
    assert.equal(status.blocking_reason,'SENDER_NOT_CREATED');
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId).state,'preflight_blocked');
    assert.ok(f.sqlite.prepare("SELECT not_created_at FROM owner_kaggle_sandboxes WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId).not_created_at);
    const again=await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(again.blocking_reason,'SENDER_NOT_CREATED');assert.equal(calls,1);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations WHERE run_id=?').get(f.runId).n,1);
  } finally {f.sqlite.close();}
});

test('immediate precreate tombstone is persisted and never permits a second sender', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare('DELETE FROM owner_provider_operation_claims WHERE plan_id=?').run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const identity={owner:f.owner,runId:f.runId,fingerprint:f.fingerprint,operation:'kaggle_dataset_create',
      datasetId:`example/gc-source-${f.runId}`,datasetVersion:null,now:200};
    const descriptor={resource:identity.datasetId,source_sha256:'f'.repeat(64),wheelhouse_sha256:'1'.repeat(64)};
    identity.bindingSha256=await ownerProviderBindingDigest(identity,descriptor);
    const {recordOwnerKaggleSandboxIntent}=await import('./owner_provider_claims.js');
    let calls=0;
    const send=async()=>{calls++;assert.equal(await recordOwnerKaggleSandboxIntent(f.db,identity),true);
      return {state:'precreate_blocked',owner:f.owner,run_id:f.runId,fingerprint:f.fingerprint,
        operation:identity.operation,binding_sha256:identity.bindingSha256};};
    assert.deepEqual(await dispatchOwnerProviderOperation(f.db,identity,descriptor,send),{state:'blocked',reason:'SENDER_NOT_CREATED'});
    assert.equal(f.sqlite.prepare('SELECT not_created_at FROM owner_kaggle_sandboxes WHERE plan_id=?').get(f.runId).not_created_at,200);
    assert.equal((await dispatchOwnerProviderOperation(f.db,identity,descriptor,send)).state,'blocked');
    assert.equal(calls,1);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM modal_compute_budget_reservations WHERE run_id=?').get(f.runId).n,1);
  } finally {f.sqlite.close();}
});

test('status resumes only an unsent kernel after fresh readiness and budget checks', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='claimed',provider_version=NULL WHERE operation='kaggle_kernel_push'").run();
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    f.sqlite.exec(`ALTER TABLE modal_compute_budget_reservations ADD COLUMN period_key TEXT;
      CREATE TABLE modal_compute_budget_policy(scope TEXT,per_run_limit_microusd INTEGER,monthly_limit_microusd INTEGER);
      INSERT INTO modal_compute_budget_policy VALUES('workspace',100,100);`);
    f.sqlite.prepare('UPDATE modal_compute_budget_reservations SET period_key=?').run(utcMonthKey(Math.floor(Date.now()/1000)));
    const binding={commit:f.plan.commit,dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`,runner_sha256:'2'.repeat(64)};
    f.sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET binding_json=? WHERE plan_id=?').run(JSON.stringify(binding),f.runId);
    let sends=0, checks=0;
    const delegate=async (_env,_owner,tool,args)=>{
      if (args.kaggle_kernel_readiness) {checks++;return {ready:true};}
      if (args.kaggle_kernel_send_ticket) {sends++;throw Error('lost response');}
      if (args.kaggle_sandbox_receipt) return {state:'unknown'};
      assert.fail('unexpected operation');
    };
    const services={env:{...enabledKaggleEnv(f.db),OWNER_TRAINING_STAGING_HOURLY_MICROUSD:'101',
      OWNER_TRAINING_QUOTE_EXPIRES_AT:String(f.plan.quote_expires_at)},owner:f.owner,isConfigured:()=>true,delegate};
    assert.equal((await handleTrainingTool('training_status',{run_id:f.runId},services)).blocking_reason,'OWNER_KAGGLE_QUOTE_STALE');
    assert.equal(sends,0); assert.equal(checks,0);
    services.env.OWNER_TRAINING_STAGING_HOURLY_MICROUSD='100';
    await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(checks,1); assert.equal(sends,1);
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE operation='kaggle_kernel_push'").get().state,'sending');
    f.sqlite.prepare('DELETE FROM owner_kaggle_status_limits').run();
    await handleTrainingTool('training_status',{run_id:f.runId},services);
    assert.equal(sends,1);
  } finally {f.sqlite.close();}
});

test('verified dataset alone can issue a single owner-bound kernel grant after readiness', async () => {
  const f=await setup();
  try {
    installCurrentBudget(f);
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const binding={commit:f.plan.commit,dataset_id:`example/gc-source-${f.runId}`,kernel_id:`example/gc-run-${f.runId}`,runner_sha256:'2'.repeat(64)};
    f.sqlite.prepare('UPDATE owner_kaggle_stage_receipts SET binding_json=? WHERE plan_id=?').run(JSON.stringify(binding),f.runId);
    const calls=[];
    await handleTrainingTool('training_status',{run_id:f.runId},{env:enabledKaggleEnv(f.db),owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,owner,tool,args)=>{
        calls.push(tool); assert.equal(owner,f.owner);
        if(tool==='training_status') {assert.deepEqual(args.kaggle_kernel_readiness,{});return {ready:true};}
        assert.equal(tool,'training_submit');
        const row=f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId);
        assert.equal(row.state,'sending');
        assert.equal(args.kaggle_kernel_send_ticket.dataset_version,1);
        assert.equal(args.kaggle_kernel_send_ticket.runner_sha256,'2'.repeat(64));
        assert.equal(args.kaggle_kernel_send_ticket.expires_at-args.kaggle_kernel_send_ticket.issued_at,30);
        return {state:'blocked',reason:'OWNER_KAGGLE_KERNEL_WORKER_NOT_DEPLOYED'};
      }});
    assert.deepEqual(calls,['training_status','training_submit']);
    assert.equal(f.sqlite.prepare("SELECT state FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").get(f.runId).state,'sending');
  } finally {f.sqlite.close();}
});

for (const state of ['running','stopped','unknown']) test(`control Sandbox ${state} is reconciled without implying provider cleanup`, async () => {
  const f=await setup();
  try {
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE plan_id=? AND operation='kaggle_dataset_create'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    f.sqlite.prepare(`INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256)
      SELECT plan_id,owner_id,fingerprint,operation,binding_sha256 FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_dataset_create'`).run(f.runId);
    let calls=0;
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:{DB:f.db},owner:f.owner,isConfigured:()=>true,
      delegate:async (_env,owner,tool,args)=>{calls++;assert.equal(owner,f.owner);assert.equal(tool,'training_status');
        assert.equal(args.kaggle_sandbox_receipt.operation,'kaggle_dataset_create');
        return state==='unknown'?{state:'unknown'}:{state,sandbox_id:'sb-Abcdefgh1234'};}});
    assert.equal(calls,1); assert.equal(result.machine_state.control_sandbox.state,state);
    assert.equal(result.machine_state.cleanup_state,'unknown');
    const saved=f.sqlite.prepare('SELECT sandbox_id,stopped_at FROM owner_kaggle_sandboxes WHERE plan_id=?').get(f.runId);
    assert.equal(saved.sandbox_id,state==='unknown'?null:'sb-Abcdefgh1234');
    assert.equal(saved.stopped_at===null,state!=='stopped');
    assert.equal(f.sqlite.prepare('SELECT cleanup_confirmed_at FROM training_plans WHERE id=?').get(f.runId).cleanup_confirmed_at,null);
  } finally {f.sqlite.close();}
});

test('a different Sandbox ID cannot replace the recorded owner-bound resource', async () => {
  const f=await setup();
  try {
    f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    f.sqlite.prepare(`INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256,sandbox_id)
      SELECT plan_id,owner_id,fingerprint,operation,binding_sha256,'sb-Original123' FROM owner_provider_operation_claims
      WHERE plan_id=? AND operation='kaggle_dataset_create'`).run(f.runId);
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:{DB:f.db},owner:f.owner,isConfigured:()=>true,
      delegate:async()=>({state:'stopped',sandbox_id:'sb-Different123'})});
    assert.equal(result.machine_state.control_sandbox.state,'unknown');
    const row=f.sqlite.prepare('SELECT sandbox_id,stopped_at FROM owner_kaggle_sandboxes WHERE plan_id=?').get(f.runId);
    assert.equal(row.sandbox_id,'sb-Original123'); assert.equal(row.stopped_at,null);
    assert.equal(result.machine_state.cleanup_state,'unknown');
  } finally {f.sqlite.close();}
});

test('Sandbox intent and ID are durable, owner-bound and cannot regress after stop', async () => {
  const {recordOwnerKaggleSandboxIntent,recordOwnerKaggleSandboxObservation}=await import('./owner_provider_claims.js');
  const {restoreOwnerProviderOperation}=await import('./owner_provider_dispatch.js');
  const f=await setup();
  try {
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE plan_id=? AND operation='kaggle_dataset_create'").run(f.runId);
    const item=await restoreOwnerProviderOperation(f.db,f.owner,f.runId,f.fingerprint,'kaggle_dataset_create',200);
    assert.equal(await recordOwnerKaggleSandboxIntent(f.db,item.identity),true);
    assert.equal(await recordOwnerKaggleSandboxIntent(f.db,item.identity),false);
    assert.equal(await recordOwnerKaggleSandboxObservation(f.db,item.identity,'sb-Abcdefgh1234',false,201),true);
    assert.equal(await recordOwnerKaggleSandboxObservation(f.db,{...item.identity,owner:'other'},'sb-Abcdefgh1234',true,202),false);
    assert.equal(await recordOwnerKaggleSandboxObservation(f.db,item.identity,'sb-OtherId1234',true,202),false);
    assert.equal(await recordOwnerKaggleSandboxObservation(f.db,item.identity,'sb-Abcdefgh1234',true,203),true);
    assert.equal(await recordOwnerKaggleSandboxObservation(f.db,item.identity,'sb-Abcdefgh1234',false,204),false);
    const row=f.sqlite.prepare('SELECT sandbox_id,stopped_at FROM owner_kaggle_sandboxes WHERE plan_id=?').get(f.runId);
    assert.equal(row.sandbox_id,'sb-Abcdefgh1234'); assert.equal(row.stopped_at,203);
  } finally {f.sqlite.close();}
});

for (const operation of ['kaggle_dataset_create','kaggle_kernel_push']) test(`legacy ${operation} sending without intent remains explicitly untracked`, async () => {
  const f=await setup();
  try {
    if(operation==='kaggle_dataset_create') f.sqlite.prepare("DELETE FROM owner_provider_operation_claims WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    f.sqlite.prepare('UPDATE owner_provider_operation_claims SET state=?,provider_version=NULL WHERE plan_id=? AND operation=?').run('sending',f.runId,operation);
    f.sqlite.prepare('UPDATE training_plans SET provider_result_json=NULL,cleanup_confirmed_at=NULL WHERE id=?').run(f.runId);
    const before=f.sqlite.prepare('SELECT count(*) AS n FROM owner_provider_operation_claims WHERE plan_id=?').get(f.runId).n;
    const result=await handleTrainingTool('training_status',{run_id:f.runId},{env:{DB:f.db},owner:f.owner,isConfigured:()=>true,
      delegate:async()=>assert.fail('legacy untracked run must not allocate or call provider')});
    assert.equal(result.machine_state.state,'uncertain');
    assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.deepEqual(result.machine_state.control_sandbox,{operation,state:'unknown',tracking:'legacy_untracked'});
    assert.equal(result.blocking_reason,'SANDBOX_LEGACY_TRACKING_UNCONFIRMED');
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_sandboxes WHERE plan_id=?').get(f.runId).n,0);
    assert.equal(f.sqlite.prepare('SELECT count(*) AS n FROM owner_provider_operation_claims WHERE plan_id=?').get(f.runId).n,before);
  } finally {f.sqlite.close();}
});

test('Kaggle exact read denied cannot become an observed submission', async () => {
  const f = await setup();
  try {
    const denial = {state:'error',reason:'KAGGLE_KERNEL_READ_FORBIDDEN'};
    await assert.rejects(readOwnerKaggleStatus(f.db,f.owner,f.runId,100,async()=>denial),
      /KAGGLE_KERNEL_READ_FORBIDDEN/);
    await assert.rejects(readOwnerKaggleStatus(f.db,f.owner,f.runId,106,async()=>({...denial,private:true})),
      /PROVIDER_RESULT_INVALID/);
  } finally { f.sqlite.close(); }
});

test('kernel sender diagnosis survives a later denied read, scoped to the same owner and plan', async()=>{
  const {recordOwnerKaggleSandboxIntent,recordOwnerKaggleSandboxObservation,readKernelSenderDiagnostic}=
    await import('./owner_provider_claims.js');
  const {restoreOwnerProviderOperation}=await import('./owner_provider_dispatch.js');
  const {kaggleReadDenied}=await import('./training_tools.js');
  const f=await setup();
  try {
    if (!f.sqlite.prepare('PRAGMA table_info(owner_kaggle_sandboxes)').all().some(x=>x.name==='sender_stage'))
      f.sqlite.exec((await import('node:fs')).readFileSync(new URL('../drizzle/0079_owner_kaggle_sender_diagnostic.sql',import.meta.url),'utf8'));
    f.sqlite.prepare("UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE plan_id=? AND operation='kaggle_kernel_push'").run(f.runId);
    const {identity}=await restoreOwnerProviderOperation(f.db,f.owner,f.runId,f.fingerprint,'kaggle_kernel_push',200);
    assert.equal(await recordOwnerKaggleSandboxIntent(f.db,identity),true);
    const stop=value=>recordOwnerKaggleSandboxObservation(f.db,identity,'sb-Abcdefgh1234',true,201,value);
    const read=(owner=f.owner)=>readKernelSenderDiagnostic(f.db,owner,f.runId,f.fingerprint);
    assert.equal(await stop({sender_stage:'identity',http_status:401,message:'private'}),true);
    await stop({sender_stage:'version_reported'});
    assert.equal(await read('other'),null);
    const r=kaggleReadDenied({machine_state:{run_id:f.runId}},'example',f.runId,await read());
    assert.deepEqual(r.machine_state.kernel_sender,{sender_stage:'identity',http_status:401});
    assert.match(r.human_summary,/権限/);
    assert.equal(r.machine_state.resubmit_allowed,false);
    assert.equal(r.machine_state.cleanup_state,'unknown');
    assert.deepEqual(r.next_allowed_actions,[]);
  } finally {f.sqlite.close();}
});

async function releaseFixture(t) {
  const f=await setup(null,'evaluate');
  const {sqlite,owner,runId,fingerprint,db}=f;
  t.after(()=>sqlite.close());
  for (const name of ['0062_kaggle_dataset_verification','0063_kaggle_verification_observations',
      '0085_owner_kaggle_compute_releases']) {
    sqlite.exec(readFileSync(new URL(`../drizzle/${name}.sql`,import.meta.url),'utf8'));
  }
  sqlite.exec(`ALTER TABLE training_plans ADD COLUMN registration_id TEXT DEFAULT 'r';
    ALTER TABLE training_plans ADD COLUMN created_at INTEGER DEFAULT 1;
    CREATE TABLE training_registrations(id TEXT,owner_id TEXT,repository TEXT,source_sha TEXT,created_at INTEGER,execution_kind TEXT);
    CREATE TABLE training_execution_specs(id TEXT,owner_id TEXT,registration_id TEXT,spec_json TEXT,created_at INTEGER);
    INSERT INTO training_registrations SELECT 'r',owner_id,json_extract(plan_json,'$.repository'),
      json_extract(plan_json,'$.commit'),1,'owner_selected_python' FROM training_plans;
    INSERT INTO owner_kaggle_stage_stops
      SELECT id,owner_id,fingerprint,'sb-source',json_extract(plan_json,'$.commit'),95 FROM training_plans;
    INSERT INTO owner_kaggle_sandboxes(plan_id,owner_id,fingerprint,operation,binding_sha256,sandbox_id,stopped_at)
      SELECT plan_id,owner_id,fingerprint,operation,binding_sha256,'sb-'||operation,
        CASE WHEN operation='kaggle_kernel_push' THEN 130 ELSE 120 END FROM owner_provider_operation_claims;`);
  const result={state:'completed_gpu_unverified',execution_kind:'owner_selected_python',exit_code:0,gpu_used:null,
    metrics:{filename:'metrics.json',size_bytes:12,sha256:'b'.repeat(64),values:{total:123}}};
  sqlite.prepare('UPDATE training_plans SET cleanup_confirmed_at=NULL,provider_result_json=?,provider_observation_json=?')
    .run(JSON.stringify(result),JSON.stringify({state:'cleanup_pending',kaggle_phase:'complete',observed_at:191}));
  await recordOwnerKaggleKernelObservation(db,owner,runId,fingerprint,
    {state:'cleanup_pending',provider_state:'complete'},190);
  const env={DB:db,OWNER_KAGGLE_STOPPED_FENCE_ENABLED:'true',OWNER_KAGGLE_OUTPUT_READ_ENABLED:'true'};
  const calls=[];
  const services={env,owner,isConfigured:()=>true,delegate:async (_env,who,tool,args)=>{
    calls.push({who,tool,args});
    return {state:'cleanup_pending',provider_state:'complete',kernel_id:'example/gc-run-'+runId,
      binding_verified:true,private:true,version:1,runner_sha256:'2'.repeat(64),gpu_reservation:'none'};
  }};
  const status=(flags={reconcile_kaggle_cleanup:true})=>handleTrainingTool('training_status',{run_id:runId,...flags},services);
  return {...f,env,services,calls,status};
}

test('only an explicit cleanup check joins the exact completed v1, stopped controls and zero reservations',async t=>{
  const {sqlite,env,owner,runId,status,calls}=await releaseFixture(t);
  const before=sqlite.prepare('SELECT * FROM training_plans').get();
  const budget=sqlite.prepare('SELECT * FROM modal_compute_budget_reservations').all();
  for (const flags of [{},{saved_only:true}]) assert.equal((await status(flags)).machine_state.cleanup_state,'unknown');
  assert.equal(calls.length,0);
  const fresh=await status();
  assert.equal(fresh.machine_state.cleanup_state,'confirmed',JSON.stringify(fresh.blocking_reason));
  assert.equal(calls[0].who,owner);
  assert.equal(calls[0].tool,'training_status');
  assert.equal(calls[0].args.kaggle_status_receipt.run_id,runId);
  assert.equal(calls[0].args.kaggle_release_check,true);
  const {listTrainingSources}=await import('./training_source.js');
  const {listExperiments}=await import('./experiment_list.js');
  const list=await listTrainingSources(env.DB,owner,env);
  // This fixture has no legacy local or gateway jobs.
  const db={prepare:sql=>/FROM (runs r |gateway_delegated_plans )/.test(sql)
    ? {bind:()=>({all:async()=>({results:[]})})} : env.DB.prepare(sql)};
  const unified=await listExperiments({...env,DB:db},owner,{provider:'kaggle'});
  for (const record of [fresh.machine_state,(await status()).machine_state,(await status({})).machine_state,
        (await status({saved_only:true})).machine_state,list.machine_state.runs[0],unified.experiments[0]]) {
    assert.equal(record.run_id,runId);
    assert.equal(record.state,'completed_gpu_unverified');
    assert.equal(record.cleanup_state,'confirmed');
    assert.equal(record.resource_release_verified,true);
    assert.equal(record.cleanup_scope,'kaggle_gpu_reservation_and_control_sandboxes');
    assert.equal(record.gpu_reserved_seconds_at_check,0);
    assert.equal(record.release_checked_at,fresh.machine_state.release_checked_at);
    assert.equal(record.storage_cleanup_state,'not_checked');
    assert.equal(record.resubmit_allowed,false);
    assert.equal(record.kernel_binding,undefined);
  }
  assert.equal(calls.length,1);
  assert.deepEqual(sqlite.prepare('SELECT * FROM training_plans').get(),before);
  assert.deepEqual(sqlite.prepare('SELECT * FROM modal_compute_budget_reservations').all(),budget);
  assert.equal(sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_compute_releases').get().n,1);
  sqlite.exec("UPDATE owner_kaggle_kernel_observations SET provider_state='running',observed_at=200");
  assert.equal((await status({saved_only:true})).machine_state.resource_release_verified,false);
  assert.equal((await status()).status,'blocked');
  assert.equal(calls.length,1);
});

test('cleanup rejects contradictory, missing, wrong-account and stale evidence without changing the result',async t=>{
  const {sqlite,services,status,calls}=await releaseFixture(t);
  const read=services.delegate;
  for (const override of [{gpu_reservation:'present'},{gpu_reservation:'unknown'},{gpu_reservation:0},
      {gpu_reservation:undefined},{private:false},{version:2},{kernel_id:'other'},{runner_sha256:'b'.repeat(64)},
      {state:'running',provider_state:'running'},{cleanup_state:'confirmed'}]) {
    sqlite.exec('DELETE FROM owner_kaggle_status_limits');
    services.delegate=async (...args)=>({...await read(...args),...override});
    const r=await status();
    assert.equal(r.status,'blocked');
    assert.equal(r.machine_state.cleanup_state,'unknown');
    assert.equal(r.machine_state.metrics.values.total,123);
  }
  assert.equal(calls.length,10);
  sqlite.exec('DELETE FROM owner_kaggle_status_limits');
  services.delegate=async (...args)=>{
    const r=await read(...args);
    sqlite.exec("UPDATE owner_kaggle_sandboxes SET stopped_at=NULL WHERE operation='kaggle_kernel_push'");
    return r;
  };
  assert.equal((await status()).status,'blocked');
  assert.equal((await status()).blocking_reason,'KAGGLE_CONTROL_STOP_UNCONFIRMED');
  assert.equal(calls.length,11);
  assert.equal(sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_compute_releases').get().n,0);
});

test('cleanup never calls the provider for missing or incomplete controls, a held send or another owner',async t=>{
  const {sqlite,status,services,calls}=await releaseFixture(t);
  for (const mutation of ["UPDATE owner_provider_operation_claims SET state='sending',provider_version=NULL WHERE operation='kaggle_kernel_push'",
      "UPDATE owner_kaggle_stage_stops SET source_commit=lower(hex(randomblob(20)))",
      "UPDATE owner_kaggle_sandboxes SET owner_id='other'","UPDATE owner_kaggle_sandboxes SET stopped_at=500",
      "UPDATE training_plans SET cancel_requested_at=1","UPDATE training_plans SET provider_result_json=NULL",
      "UPDATE training_plans SET provider_observation_json=NULL","DROP TABLE owner_kaggle_dataset_verifications"]) {
    sqlite.exec('SAVEPOINT rejected'); sqlite.exec(mutation);
    assert.equal((await status()).status,'blocked',mutation);
    sqlite.exec('ROLLBACK TO rejected; RELEASE rejected');
  }
  services.owner='another-owner';
  await assert.rejects(status(),/RUN_NOT_FOUND/);
  assert.equal(calls.length,0);
});

test('compute release needs separate stopped controls even for an optional dataset verifier',async t=>{
  const {sqlite,status,calls}=await releaseFixture(t);
  for (const op of ['kaggle_dataset_create','kaggle_kernel_push']) {
    sqlite.exec('SAVEPOINT duplicate');
    sqlite.prepare("UPDATE owner_kaggle_sandboxes SET sandbox_id='sb-source' WHERE operation=?").run(op);
    assert.equal((await status()).blocking_reason,'KAGGLE_CONTROL_STOP_UNCONFIRMED');
    sqlite.exec('ROLLBACK TO duplicate; RELEASE duplicate');
  }
  sqlite.exec("SAVEPOINT duplicate; UPDATE owner_kaggle_sandboxes SET sandbox_id='sb-duplicate'");
  assert.equal((await status()).blocking_reason,'KAGGLE_CONTROL_STOP_UNCONFIRMED');
  sqlite.exec('ROLLBACK TO duplicate; RELEASE duplicate');
  sqlite.exec(`INSERT INTO owner_kaggle_dataset_verifications
    (plan_id,owner_id,fingerprint,binding_sha256,dataset_id,dataset_version,state,created_at,
     updated_at,sandbox_id,sandbox_stopped_at,verified_at)
    SELECT plan_id,owner_id,fingerprint,binding_sha256,dataset_id,1,'verified',120,125,'sb-verifier',125,125
      FROM owner_provider_operation_claims WHERE operation='kaggle_dataset_create'`);
  for (const patch of ["sandbox_id='sb-source'","sandbox_id='sb-kaggle_kernel_push'",
      "sandbox_id='sb-kaggle_dataset_create'",'verified_at=110','verified_at=135']) {
    sqlite.exec('SAVEPOINT invalid; UPDATE owner_kaggle_dataset_verifications SET '+patch);
    assert.equal((await status()).blocking_reason,'KAGGLE_CONTROL_STOP_UNCONFIRMED');
    sqlite.exec('ROLLBACK TO invalid; RELEASE invalid');
  }
  assert.equal(calls.length,0);
  assert.equal((await status()).machine_state.cleanup_state,'confirmed');
  sqlite.exec("UPDATE owner_kaggle_dataset_verifications SET sandbox_id='sb-source'");
  assert.equal((await status({saved_only:true})).machine_state.cleanup_state,'unknown');
  assert.equal(calls.length,1);
});

test('a change of control identity during the reservation check invalidates the receipt',async t=>{
  const {sqlite,status,services}=await releaseFixture(t);
  const read=services.delegate;
  services.delegate=async (...args)=>{
    const response=await read(...args);
    sqlite.exec("UPDATE owner_kaggle_stage_stops SET sandbox_id='sb-changed'");
    return response;
  };
  assert.equal((await status()).status,'blocked');
  assert.equal(sqlite.prepare('SELECT count(*) AS n FROM owner_kaggle_compute_releases').get().n,0);
  assert.equal((await status({saved_only:true})).machine_state.cleanup_state,'unknown');
});
