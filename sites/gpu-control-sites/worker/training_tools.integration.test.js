import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { createHash } from "node:crypto";
import test from "node:test";
import { handleTrainingTool } from "./training_tools.js";
import { dispatchMcpTool } from "./mcp_tool_dispatch.js";
import { listTrainingSources } from "./training_source.js";
import { readFileSync } from 'node:fs';

const planFingerprint = (plan) => createHash('sha256').update(JSON.stringify(['owner',JSON.stringify(plan)])).digest('hex');

test('RunPod source status recovers the same owner stage without reporting GPU success',async()=>{
  const raw=new DatabaseSync(':memory:');
  try {
    raw.exec(`CREATE TABLE training_plans(owner_id TEXT,id TEXT PRIMARY KEY,fingerprint TEXT,plan_json TEXT,
      expires_at INTEGER,cancelled_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,
      cleanup_confirmed_at INTEGER,provider_result_json TEXT,provider_observation_json TEXT,cancel_requested_at INTEGER);
      CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,
        authorization_source TEXT,authorization_reference TEXT,decision_record_id TEXT,authorized_by TEXT,
        control_plane_sha TEXT,target_repository TEXT,target_sha TEXT,image_digest TEXT,provider TEXT,
        provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,max_cost_microusd INTEGER,
        authorized_at INTEGER,expires_at INTEGER,consumed_at INTEGER);
      CREATE TABLE owner_runpod_execution_claims(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT);
      CREATE TABLE owner_kaggle_status_limits(scope TEXT PRIMARY KEY,window_started_at INTEGER,last_checked_at INTEGER,call_count INTEGER);`);
    raw.exec(readFileSync(new URL('../drizzle/0074_owner_runpod_source_stages.sql',import.meta.url),'utf8'));
    const runId='a'.repeat(32),plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',repository:'owner/model',
      commit:'b'.repeat(40),manifest_sha256:'c'.repeat(64),lock_sha256:'d'.repeat(64),dependencies_lock:'requirements.lock',
      command:['python','train.py'],manifest:{outputs:['metrics.json','checkpoints']}},fingerprint=planFingerprint(plan);
    raw.prepare('INSERT INTO training_plans(owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at) VALUES(?,?,?,?,?,?)')
      .run('owner',runId,fingerprint,JSON.stringify(plan),2000000000,1);
    const DB={prepare(sql){return {bind(...values){const statement=raw.prepare(sql);return {
      async first(){return statement.get(...values)||null;},async all(){return {results:statement.all(...values)};},
      async run(){const r=statement.run(...values);return {meta:{changes:Number(r.changes)}};}};}};}};
    let calls=0;
    const binding={commit:plan.commit,manifest_sha256:plan.manifest_sha256,lock_sha256:plan.lock_sha256,
      dependencies_lock:plan.dependencies_lock,entrypoint:'train.py',wheelhouse_sha256:'e'.repeat(64),wheelhouse_packages:1,wheelhouse_bytes:100};
    const services={env:{DB,OWNER_RUNPOD_SOURCE_STATUS_ENABLED:'true'},owner:'owner',isConfigured:()=>true,
      delegate:async(_env,owner,tool,args)=>{calls++;assert.equal(owner,'owner');assert.equal(tool,'training_status');
        assert.equal(args.saved_plan_json,JSON.stringify(plan));return {state:'staging',phase:'source_ready',stage_binding:binding,
          stage_stop:{sandbox_id:'sb-12345678',commit:plan.commit,exit_code:0}};}};
    const result=await handleTrainingTool('training_status',{run_id:runId},services);
    assert.equal(result.machine_state.source_stage,'source_ready');assert.equal(result.machine_state.cleanup_state,'unknown');
    assert.equal(result.status,'pending');assert.doesNotMatch(JSON.stringify(result),/wheelhouse_sha256|sb-12345678/);
    await handleTrainingTool('training_status',{run_id:runId},services);assert.equal(calls,1);
  } finally {raw.close();}
});

