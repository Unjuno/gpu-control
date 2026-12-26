import test from 'node:test';
import assert from 'node:assert/strict';
import {createHmac} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync} from 'node:fs';
import {WORKLOADS} from './workload_registry.js';
import {canonicalJson} from './canonical_json.js';
import {sha256Hex} from './sha256.js';
import {handleOrbituneClaim} from './orbitune_claim.js';
import {submitDelegatedExperiment} from './delegated_experiment_lifecycle.js';

async function fixture(t) {
  const db=new DatabaseSync(':memory:');
  t.after(()=>db.close());
  db.exec('PRAGMA foreign_keys=ON');
  const root=new URL('../drizzle/',import.meta.url);
  for(const f of readdirSync(root).filter(f=>f.endsWith('.sql')).sort()) db.exec(readFileSync(new URL(f,root),'utf8'));
  const spec=WORKLOADS.huggingface_evaluation,owner='owner-1',auth='a'.repeat(32);
  const artifact={artifact_repo_id:spec.artifact_repository,artifact_revision:'b'.repeat(40),
    artifact_path:'runs/'+'c'.repeat(32)+'/orbitune-output.zip',artifact_sha256:'d'.repeat(64)};
  const plan={schema_version:2,workload:spec.id,provider:spec.provider,repository:spec.repository,
    source_sha:spec.source_sha,parameters:artifact,runtime_seconds:30,max_cost_usd:'0',known_cost_usd:'0',
    cost_classification:'FREE_QUOTA',paid_fallback_allowed:false,image_digest:spec.adapter_manifest.image_digest,
    provider_evidence:null,workload_manifest:spec.adapter_manifest,owner_binding_sha256:await sha256Hex(owner)};
  const raw=canonicalJson(plan),fingerprint=await sha256Hex(raw),run='1'.repeat(32);
  const proof=createHmac('sha256',Buffer.from(auth,'hex')).update(
    ['gpu-control/orbitune-claim/v1',run,fingerprint,1100,spec.source_revision].join('\n')).digest('hex');
  const body={run_id:run,expires_at:1100,revision:spec.source_revision,fingerprint,proof,runtime_seconds:30,artifact};
  const source='c'.repeat(32);
  const result={cleanup_confirmed:true,result:{external_artifacts:[{service:'huggingface_hub',
    private:true,repo_type:'model',repo_id:spec.artifact_repository,run_id:source,source_sha:spec.source_sha,
    path_in_repo:artifact.artifact_path,revision:artifact.artifact_revision,sha256:artifact.artifact_sha256}]}};
  db.prepare(`INSERT INTO gateway_delegated_plans
    (id,owner_id,idempotency_key,fingerprint,workload,approved_plan_json,state,created_at,expires_at,
     submit_attempted_at,provider_state,provider_response_json)
    VALUES(?,?,'source-key',?,?,?,'submitted',100,500,150,'succeeded',?)`)
    .run(source,owner,'9'.repeat(64),WORKLOADS.kaggle_training.id,JSON.stringify({source_sha:spec.source_sha}),
      JSON.stringify(result));
  db.prepare(`INSERT INTO gateway_delegated_plans
    (id,owner_id,idempotency_key,fingerprint,workload,approved_plan_json,state,created_at,expires_at,submit_attempted_at)
    VALUES(?,?,'example-key',?,?,?,'submitted',500,1100,991)`).run(run,owner,fingerprint,spec.id,raw);
  db.prepare('UPDATE gateway_delegated_plans SET source_run_id=? WHERE id=?').run(source,run);
  db.prepare(`INSERT INTO gateway_delegated_authorizations
    (authorization_id,owner_id,plan_id,fingerprint,authorization_source,authorized_at,expires_at,consumed_at) VALUES
    (?,?,?,?,'chatgpt_mcp_write_confirmation',990,1100,990)`).run(auth,owner,run,fingerprint);
  db.prepare('INSERT INTO provider_free_run_authorizations VALUES(?,?,?,0,990)').run(run,spec.provider,fingerprint);
  const env={DB:{prepare:sql=>({bind:(...args)=>({first:async()=>db.prepare(sql).get(...args)})})}};
  const claim=(changes={},at=1000)=>handleOrbituneClaim(new Request('https://example.test/internal/hf/orbitune-claim',
    {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,...changes})}),env,at);
  return {db,claim,artifact,env,run,owner,plan,fingerprint};
}

