import assert from "node:assert/strict";
import test from "node:test";
import worker from "./index.js";
import { listExperiments } from "./experiment_list.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";
import { createMigratedSitesDatabase } from "../test-support/migrated_sites_database.js";
import { providerAdapterTestPlan } from "./provider_adapter_plan.fixture.test.js";
import { WORKLOADS } from "./workload_registry.js";
import { GOOGLE_COLAB_WORKLOAD, validGoogleColabApprovedPlan } from "./retired_colab_history.js";

const sourceSha = "b".repeat(40);
const imageDigest = `sha256:${"a".repeat(64)}`;

function sqliteListEnvironment() {
  const migrated = createMigratedSitesDatabase();
  return { sqlite: migrated.sqlite, close: migrated.close, env: { DB: migrated.DB } };
}

function readModelEnvironment() {
  return {
    GPU_CONTROL_ALLOWED_USER_IDS: "test-owner",
    DB: { prepare() { throw new Error("each read-model case must declare its query result"); } },
  };
}

function retiredColabPlan() {
  return { schema_version: 2, workload: GOOGLE_COLAB_WORKLOAD, provider: "google_colab",
    repository: "unjuno/example-model", source_sha: "a".repeat(40),
    manifest_path: ".gpu-control/experiment.json", manifest_sha256: "b".repeat(64),
    dependencies_lock_sha256: "c".repeat(64),
    manifest: { schema_version: 1, task: "train", entrypoint: "train.py", python_version: "3.11",
      dependencies_lock: "requirements.lock", gpu_profiles: ["T4"], outputs: ["checkpoints", "metrics.json"] },
    runtime_seconds: 60, runtime_spec: { variant: "VARIANT_GPU", accelerator: "T4", shape: "SHAPE_STANDARD" },
    cost_classification: "QUOTA_UNKNOWN", known_cost_usd: null, max_cost_usd: null,
    positive_compute_units_attestation_required: true, positive_compute_units_verified: false,
    paid_fallback_allowed: false, automatic_top_up_allowed: false, network_egress: "unrestricted",
    private_data_allowed: false, provider_credentials_allowed: false, runtime_deletion_authorized_by_submit: true };
}

test("a non-owner Site identity cannot read an owned run status or result", async () => {
  const runId = "8".repeat(32);
  const privateMarker = "owner-private-result-marker";
  const row = {
    id: runId, state: "succeeded", created_at: 1, updated_at: 2,
    result_json: JSON.stringify({ output: privateMarker }), failure_code: null,
    cleanup_state: "confirmed", cancel_requested: 0, result_artifact_id: null,
    result_artifact_sha256: null, result_artifact_size: null,
    workload: "tiny-stories-inference-v1", repository: "Unjuno/gpu-control",
    source_sha: sourceSha, image_digest: imageDigest,
    parameters_json: JSON.stringify({ prompt: "private", max_new_tokens: 1, seed: 1 }),
  };
  const env = readModelEnvironment();
  let databaseQueries = 0;
  env.GPU_CONTROL_ALLOWED_USER_IDS = "test-owner";
  env.DB.prepare = (sql) => {
    databaseQueries++;
    return { bind(run, owner) { return { async first() {
      assert.match(sql, /r\.owner_id = \?/);
      assert.equal(run, runId);
      return owner === "test-owner" ? row : null;
    } }; } };
  };

  for (const name of ["experiment_status", "experiment_result"]) {
    const response = await callMcpTool(worker, env, "different-owner", name, { run_id: runId });
    assert.equal(response.status, 403);
    assert.equal(await response.text(), "");
  }
  assert.equal(databaseQueries, 0, "unconfigured identity is denied before D1 reads");
  assert.equal(row.result_json.includes(privateMarker), true);
});

test("experiment_list queries only the configured owner's run metadata", async () => {
  const env = readModelEnvironment();
  env.GPU_CONTROL_ALLOWED_USER_IDS = "test-owner";
  env.DB.prepare = (sql) => ({ bind(...values) { return { async all() {
    assert.match(sql, /WHERE/);
    assert.equal(values[sql.includes("FROM gateway_delegated_plans") ? 1 : 0], "test-owner");
    return { results: [] };
  } }; } });

  const response = await callMcpTool(worker, env, "test-owner", "experiment_list", {});
  const rpc = await response.json();
  assert.equal(rpc.result.isError, false);
  assert.deepEqual(JSON.parse(rpc.result.content[0].text).machine_state.experiments, []);
});