test('owner RunPod status and cancellation never fall through to the Modal delegate',async()=>{
  const db=new DatabaseSync(':memory:');
  try {
    db.exec(`CREATE TABLE training_plans(owner_id TEXT,id TEXT PRIMARY KEY,fingerprint TEXT,plan_json TEXT,
      expires_at INTEGER,cancelled_at INTEGER,dispatch_claimed_at INTEGER,dispatch_rejection TEXT,
      cleanup_confirmed_at INTEGER,provider_result_json TEXT,provider_observation_json TEXT,cancel_requested_at INTEGER);
      CREATE TABLE training_authorizations(plan_id TEXT,owner_id TEXT,fingerprint TEXT,authorization_id TEXT,
      authorization_source TEXT,authorization_reference TEXT,decision_record_id TEXT,authorized_by TEXT,
      control_plane_sha TEXT,target_repository TEXT,target_sha TEXT,image_digest TEXT,provider TEXT,
      provider_resource_id TEXT,gpu_count INTEGER,runtime_seconds INTEGER,max_cost_microusd INTEGER,
      authorized_at INTEGER,expires_at INTEGER,consumed_at INTEGER);`);
    const runId='a'.repeat(32),plan={provider:'runpod_gpu',execution_kind:'owner_selected_python',provider_resource_id:'endpoint_123',
      manifest:{outputs:['metrics.json','checkpoints']}},fingerprint=planFingerprint(plan);
    db.prepare('INSERT INTO training_plans(owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at) VALUES(?,?,?,?,?,?)')
      .run('owner',runId,fingerprint,JSON.stringify(plan),2000000000,1);
    const DB={prepare(sql){return {bind(...values){const statement=db.prepare(sql);return {
      async first(){return statement.get(...values);},async all(){return {results:statement.all(...values)};},
      async run(){return statement.run(...values);}};}};}};
    let calls=0;const services={env:{DB},owner:'owner',isConfigured:()=>true,delegate:async()=>{calls++;return {state:'succeeded'};}};
    const status=await handleTrainingTool('training_status',{run_id:runId},services);
    assert.equal(status.blocking_reason,'OWNER_RUNPOD_STATUS_NOT_CONNECTED');
    assert.equal(status.machine_state.cleanup_state,'unknown');
    db.exec(`CREATE TABLE owner_runpod_submissions(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,
      endpoint_id TEXT,state TEXT,provider_job_id TEXT);`);
    db.prepare('INSERT INTO owner_runpod_submissions VALUES(?,?,?,?,?,?)')
      .run(runId,'owner',fingerprint,'endpoint_123','accepted','job_1234');
    Object.assign(services.env,{OWNER_RUNPOD_STATUS_ENABLED:'true',OWNER_RUNPOD_ENDPOINT_ID:'endpoint_123',
      RUNPOD_OWNER_API_KEY:'test-runpod-secret-with-enough-length'});
    const originalFetch=globalThis.fetch;let providerStatus='IN_PROGRESS';
    try {
      globalThis.fetch=async(url,init)=>{
        assert.equal(url,'https://api.runpod.ai/v2/endpoint_123/status/job_1234');
        assert.equal(init.method,'GET');return new Response(JSON.stringify({id:'job_1234',status:providerStatus}));};
      const running=await handleTrainingTool('training_status',{run_id:runId},services);
      assert.equal(running.machine_state.state,'running');assert.equal(running.machine_state.cleanup_state,'unknown');
      assert.equal(JSON.stringify(running).includes('job_1234'),false);
      providerStatus='FAILED';
      const terminal=await handleTrainingTool('training_status',{run_id:runId},services);
      assert.equal(terminal.machine_state.state,'cleanup_pending');
      assert.equal(terminal.machine_state.provider_terminal_state,'failed');
      assert.equal(terminal.machine_state.cleanup_state,'unknown');
      services.env.OWNER_RUNPOD_CANCEL_ENABLED='true';
      const alreadyTerminal=await handleTrainingTool('training_cancel',{run_id:runId},services);
      assert.equal(alreadyTerminal.machine_state.state,'cleanup_pending');
      assert.equal(alreadyTerminal.machine_state.provider_terminal_state,'failed');
      assert.equal(db.prepare('SELECT cancel_requested_at FROM training_plans WHERE id=?').get(runId).cancel_requested_at,null);
    } finally {globalThis.fetch=originalFetch;}
    db.prepare('UPDATE training_plans SET provider_observation_json=?').run(JSON.stringify({state:'running',observed_at:1}));
    services.env.OWNER_RUNPOD_CANCEL_ENABLED='true';
    globalThis.fetch=async(url,init)=>{
      assert.equal(url,'https://api.runpod.ai/v2/endpoint_123/cancel/job_1234');assert.equal(init.method,'POST');
      return new Response(JSON.stringify({id:'job_1234',status:'CANCELLED'}));};
    let cancelled;
    try {cancelled=await handleTrainingTool('training_cancel',{run_id:runId},services);}
    finally {globalThis.fetch=originalFetch;}
    assert.equal(cancelled.machine_state.state,'cancel_requested');
    assert.equal(cancelled.machine_state.provider_terminal_state,'cancelled');
    assert.equal(cancelled.machine_state.cleanup_state,'unknown');assert.equal(calls,0);
    db.prepare('UPDATE training_plans SET cancel_requested_at=NULL,provider_observation_json=?')
      .run(JSON.stringify({state:'running',observed_at:1}));
    const methods=[];
    globalThis.fetch=async(_url,init)=>{methods.push(init.method);
      if(init.method==='POST') throw new Error('lost response');
      return new Response(JSON.stringify({id:'job_1234',status:'CANCELLED'}));};
    try {
      const ambiguous=await handleTrainingTool('training_cancel',{run_id:runId},services);
      assert.equal(ambiguous.machine_state.state,'cancel_requested');
      const recovered=await handleTrainingTool('training_status',{run_id:runId},services);
      assert.equal(recovered.machine_state.state,'cancel_requested');
      assert.equal(recovered.machine_state.provider_terminal_state,'cancelled');
      assert.equal(recovered.machine_state.cleanup_state,'unknown');
      await handleTrainingTool('training_status',{run_id:runId},services);
      assert.deepEqual(methods,['POST','GET']);
    } finally {globalThis.fetch=originalFetch;}
    db.exec(`UPDATE training_plans SET cancel_requested_at=NULL,provider_observation_json='{"state":"running","observed_at":1}';
      ALTER TABLE owner_runpod_submissions ADD COLUMN worker_fingerprint TEXT;
      CREATE TABLE owner_runpod_execution_claims(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,worker_fingerprint TEXT,
        owner_binding_sha256 TEXT,claimed_at INTEGER);
      CREATE TABLE owner_runpod_artifacts(plan_id TEXT,owner_id TEXT,plan_fingerprint TEXT,artifact_id TEXT,path TEXT,
        sha256 TEXT,size_bytes INTEGER,state TEXT);`);
    const digest=value=>createHash('sha256').update(value).digest('hex'),worker='c'.repeat(64),ownerBinding=digest('owner');
    db.prepare('UPDATE owner_runpod_submissions SET worker_fingerprint=?').run(worker);
    db.prepare('INSERT INTO owner_runpod_execution_claims VALUES(?,?,?,?,?,?)').run(runId,'owner',fingerprint,worker,ownerBinding,1);
    const objects=new Map(),artifacts=[];
    for (const [path,text] of [['metrics.json','{"loss":0.5}'],['checkpoints/model.pt','weights']]) {
      const bytes=new TextEncoder().encode(text),artifact_id=digest(path),sha256=digest(bytes);
      artifacts.push({artifact_id,path,sha256,size_bytes:bytes.length});
      db.prepare('INSERT INTO owner_runpod_artifacts VALUES(?,?,?,?,?,?,?,?)')
        .run(runId,'owner',fingerprint,artifact_id,path,sha256,bytes.length,'ready');
      objects.set(`runpod/runs/${runId}/${ownerBinding}/${artifact_id}/${sha256}`,{bytes,artifact_id,sha256});
    }
    let objectAvailable=false;
    services.env.BUCKET={async get(key,{range}){const object=objects.get(key);if(!object || !objectAvailable) return null;
      return {size:object.bytes.length,range,customMetadata:{run_id:runId,owner_binding_sha256:ownerBinding,
        artifact_id:object.artifact_id,sha256:object.sha256},arrayBuffer:async()=>object.bytes.slice(range.offset,range.offset+range.length).buffer};}};
    services.env.OWNER_RUNPOD_RESULT_READ_ENABLED='true';
    globalThis.fetch=async()=>new Response(JSON.stringify({id:'job_1234',status:'COMPLETED',output:{
      state:'completed_gpu_unverified',run_id:runId,plan_fingerprint:worker,exit_code:0,gpu_used:null,cleanup:'unknown',
      artifacts,metrics:{loss:0.5},output:'',output_truncated:false,artifact_transport:'owner_store'}}));
    try {
      const pending=await handleTrainingTool('training_status',{run_id:runId},services);
      assert.equal(pending.machine_state.state,'cleanup_pending');
      assert.equal(pending.machine_state.provider_terminal_state,'completed');
      objectAvailable=true;
      const completed=await handleTrainingTool('training_status',{run_id:runId},services);
      assert.equal(completed.machine_state.state,'completed_gpu_unverified');assert.equal(completed.machine_state.gpu_used,null);
      assert.equal(completed.machine_state.cleanup_state,'unknown');assert.deepEqual(completed.machine_state.metrics.values,{loss:0.5});
      assert.ok(completed.next_allowed_actions.includes('training_checkpoint'));
      assert.ok(completed.next_allowed_actions.includes('training_artifact'));
    } finally {globalThis.fetch=originalFetch;}
  } finally {db.close();}
});