test('a saved ZeroGPU draft loses dispatch if the owner source no longer matches',async t=>{
  const {db,env,run,owner,plan,fingerprint}=await fixture(t);
  db.prepare("UPDATE gateway_delegated_plans SET state='prepared',expires_at=?,submit_attempted_at=NULL WHERE id=?")
    .run(Math.floor(Date.now()/1000)+300,run);
  db.exec("DELETE FROM provider_free_run_authorizations; DELETE FROM gateway_delegated_authorizations;");
  db.exec("UPDATE gateway_delegated_plans SET provider_response_json='{}' WHERE idempotency_key='source-key'");
  const result=await submitDelegatedExperiment(env,owner,{run_id:run,plan_fingerprint:fingerprint,provider_approved_plan:plan},{});
  assert.equal(result.blocking_reason,'KAGGLE_ARTIFACT_REFERENCE_UNAVAILABLE');
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM provider_free_run_authorizations").get().n,0);
  assert.equal(db.prepare("SELECT COUNT(*) AS n FROM gateway_delegated_authorizations").get().n,0);
});

test('only one exact authenticated Orbitune dispatch is consumed, even across Space restarts',async t=>{
  const {db,claim,artifact}=await fixture(t);
  for(const change of [{proof:'2'.repeat(64)},{fingerprint:'a'.repeat(64)},{revision:'3'.repeat(40)},
    {run_id:'b'.repeat(32)},{runtime_seconds:60},{artifact:{...artifact,artifact_sha256:'e'.repeat(64)}},
    {expires_at:1099},{junk:true},{proof:'a'.repeat(3000)}]) {
    const response=await claim(change);
    assert.equal(response.status,403);
    assert.deepEqual(await response.json(),{accepted:false});
  }
  assert.equal((await claim({},1100)).status,403);
  const results=await Promise.all([claim(),claim()]);
  assert.deepEqual(results.map(r=>r.status).sort(),[200,403]);
  assert.equal(await results.find(r=>r.status===200).text(),'{"accepted":true}');
  assert.equal((await claim()).status,403);
  assert.equal(db.prepare('SELECT count(*) AS n FROM registered_hf_execution_claims').get().n,1);
});

test('Orbitune denies missing owner approval, a cancelled, terminal or unsent plan and missing free policy',async t=>{
  const {db,claim}=await fixture(t);
  for(const change of [
    "UPDATE gateway_delegated_plans SET source_run_id=NULL WHERE idempotency_key='example-key'",
    "UPDATE gateway_delegated_plans SET owner_id='elsewhere' WHERE idempotency_key='source-key'",
    "UPDATE gateway_delegated_plans SET provider_state='failed' WHERE idempotency_key='source-key'",
    "UPDATE gateway_delegated_plans SET provider_response_json=json_set(provider_response_json,'$.cleanup_confirmed','false') WHERE idempotency_key='source-key'",
    "UPDATE gateway_delegated_plans SET approved_plan_json='{}' WHERE idempotency_key='source-key'",
    "UPDATE gateway_delegated_plans SET state='prepared'",
    "UPDATE gateway_delegated_plans SET cancelled_at=992",
    "UPDATE gateway_delegated_plans SET provider_state='succeeded'",
    "UPDATE gateway_delegated_plans SET submit_attempted_at=NULL",
    "UPDATE gateway_delegated_plans SET approved_plan_json='{}'",
    "UPDATE gateway_delegated_authorizations SET consumed_at=NULL",
    "DELETE FROM provider_free_run_authorizations",
    "DELETE FROM gateway_delegated_authorizations",
  ]) {
    db.exec('SAVEPOINT change');
    db.exec(change);
    assert.equal((await claim()).status,403,change);
    db.exec('ROLLBACK TO change; RELEASE change');
  }
  assert.equal((await claim()).status,200);
});