test("experiment_list labels historical Runner records separately from Modal and unknown provenance", async () => {
  const env = readModelEnvironment();
  const localRunId = "1".repeat(32);
  const modalRunId = "2".repeat(32);
  const results = [
    { run_id: localRunId, state: "succeeded", created_at: 1, updated_at: 2, workload: "tiny-stories-inference-v1",
      repository: "Unjuno/gpu-control", source_sha: sourceSha, image_digest: imageDigest, lease_id: null,
      cleanup_receipt_json: JSON.stringify({ absent: true, container_id: "a".repeat(64),
        container_name: `gpu-control-${localRunId}`, image_digest: imageDigest, lease_id: "b".repeat(32), run_id: localRunId }) },
    { run_id: modalRunId, state: "failed", created_at: 3, updated_at: 4, workload: "tiny-stories-inference-v1",
      repository: "Unjuno/gpu-control", source_sha: sourceSha, image_digest: imageDigest,
      lease_id: "sb-01ABCDEF", cleanup_receipt_json: null },
    { run_id: "3".repeat(32), state: "succeeded", created_at: 5, updated_at: 6, workload: "tiny-stories-inference-v1",
      repository: "Unjuno/gpu-control", source_sha: sourceSha, image_digest: imageDigest,
      lease_id: null, cleanup_receipt_json: null },
  ];
  env.DB.prepare = (sql) => ({ bind(...values) { return { async all() {
    assert.equal(values[sql.includes("FROM gateway_delegated_plans") ? 1 : 0], "test-owner");
    return { results: sql.includes("FROM runs r") ? results.map((row) => ({ ...row,
      provider: row.run_id === modalRunId ? "modal_cpu" : "unknown",
      result_json: row.run_id === "3".repeat(32) ? JSON.stringify({ loss: 1 }) : null,
      result_artifact_id: null, cleanup_state: row.run_id === modalRunId ? "confirmed" : "unknown" })) : [] };
  } }; } });

  const response = await callMcpTool(worker, env, "test-owner", "experiment_list", {});
  const rpc = await response.json();
  const runs = JSON.parse(rpc.result.content[0].text).machine_state.experiments;
  assert.deepEqual(runs.map((run) => [run.run_id, run.execution_origin]), [
    ["3".repeat(32), "unknown"], [modalRunId, "modal_sandbox"], [localRunId, "retired_local_runner"],
  ]);
  assert.equal(JSON.stringify(runs).includes("container_id"), false, "raw cleanup receipts stay private");
  assert.equal(runs.find((run) => run.run_id === modalRunId).cleanup_state, "confirmed");
  assert.equal(runs.find((run) => run.run_id === "3".repeat(32)).result_available, false,
    "stored result bytes do not become available until cleanup is confirmed");
});