for (const failureCode of ["TRAINING_RUNTIME_LIMIT", "TRAINING_OUTPUT_INVALID", "TRAINING_METRICS_MISSING", "TRAINING_PROCESS_SIGNALED"]) {
test(`owner training ${failureCode} recovers checkpoint only after cleanup and requires assembled hash verification`, async () => {
  const db = new DatabaseSync(":memory:");
  try {
    db.exec(`CREATE TABLE training_plans (
      owner_id TEXT NOT NULL, id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, plan_json TEXT NOT NULL,
      expires_at INTEGER NOT NULL, cancelled_at INTEGER, dispatch_claimed_at INTEGER,
      dispatch_rejection TEXT, cleanup_confirmed_at INTEGER, provider_result_json TEXT, provider_observation_json TEXT, cancel_requested_at INTEGER
    ); CREATE TABLE training_authorizations (
      plan_id TEXT, owner_id TEXT, fingerprint TEXT, authorization_id TEXT, authorization_source TEXT,
      authorization_reference TEXT, decision_record_id TEXT, authorized_by TEXT, control_plane_sha TEXT,
      target_repository TEXT, target_sha TEXT, image_digest TEXT, provider TEXT, provider_resource_id TEXT,
      gpu_count INTEGER, runtime_seconds INTEGER, max_cost_microusd INTEGER, authorized_at INTEGER,
      expires_at INTEGER, consumed_at INTEGER
    );`);
    const runId = "a".repeat(32);
    const plan = { execution_kind: "owner_selected_python", run_id: runId, commit: "c".repeat(40), image_id: "im-12345678" };
    const fingerprint = planFingerprint(plan);
    db.prepare(`INSERT INTO training_plans (owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at)
      VALUES (?,?,?,?,?,?)`).run("owner", runId, fingerprint, JSON.stringify(plan), 2000000000, 1);
    const DB = { prepare(sql) { return { bind(...values) { const statement = db.prepare(sql); return {
      first: async () => statement.get(...values),
      run: async () => { const result = statement.run(...values); return { meta: { changes: Number(result.changes) } }; },
    }; } }; } };
    const bytes = Buffer.from("partial-checkpoint"), sha256 = createHash("sha256").update(bytes).digest("hex");
    let observed = 0;
    const services = { env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async (_env, _owner, tool, args) => {
        if (tool === "training_status") return ++observed === 1
          ? { state: "cleanup_pending", cleanup: "pending" }
          : { state: "failed", cleanup: "confirmed", failure_code: failureCode,
              checkpoint: { filename: "checkpoint.pt", size_bytes: bytes.length, sha256 } };
        assert.equal(args.approved_result.owner, "owner");
        assert.equal(args.approved_result.fingerprint, fingerprint);
        assert.equal(args.approved_result.cleanup, "confirmed");
        assert.equal(args.approved_result.commit, plan.commit);
        assert.equal(args.approved_result.failure_code, failureCode);
        const chunk = bytes.subarray(args.offset, args.offset + args.max_bytes);
        return { state: "succeeded", checkpoint_chunk: { offset: args.offset, data: chunk.toString("base64"),
          next_offset: args.offset + chunk.length, eof: args.offset + chunk.length === bytes.length,
          size_bytes: bytes.length, sha256 } };
      } };
    assert.equal((await handleTrainingTool("training_status", { run_id: runId }, services)).machine_state.cleanup_state, "unknown");
    await assert.rejects(handleTrainingTool("training_checkpoint", { run_id: runId, offset: 0, max_bytes: 8 }, services),
      { message: "RESULT_NOT_READY" });
    const terminal = await handleTrainingTool("training_status", { run_id: runId }, services);
    assert.equal(terminal.machine_state.state, "failed");
    assert.equal(terminal.machine_state.cleanup_state, "confirmed");
    if (failureCode === 'TRAINING_RUNTIME_LIMIT') {
      const result = await dispatchMcpTool('experiment_artifact',
        {run_id:runId,artifact_id:'checkpoint',offset:0,max_bytes:8}, new Request('https://site.invalid/mcp'),
        {DB},{},{owner_id:'owner'},{trainingAdapterConfigured:()=>true,trainingDelegate:services.delegate});
      assert.equal(result.machine_state.artifact_id,'checkpoint');
      assert.equal(result.machine_state.checkpoint_completeness,'unknown');
      assert.equal(result.machine_state.integrity,'unverified_until_full_file_sha256_matches');
      assert.deepEqual(result.next_allowed_actions,['experiment_artifact']);
    }
    const pieces = [];
    for (let offset = 0; offset < bytes.length;) {
      const response = await handleTrainingTool("training_checkpoint", { run_id: runId, offset, max_bytes: 8,
        approved_result: { owner: "attacker" } }, services);
      assert.equal(response.machine_state.integrity, "unverified_until_full_file_sha256_matches");
      assert.equal(response.machine_state.checkpoint_completeness, "unknown");
      pieces.push(Buffer.from(response.machine_state.data, "base64"));
      offset = response.machine_state.next_offset;
    }
    assert.equal(createHash("sha256").update(Buffer.concat(pieces)).digest("hex"), sha256);
    const corrupted = Buffer.from(Buffer.concat(pieces));
    corrupted[0] ^= 1;
    assert.notEqual(createHash("sha256").update(corrupted).digest("hex"), sha256);
    await assert.rejects(handleTrainingTool("training_checkpoint", { run_id: runId, offset: 0, max_bytes: 8 },
      { ...services, owner: "other" }), { message: "RUN_NOT_FOUND" });
  } finally { db.close(); }
});
}

test("missing owner-training adapter journal stays uncertain and cannot resubmit", async () => {
  const runId = "a".repeat(32);
  const plan = { execution_kind: "owner_selected_python", run_id: runId };
  const fingerprint = planFingerprint(plan);
  const row = {
    fingerprint,
    plan_json: JSON.stringify(plan),
    expires_at: Math.floor(Date.now() / 1000) + 600,
    cancelled_at: null,
    dispatch_claimed_at: Math.floor(Date.now() / 1000) - 1,
    dispatch_rejection: null,
    cleanup_confirmed_at: null,
  };
  const env = { MAP_TRAINING_ADMISSION_ENABLED: "true", DB: {
    prepare(sql) {
      return { bind() { return { first: async () => {
        if (sql.includes("FROM training_plans")) return row;
        if (sql.includes("FROM training_authorizations")) return null;
        throw new Error(`unexpected query: ${sql}`);
      }, run: async () => ({ meta: { changes: sql.includes("provider_observation_json") ? 1 : 0 } }) }; } };
    },
  } };
  const delegatedCalls = [];
  const delegate = async (_env, _owner, tool, args) => {
    delegatedCalls.push({ tool, args });
    return { state: "not_found" };
  };
  const services = { env, owner: "owner", delegate, isConfigured: () => true,
    getSourceToken: async () => null };

  const status = await handleTrainingTool("training_status", { run_id: runId }, services);
  assert.equal(status.machine_state.state, "uncertain");
  assert.equal(status.machine_state.provider_resource_created, "unknown");
  assert.equal(status.machine_state.cleanup_state, "unknown");
  assert.equal(status.blocking_reason, "SUBMISSION_OUTCOME_UNCONFIRMED");
  assert.match(status.human_summary, /二重実行を避けて同じrunの照合/);
  assert.deepEqual(status.next_allowed_actions, ["training_status"]);

  const cancel = await handleTrainingTool("training_cancel", { run_id: runId }, services);
  assert.equal(cancel.machine_state.state, "uncertain");
  assert.equal(cancel.machine_state.provider_resource_created, "unknown");
  assert.equal(cancel.machine_state.cleanup_state, "unknown");
  assert.equal(cancel.blocking_reason, "SUBMISSION_OUTCOME_UNCONFIRMED");

  const repeatedSubmit = await handleTrainingTool("training_submit", {
    run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan,
  }, services);
  assert.equal(repeatedSubmit.machine_state.state, "dispatching");
  assert.deepEqual(delegatedCalls, [
    { tool: "training_status", args: { run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan } },
    { tool: "training_cancel", args: { run_id: runId, plan_fingerprint: fingerprint, approved_plan: plan } },
  ]);
});