test("experiment_list includes owner-bound delegated provider runs from D1", async () => {
  const env = readModelEnvironment();
  env.PROVIDER_ADAPTER_URL = "https://unjuno--gpu-control-provider-adapter-provider-adapter-api.us-east.modal.run";
  env.PROVIDER_ADAPTER_KEY_ID = "sites-v1";
  env.PROVIDER_ADAPTER_HMAC_KEY_B64 = Buffer.alloc(32, 7).toString("base64");
  env.PROVIDER_ADAPTER_PROXY_TOKEN_ID = "wk-adaptertest123";
  env.PROVIDER_ADAPTER_PROXY_TOKEN_SECRET = "ws-adaptertestsecret123";
  const plan = providerAdapterTestPlan();
  env.DB.prepare = (sql) => ({ bind(...values) { return { async all() {
    assert.equal(values[sql.includes("FROM gateway_delegated_plans") ? 1 : 0], "test-owner");
    if (sql.includes("FROM runs r")) return { results: [] };
    if (sql.includes("FROM gateway_delegated_plans")) return { results: [
      { run_id: "7".repeat(32), plan_state: "submitted", provider_state: "succeeded", projected_state: "succeeded",
        created_at: 20, updated_at: 30, workload: "orbitune-kaggle-100-step-v1", terminal_at: 25,
        provider_response_json: JSON.stringify({ machine_state: { state: "succeeded", cleanup_state: "confirmed", result: { steps: 100 } } }),
        approved_plan_json: JSON.stringify(plan) },
      { run_id: "6".repeat(32), plan_state: "submitted", provider_state: "succeeded", projected_state: "succeeded",
        created_at: 19, updated_at: 30, workload: "orbitune-kaggle-100-step-v1", terminal_at: 24,
        provider_response_json: JSON.stringify({ machine_state: { state: "succeeded", cleanup_state: "pending", result: { steps: 100 } } }),
        approved_plan_json: JSON.stringify(plan) },
      { run_id: "5".repeat(32), plan_state: "submitted", provider_state: "running", projected_state: "running",
        created_at: 18, updated_at: 30, workload: "orbitune-kaggle-100-step-v1", terminal_at: null,
        provider_response_json: JSON.stringify({ machine_state: { state: "running", cleanup_state: "confirmed", result: { steps: 100 } } }),
        approved_plan_json: JSON.stringify(plan) },
    ] };
    throw new Error(`unexpected list query: ${sql}`);
  } }; } });

  const response = await callMcpTool(worker, env, "test-owner", "experiment_list", {});
  const value = JSON.parse((await response.json()).result.content[0].text);
  assert.equal(value.machine_state.experiments.length, 3);
  assert.deepEqual(value.machine_state.experiments[0], {
    run_id: "7".repeat(32), state: "succeeded", created_at: 20, updated_at: 30,
    workload: WORKLOADS.kaggle_training.id, repository: WORKLOADS.kaggle_training.repository,
    source_sha: WORKLOADS.kaggle_training.source_sha,
    image_digest: "sha256:09742cdf89ec6646e0a227bfd88252aed7b7a44a854899d8bd3eea8da6a9f8bd",
    provider: "kaggle", execution_origin: "kaggle", finished_at: 25,
    result_available: true, cleanup_state: "confirmed",
  });
  assert.equal(value.machine_state.experiments[1].run_id, "6".repeat(32));
  assert.equal(value.machine_state.experiments[1].result_available, false);
  assert.equal(value.machine_state.experiments[1].cleanup_state, "pending");
  assert.equal(value.machine_state.experiments[2].run_id, "5".repeat(32));
  assert.equal(value.machine_state.experiments[2].result_available, false,
    "cleanup evidence alone does not make a running result available");
});

test("conflicting cleanup evidence never makes a delegated result available", async () => {
  const env = readModelEnvironment();
  const plan = providerAdapterTestPlan();
  const runId = "4".repeat(32);
  env.DB.prepare = (sql) => ({ bind(...values) { return { async all() {
    assert.equal(values[sql.includes("FROM gateway_delegated_plans") ? 1 : 0], "test-owner");
    if (sql.includes("FROM runs r")) return { results: [] };
    if (sql.includes("FROM gateway_delegated_plans")) return { results: [{
      run_id: runId, plan_state: "submitted", provider_state: "succeeded", projected_state: "succeeded",
      created_at: 20, updated_at: 30, workload: plan.workload, terminal_at: 25,
      provider_response_json: JSON.stringify({
        result: { cleanup_state: "pending" },
        machine_state: { state: "succeeded", result: { cleanup_state: "confirmed", metrics: { loss: 0.1 } } },
      }),
      approved_plan_json: JSON.stringify(plan),
    }] };
    throw new Error(`unexpected list query: ${sql}`);
  } }; } });

  const result = await listExperiments(env, "test-owner", {});
  assert.equal(result.experiments[0].cleanup_state, "unknown");
  assert.equal(result.experiments[0].result_available, false);
});