test("checkpoint read during dispatching still warns that it may be partial", async () => {
  const runId = "a".repeat(32), plan = { execution_kind: "owner_selected_python", run_id: runId }, fingerprint=planFingerprint(plan);
  const row = { fingerprint, plan_json: JSON.stringify(plan),
    expires_at: 2000000000, cancelled_at: null, dispatch_claimed_at: 1, dispatch_rejection: null,
    cleanup_confirmed_at: null, provider_result_json: null, provider_observation_json: null };
  const env = { DB: { prepare(sql) { return { bind() { return {
    first: async () => sql.includes("FROM training_plans") ? row : null,
  }; } }; } } };
  const response = await handleTrainingTool("training_checkpoint", { run_id: runId, offset: 0, max_bytes: 8 }, {
    env, owner: "owner", isConfigured: () => true,
    delegate: async () => ({ state: "succeeded", checkpoint_chunk: { data: "YQ==", offset: 0, eof: true } }),
  });
  assert.equal(response.machine_state.checkpoint_completeness, "unknown");
  assert.match(response.human_summary, /部分保存/);
});

test("a durable terminal training result survives adapter journal loss", async () => {
  const runId = "c".repeat(32);
  const fingerprint = "d".repeat(64);
  const providerResult = { state: "succeeded", cleanup: "confirmed", gpu_used: true,
    exit_code: 0, checkpoint: { filename: "checkpoint.pt", size_bytes: 10, sha256: "e".repeat(64) },
    artifacts: [] };
  const row = { fingerprint, plan_json: JSON.stringify({ execution_kind: "owner_selected_python", run_id: runId }),
    expires_at: 1, cancelled_at: null, dispatch_claimed_at: 2, dispatch_rejection: null,
    cleanup_confirmed_at: 5, provider_result_json: JSON.stringify(providerResult) };
  const env = { DB: { prepare(sql) { return { bind(...values) { return {
    first: async () => sql.includes("FROM training_plans") ? row : null,
    run: async () => ({ meta: { changes: 0 } }),
  }; } }; } } };
  let delegateCalls = 0;
  const response = await handleTrainingTool("training_status", { run_id: runId }, {
    env, owner: "owner", delegate: async () => { delegateCalls++; throw new Error("must use D1 result"); },
    isConfigured: () => false,
  });
  assert.equal(response.machine_state.state, "succeeded");
  assert.equal(response.machine_state.gpu_used, true);
  assert.equal(delegateCalls, 0);

});

test("MAP terminal status persists the adapter cleanup_state and native checkpoint result", async () => {
  const db = new DatabaseSync(":memory:");
  try {
    db.exec(`CREATE TABLE training_plans (
      owner_id TEXT NOT NULL, id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, plan_json TEXT NOT NULL,
      expires_at INTEGER NOT NULL, cancelled_at INTEGER, dispatch_claimed_at INTEGER,
      dispatch_rejection TEXT, cleanup_confirmed_at INTEGER, provider_result_json TEXT, provider_observation_json TEXT, cancel_requested_at INTEGER
    );
    CREATE TABLE training_authorizations (
      plan_id TEXT, owner_id TEXT, fingerprint TEXT, authorization_id TEXT, authorization_source TEXT,
      authorization_reference TEXT, decision_record_id TEXT, authorized_by TEXT, control_plane_sha TEXT,
      target_repository TEXT, target_sha TEXT, image_digest TEXT, provider TEXT, provider_resource_id TEXT,
      gpu_count INTEGER, runtime_seconds INTEGER, max_cost_microusd INTEGER, authorized_at INTEGER,
      expires_at INTEGER, consumed_at INTEGER
    );`);
    const runId = "a".repeat(32);
    const plan={ execution_kind: "map_training" }, fingerprint=planFingerprint(plan);
    db.prepare(`INSERT INTO training_plans
      (owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at)
      VALUES (?,?,?,?,?,?)`).run("owner", runId, fingerprint,
        JSON.stringify(plan), Math.floor(Date.now() / 1000) + 300, 1);
    const DB = { prepare(sql) { return { bind(...values) { const statement = db.prepare(sql); return {
      first: async () => statement.get(...values),
      run: async () => { const result = statement.run(...values); return { meta: { changes: Number(result.changes) } }; },
    }; } }; } };
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => ({ state: "succeeded", cleanup_state: "confirmed", gpu_used: true,
        steps: 100, dataset: "papers", run_name: "map44m", source_sha: "c".repeat(40),
        image_digest: "sha256:" + "d".repeat(64),
        checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) } }),
    });
    assert.equal(response.machine_state.state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "confirmed");
    const stored = db.prepare("SELECT provider_result_json,cleanup_confirmed_at,provider_observation_json FROM training_plans WHERE id=?")
      .get(runId);
    assert.equal(stored.cleanup_confirmed_at > 0, true);
    assert.deepEqual(JSON.parse(stored.provider_result_json), {
      state: "succeeded", execution_kind: "map_training", gpu_used: true,
      steps: 100, dataset: "papers", run_name: "map44m", source_sha: "c".repeat(40),
      image_digest: "sha256:" + "d".repeat(64),
      checkpoint: { filename: "step-000000100-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) },
    });
  } finally { db.close(); }
});

test("provider success is durable while cleanup remains unconfirmed", async () => {
  const db = new DatabaseSync(":memory:");
  try {
    db.exec(`CREATE TABLE training_plans (
      owner_id TEXT NOT NULL, id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, plan_json TEXT NOT NULL,
      expires_at INTEGER NOT NULL, cancelled_at INTEGER, dispatch_claimed_at INTEGER,
      dispatch_rejection TEXT, cleanup_confirmed_at INTEGER, provider_result_json TEXT,
      provider_observation_json TEXT, cancel_requested_at INTEGER
    );
    CREATE TABLE training_authorizations (
      plan_id TEXT, owner_id TEXT, fingerprint TEXT, authorization_id TEXT, authorization_source TEXT,
      authorization_reference TEXT, decision_record_id TEXT, authorized_by TEXT, control_plane_sha TEXT,
      target_repository TEXT, target_sha TEXT, image_digest TEXT, provider TEXT, provider_resource_id TEXT,
      gpu_count INTEGER, runtime_seconds INTEGER, max_cost_microusd INTEGER, authorized_at INTEGER,
      expires_at INTEGER, consumed_at INTEGER
    );`);
    const runId = "9".repeat(32);
    const plan={ execution_kind: "map_training", run_id: runId }, fingerprint=planFingerprint(plan);
    db.prepare(`INSERT INTO training_plans
      (owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at)
      VALUES (?,?,?,?,?,?)`).run("owner", runId, fingerprint,
        JSON.stringify(plan), Math.floor(Date.now() / 1000) + 300, 1);
    const DB = { prepare(sql) { return { bind(...values) { const statement = db.prepare(sql); return {
      first: async () => statement.get(...values),
      run: async () => { const result = statement.run(...values); return { meta: { changes: Number(result.changes) } }; },
    }; } }; } };
    const response = await handleTrainingTool("training_status", { run_id: runId }, {
      env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async () => ({ state: "succeeded", cleanup_state: "unknown", gpu_used: true,
        steps: 10, source_sha: "c".repeat(40), image_digest: "sha256:" + "d".repeat(64),
        checkpoint: { filename: "step-000000010-abcdef12.pt", size_bytes: 2048, sha256: "e".repeat(64) } }),
    });
    assert.equal(response.machine_state.state, "succeeded");
    assert.equal(response.machine_state.cleanup_state, "unknown");
    assert.ok(response.next_allowed_actions.includes("training_status"));
    const stored = db.prepare(`SELECT provider_result_json, cleanup_confirmed_at, provider_observation_json
      FROM training_plans WHERE id=?`).get(runId);
    assert.equal(JSON.parse(stored.provider_result_json).state, "succeeded");
    assert.equal(stored.cleanup_confirmed_at, null);
    assert.equal(JSON.parse(stored.provider_observation_json).state, "succeeded");
  } finally { db.close(); }
});