test("experiment_list marks a legacy Colab result available only after cleanup confirmation", async () => {
  const { sqlite, env } = sqliteListEnvironment();
  const plan = retiredColabPlan();
  assert.equal(validGoogleColabApprovedPlan(plan), true);
  const insert = sqlite.prepare(`INSERT INTO gateway_delegated_plans
    (id, owner_id, idempotency_key, fingerprint, workload, approved_plan_json, state,
      created_at, expires_at, submit_attempted_at, provider_state, provider_response_json,
      terminal_at, updated_at)
    VALUES (?, 'test-owner', ?, ?, ?, ?, 'submitted', ?, ?, ?, 'succeeded', ?, ?, ?)`);
  for (const [suffix, cleanup] of [["1", "confirmed"], ["2", "unknown"]]) {
    const runId = suffix.padStart(32, "0");
    const response = { schema_version: 2, status: "ok", machine_state: {
      run_id: runId, provider: "google_colab", workload: GOOGLE_COLAB_WORKLOAD,
      state: "succeeded", cleanup_state: cleanup, metrics: { steps: 100 }, artifacts: [],
    } };
    insert.run(runId, `colab-${suffix}`, "d".repeat(64), GOOGLE_COLAB_WORKLOAD,
      JSON.stringify(plan), 10, 100, 11, JSON.stringify(response), 12, 12);
  }
  try {
    const result = await listExperiments(env, "test-owner", { provider: "google_colab" });
    assert.deepEqual(result.experiments.map((run) => [run.run_id.at(-1), run.result_available, run.cleanup_state]), [
      ["2", false, "unknown"], ["1", true, "confirmed"],
    ]);
  } finally { sqlite.close(); }
});

test("experiment_list reports pre-submit cancellation cleanup and terminal time", async () => {
  const env = readModelEnvironment();
  const plan = providerAdapterTestPlan("kaggle_training", { runtime_seconds: 1800 });
  env.DB.prepare = (sql) => ({ bind(...values) { return { async all() {
    assert.equal(values[sql.includes("FROM gateway_delegated_plans") ? 1 : 0], "test-owner");
    if (sql.includes("FROM runs r")) return { results: [] };
    if (sql.includes("FROM gateway_delegated_plans")) return { results: [{
      run_id: "9".repeat(32), plan_state: "prepared", projected_state: "cancelled", cancelled_at: 120,
      submit_attempted_at: null, provider_state: null, provider_response_json: null,
      terminal_at: null, created_at: 100, updated_at: 120, workload: plan.workload,
      source_run_id: null, approved_plan_json: JSON.stringify(plan), expires_at: 400,
    }] };
    throw new Error(`unexpected list query: ${sql}`);
  } }; } });

  const response = await callMcpTool(worker, env, "test-owner", "experiment_list", {});
  const value = JSON.parse((await response.json()).result.content[0].text);
  assert.deepEqual(value.machine_state.experiments[0], {
    run_id: "9".repeat(32), state: "cancelled", created_at: 100, updated_at: 120,
    workload: "orbitune-kaggle-100-step-v1", repository: "Unjuno/orbitune",
    source_sha: plan.source_sha, image_digest: plan.image_digest, provider: "kaggle",
    execution_origin: "kaggle", finished_at: 120, result_available: false,
    cleanup_state: "confirmed",
  });
});

test("experiment_list filters before returning a bounded cursor page", async () => {
  const env = readModelEnvironment();
  const rows = [
    { run_id: "8".repeat(32), state: "succeeded", created_at: 20, updated_at: 99, completed_at: 21,
      cleanup_state: "confirmed", result_json: JSON.stringify({ loss: 1 }), result_artifact_id: null,
      provider: "kaggle", workload: WORKLOADS.kaggle_training.id,
      repository: WORKLOADS.kaggle_training.repository,
      source_sha: WORKLOADS.kaggle_training.source_sha, image_digest: "sha256:" + "a".repeat(64),
      lease_id: null, cleanup_receipt_json: null },
    { run_id: "7".repeat(32), state: "succeeded", created_at: 10, updated_at: 100, completed_at: 11,
      cleanup_state: "confirmed", result_json: null, result_artifact_id: "artifact-1",
      provider: "kaggle", workload: WORKLOADS.kaggle_training.id,
      repository: WORKLOADS.kaggle_training.repository,
      source_sha: WORKLOADS.kaggle_training.source_sha, image_digest: "sha256:" + "a".repeat(64),
      lease_id: null, cleanup_receipt_json: null },
  ];
  env.DB.prepare = (sql) => ({ bind(...values) { return { async all() {
    assert.ok(values.includes("orbitune-kaggle-100-step-v1"));
    assert.ok(values.includes("kaggle"));
    assert.ok(values.includes("succeeded"));
    return { results: sql.includes("FROM runs r") ? rows : [] };
  } }; } });
  const response = await callMcpTool(worker, env, "test-owner", "experiment_list", {
    workload: "orbitune-kaggle-100-step-v1", provider: "kaggle", state: "succeeded", limit: 1,
  });
  const value = JSON.parse((await response.json()).result.content[0].text).machine_state;
  assert.equal(value.experiments.length, 1);
  assert.equal(value.experiments[0].run_id, "8".repeat(32));
  assert.equal(value.experiments[0].finished_at, 21, "polling time does not replace the terminal timestamp");
  assert.equal(value.experiments[0].result_available, true);
  assert.equal(value.experiments[0].cleanup_state, "confirmed");
  assert.deepEqual(value.page, { limit: 1, has_more: true, next_cursor: `20:${"8".repeat(32)}` });
});