test("MAP runtime-limit failures keep one checkpoint-recovery action available", async () => {
  const db = new DatabaseSync(":memory:");
  try {
    db.exec(`CREATE TABLE training_plans (
      owner_id TEXT NOT NULL, id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, plan_json TEXT NOT NULL,
      expires_at INTEGER NOT NULL, cancelled_at INTEGER, dispatch_claimed_at INTEGER,
      dispatch_rejection TEXT, cleanup_confirmed_at INTEGER, provider_result_json TEXT, provider_observation_json TEXT, cancel_requested_at INTEGER
    );
    CREATE TABLE training_authorizations (
      plan_id TEXT, owner_id TEXT, fingerprint TEXT, authorization_id TEXT, authorization_source TEXT,
      authorization_reference TEXT, decision_record_id TEXT, authorized_by TEXT, control_plane_sha TEXT,
      target_repository TEXT, target_sha TEXT, image_digest TEXT, provider TEXT, provider_resource_id TEXT,
      gpu_count INTEGER, runtime_seconds INTEGER, max_cost_microusd INTEGER, authorized_at INTEGER,
      expires_at INTEGER, consumed_at INTEGER
    );`);
    const runId = "f".repeat(32);
    const plan = { execution_kind: "map_training", run_id: runId };
    const fingerprint = planFingerprint(plan);
    const result = { state: "failed", cleanup: "confirmed", failure_code: "TRAINING_RUNTIME_LIMIT" };
    db.prepare(`INSERT INTO training_plans
      (owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at,cleanup_confirmed_at,provider_result_json)
      VALUES (?,?,?,?,?,?,?,?)`).run("owner", runId, fingerprint, JSON.stringify(plan),
        Math.floor(Date.now() / 1000) + 300, 1, 2, JSON.stringify(result));
    const DB = { prepare(sql) { return { bind(...values) { const statement = db.prepare(sql); return {
      first: async () => statement.get(...values),
      run: async () => { const stored = statement.run(...values); return { meta: { changes: Number(stored.changes) } }; },
    }; } }; } };
    const calls = [];
    const services = { env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async (_env, _owner, tool, args) => {
        calls.push({ tool, args });
        return { state: "succeeded", checkpoint_chunk: { offset: 0, eof: true, data_base64: "YQ==" } };
      } };
    const status = await handleTrainingTool("training_status", { run_id: runId }, services);
    assert.equal(status.machine_state.state, "failed");
    assert.deepEqual(status.next_allowed_actions, ["training_checkpoint"]);
    const checkpoint = await handleTrainingTool("training_checkpoint", { run_id: runId,
      offset: 0, max_bytes: 1024 }, services);
    assert.equal(checkpoint.machine_state.eof, true);
    assert.equal(calls.length, 1);
    assert.equal(calls[0].tool, "training_checkpoint");
    assert.deepEqual(calls[0].args.approved_plan, { ...plan, run_id: runId });
  } finally { db.close(); }
});

test("artifact chunks require assembled SHA-256 verification", async () => {
  const runId = 'a'.repeat(32);
  const plan = { execution_kind: 'owner_selected_python', run_id: runId, commit: 'c'.repeat(40), image_id: 'im-12345678' };
  const fingerprint = planFingerprint(plan);
  const row = { fingerprint, plan_json: JSON.stringify(plan), expires_at: 2000000000, cancelled_at: null,
    dispatch_claimed_at: 1, dispatch_rejection: null, cleanup_confirmed_at: 2,
    provider_result_json: JSON.stringify({state:'succeeded', checkpoint:{filename:'checkpoint.pt',size_bytes:5,sha256:'d'.repeat(64)}, artifacts:[]}),
    provider_observation_json: null };
  const DB = { prepare(sql) { return { bind() { return { first: async () => {
    if (sql.includes('FROM training_plans')) return row;
    if (sql.includes('FROM training_authorizations')) return null;
    throw new Error('unexpected query');
  } }; } }; } };
  const response = await handleTrainingTool('training_artifact',
    {run_id:runId,artifact_id:'e'.repeat(64),offset:0,max_bytes:5}, {
      env:{DB}, owner:'owner', isConfigured:()=>true,
      delegate:async()=>({state:'succeeded',artifact_chunk:{data:'aGVsbG8=',eof:true,sha256:'f'.repeat(64)}})
    });
  assert.equal(response.machine_state.integrity, 'unverified_until_full_file_sha256_matches');
  assert.match(response.human_summary, /SHA-256/);
});

test("cancel intent survives provider failure and forces future status to cancel, not advance", async () => {
  const db = new DatabaseSync(":memory:");
  try {
    db.exec(`CREATE TABLE training_plans (
      owner_id TEXT NOT NULL, id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, plan_json TEXT NOT NULL,
      expires_at INTEGER NOT NULL, cancelled_at INTEGER, dispatch_claimed_at INTEGER,
      dispatch_rejection TEXT, cleanup_confirmed_at INTEGER, provider_result_json TEXT,
      provider_observation_json TEXT, cancel_requested_at INTEGER, registration_id TEXT, created_at INTEGER
    ); CREATE TABLE training_authorizations (
      plan_id TEXT, owner_id TEXT, fingerprint TEXT, authorization_id TEXT, authorization_source TEXT,
      authorization_reference TEXT, decision_record_id TEXT, authorized_by TEXT, control_plane_sha TEXT,
      target_repository TEXT, target_sha TEXT, image_digest TEXT, provider TEXT, provider_resource_id TEXT,
      gpu_count INTEGER, runtime_seconds INTEGER, max_cost_microusd INTEGER, authorized_at INTEGER,
      expires_at INTEGER, consumed_at INTEGER
    ); CREATE TABLE training_registrations(id TEXT, owner_id TEXT, repository TEXT, source_sha TEXT,
      created_at INTEGER, execution_kind TEXT);
    CREATE TABLE training_execution_specs(id TEXT, owner_id TEXT, registration_id TEXT, spec_json TEXT, created_at INTEGER);`);
    const run = "a".repeat(32), plan={execution_kind:"owner_selected_python",run_id:run}, fp=planFingerprint(plan);
    db.prepare(`INSERT INTO training_plans (owner_id,id,fingerprint,plan_json,expires_at,dispatch_claimed_at)
      VALUES (?,?,?,?,?,?)`).run("owner",run,fp,JSON.stringify(plan),2000000000,1);
    db.prepare("INSERT INTO training_registrations VALUES (?,?,?,?,?,?)")
      .run("reg", "owner", "owner/project", "c".repeat(40), 1, "owner_selected_python");
    db.prepare("UPDATE training_plans SET registration_id=? WHERE id=?").run("reg", run);
    const DB = { prepare(sql) { return { bind(...values) { const statement = db.prepare(sql); return {
      first: async () => statement.get(...values),
      all: async () => ({ results: statement.all(...values) }),
      run: async () => ({ meta: { changes: Number(statement.run(...values).changes) } }),
    }; } }; } };
    const attempted = [];
    const services = { env: { DB }, owner: "owner", isConfigured: () => true,
      delegate: async (_env,_owner,tool) => {
        attempted.push(tool);
        if (attempted.length === 1) throw new Error("provider unavailable");
        return {state:"not_found"};
      } };
    await assert.rejects(handleTrainingTool("training_cancel", {run_id:run}, { ...services, owner: "other" }),
      { message: "RUN_NOT_FOUND" });
    assert.equal(db.prepare("SELECT cancel_requested_at FROM training_plans WHERE id=?").get(run).cancel_requested_at, null);
    await assert.rejects(handleTrainingTool("training_cancel", {run_id:run}, services));
    assert.ok(db.prepare("SELECT cancel_requested_at FROM training_plans WHERE id=?").get(run).cancel_requested_at);
    const after = await handleTrainingTool("training_status", {run_id:run}, services);
    assert.deepEqual(attempted, ["training_cancel", "training_cancel"]);
    assert.equal(after.machine_state.state, "cancel_requested");
    assert.equal(after.machine_state.cleanup_state, "unknown");
    assert.equal(after.blocking_reason, "SUBMISSION_OUTCOME_UNCONFIRMED");
    const listing = await listTrainingSources(DB, "owner");
    assert.equal(listing.machine_state.runs[0].state, "cancel_requested");
    assert.equal(listing.machine_state.runs[0].cleanup_state, "unknown");
  } finally { db.close(); }
});