test("experiment_status withholds stored outputs when cleanup is confirmed but run state is active", async () => {
  const env = readModelEnvironment();
  const runId = "6".repeat(32);
  const privateMarker = "result-from-active-run";
  const row = { id: runId, state: "running", created_at: 1, updated_at: 2,
    result_json: JSON.stringify({ output: privateMarker }), failure_code: null,
    cleanup_state: "confirmed", cancel_requested: 0, result_artifact_id: "artifact-1",
    result_artifact_sha256: "a".repeat(64), result_artifact_size: 12, lease_id: null,
    workload: WORKLOADS.kaggle_training.id, repository: WORKLOADS.kaggle_training.repository,
    source_sha: WORKLOADS.kaggle_training.source_sha, image_digest: imageDigest,
    parameters_json: "{}", fingerprint: "b".repeat(64), runtime_seconds: 10,
    idempotency_key: "active-with-cleanup", provider: "kaggle", cleanup_receipt_json: null };
  env.DB.prepare = () => ({ bind() { return { async first() { return row; } }; } });

  const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
  const result = JSON.parse((await response.json()).result.content[0].text);
  assert.equal(result.machine_state.state, "running");
  assert.equal(result.machine_state.result, null);
  assert.equal(result.machine_state.result_artifact, null);
  assert.equal(JSON.stringify(result).includes(privateMarker), false);

  row.state = "succeeded";
  const completedResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
  const completed = JSON.parse((await completedResponse.json()).result.content[0].text);
  assert.equal(completed.machine_state.result.output, privateMarker);
  assert.equal(completed.machine_state.result_artifact.artifact_id, "artifact-1");

  row.state = "failed";
  const failedResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
  const failed = JSON.parse((await failedResponse.json()).result.content[0].text);
  assert.equal(failed.machine_state.result.output, privateMarker,
    "terminal failure diagnostics remain available after cleanup confirmation");
  assert.equal(failed.machine_state.result_artifact, null,
    "checkpoint artifacts remain restricted to successful runs");
});

test("local result and artifact metadata stay hidden until cleanup is confirmed", async () => {
  const env = readModelEnvironment();
  const runId = "5".repeat(32);
  const secretResult = "partial-provider-result";
  const row = { id: runId, state: "succeeded", created_at: 1, updated_at: 2,
    result_json: JSON.stringify({ output: secretResult }), failure_code: null,
    cleanup_state: "pending", cancel_requested: 0, result_artifact_id: "artifact-1",
    result_artifact_sha256: "a".repeat(64), result_artifact_size: 12, lease_id: null,
    workload: WORKLOADS.kaggle_training.id, repository: WORKLOADS.kaggle_training.repository,
    source_sha: WORKLOADS.kaggle_training.source_sha, image_digest: imageDigest,
    parameters_json: "{}", fingerprint: "b".repeat(64), runtime_seconds: 10,
    idempotency_key: "cleanup-pending", provider: "kaggle", cleanup_receipt_json: null };
  env.DB.prepare = () => ({ bind() { return { async first() { return row; } }; } });

  const statusResponse = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
  const status = JSON.parse((await statusResponse.json()).result.content[0].text);
  assert.equal(status.machine_state.state, "succeeded");
  assert.equal(status.machine_state.cleanup_state, "pending");
  assert.equal(status.machine_state.result, null);
  assert.equal(status.machine_state.result_artifact, null);
  assert.deepEqual(status.next_allowed_actions, ["experiment_status"]);

  const resultResponse = await callMcpTool(worker, env, "test-owner", "experiment_result", { run_id: runId });
  const result = JSON.parse((await resultResponse.json()).result.content[0].text);
  assert.equal(result.status, "blocked");
  assert.equal(result.blocking_reason, "CLEANUP_UNCONFIRMED");
  assert.equal(JSON.stringify(result).includes(secretResult), false);
});

test("delegated run state is projected once before filtering and pagination", async () => {
  const { sqlite, env } = sqliteListEnvironment();
  const now = Math.floor(Date.now() / 1000);
  const plan = providerAdapterTestPlan();
  const insert = sqlite.prepare(`INSERT INTO gateway_delegated_plans
    (id, owner_id, idempotency_key, fingerprint, workload, approved_plan_json, state,
      created_at, expires_at, cancelled_at, submit_attempted_at, provider_state,
      provider_response_json, terminal_at, updated_at, source_run_id)
    VALUES (?, 'test-owner', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)`);
  const rows = [
    ["1", "prepared", now, null, null, null, null, 1, 1, 0],
    ["2", "prepared", null, null, null, null, null, 2, 2, 0],
    ["3", "prepared", null, null, null, null, null, 3, 3, now + 100],
    ["4", "submitted", null, now, null, null, null, 4, 4, now + 100],
    ["5", "submitted", null, null, null, null, null, 5, 5, now + 100],
    ["6", "submitted", null, now, "running", null, null, 6, 6, now + 100],
    ["7", "submitted", null, now, "succeeded", JSON.stringify({ result: { loss: 1 } }), now, 7, 7, now + 100],
  ];
  for (const [suffix, state, cancelled, attempted, providerState, response, terminal, created, updated, expires] of rows) {
    insert.run(suffix.padStart(32, "0"), `idempotency-${suffix}`, "a".repeat(64), plan.workload,
      JSON.stringify(plan), state, created, expires, cancelled, attempted, providerState, response,
      terminal, updated);
  }
  try {
    const all = await listExperiments(env, "test-owner", {});
    assert.deepEqual(all.experiments.map((run) => [run.run_id.at(-1), run.state]), [
      ["7", "succeeded"], ["6", "running"], ["5", "queued"], ["4", "uncertain"],
      ["3", "prepared"], ["2", "expired"], ["1", "cancelled"],
    ]);
    const prepared = await listExperiments(env, "test-owner", { state: "prepared", limit: 1 });
    assert.equal(prepared.experiments.length, 1);
    assert.equal(prepared.experiments[0].run_id.at(-1), "3",
      "state filtering happens before the page limit");
    const uncertain = await listExperiments(env, "test-owner", { state: "uncertain" });
    assert.deepEqual(uncertain.experiments.map((run) => run.state), ["uncertain"]);
  } finally { sqlite.close(); }
});

test("experiment_status identifies a historical local Runner result from its cleanup receipt", async () => {
  const env = readModelEnvironment();
  const runId = "4".repeat(32);
  const row = { id: runId, state: "succeeded", created_at: 1, updated_at: 2, result_json: null,
    failure_code: null, cleanup_state: "confirmed", cancel_requested: 0, result_artifact_id: null,
    result_artifact_sha256: null, result_artifact_size: null, lease_id: null, workload: "tiny-stories-inference-v1",
    repository: "Unjuno/gpu-control", source_sha: sourceSha, image_digest: imageDigest,
    parameters_json: JSON.stringify({ prompt: "A", max_new_tokens: 1, seed: 1 }), fingerprint: "c".repeat(64),
    runtime_seconds: 1, idempotency_key: "legacy-run", provider: "modal_cpu", cleanup_receipt_json: JSON.stringify({ absent: true,
      container_id: "d".repeat(64), container_name: `gpu-control-${runId}`, image_digest: imageDigest,
      lease_id: "e".repeat(32), run_id: runId }) };
  env.DB.prepare = (sql) => ({ bind() { return { async first() {
    assert.match(sql, /r\.cleanup_receipt_json/);
    return row;
  } }; } });
  const response = await callMcpTool(worker, env, "test-owner", "experiment_status", { run_id: runId });
  const rpc = await response.json();
  assert.equal(JSON.parse(rpc.result.content[0].text).machine_state.execution_origin, "retired_local_runner");
});
