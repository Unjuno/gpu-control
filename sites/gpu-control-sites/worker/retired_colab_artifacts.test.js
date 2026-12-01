import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { readRetiredColabArtifact } from "./retired_colab_artifacts.js";

const runId = "a".repeat(32);
const fingerprint = "b".repeat(64);
const owner = "colab-artifact-owner";
const bytes = new TextEncoder().encode("verified historical output");
const sha256 = createHash("sha256").update(bytes).digest("hex");
const historicalResponse = JSON.stringify({ schema_version: 2, machine_state: {
  run_id: runId, provider: "google_colab", workload: "owner-selected-colab-training-v1",
  state: "succeeded", cleanup_state: "confirmed",
} });

test("historical Colab artifact retrieval is owner-scoped, checksum-verified, and read-only", async () => {
  const row = { run_id: runId, artifact_id: "artifact-01", object_key: `colab/runs/${runId}/${fingerprint}/artifact-01`,
    sha256, size_bytes: bytes.byteLength, fingerprint, provider_state: "succeeded",
    provider_response_json: historicalResponse };
  let writes = 0;
  const env = {
    BUCKET: { async get(key) {
      assert.equal(key, row.object_key);
      return { size: bytes.byteLength,
        customMetadata: { run_id: runId, owner_id: owner, plan_fingerprint: fingerprint,
          artifact_id: "artifact-01", sha256 },
        async arrayBuffer() { return bytes.slice().buffer; } };
    }, async put() { writes++; throw new Error("historical reads must not write"); } },
    DB: { prepare(sql) { return { bind(...values) { return { async first() {
      if (sql.includes("JOIN gateway_delegated_plans"))
        return values[0] === owner && values[1] === runId && values[2] === "artifact-01" ? row : null;
      return values[0] === owner && values[1] === runId ? { id: runId } : null;
    } }; } }; } },
  };
  const result = await readRetiredColabArtifact(env, owner,
    { run_id: runId, artifact_id: "artifact-01", offset: 0, max_bytes: 8 });
  assert.equal(result.status, "ok");
  assert.equal(result.machine_state.sha256, sha256);
  assert.equal(Buffer.from(result.machine_state.data, "base64").toString(), "verified");
  assert.equal(result.machine_state.eof, false);
  assert.equal(await readRetiredColabArtifact(env, "another-owner",
    { run_id: runId, artifact_id: "artifact-01", offset: 0, max_bytes: 8 }), null);
  assert.equal(writes, 0);
});

test("historical Colab artifact reads reject keys outside the retained namespace", async () => {
  const row = { run_id: runId, artifact_id: "artifact-01", object_key: `runs/${runId}/${fingerprint}/result-json-v1`,
    sha256, size_bytes: bytes.byteLength, fingerprint, provider_state: "succeeded",
    provider_response_json: historicalResponse };
  const env = {
    BUCKET: { async get() { throw new Error("out-of-namespace key must be rejected before R2 access"); } },
    DB: { prepare() { return { bind() { return { async first() { return row; } }; } }; } },
  };
  await assert.rejects(() => readRetiredColabArtifact(env, owner,
    { run_id: runId, artifact_id: "artifact-01", offset: 0, max_bytes: 8 }),
  { message: "RUN_ARTIFACT_OBJECT_INVALID" });
});

test("historical Colab artifacts remain unavailable until cleanup is confirmed", async () => {
  const row = { run_id: runId, artifact_id: "artifact-01", object_key: `colab/runs/${runId}/${fingerprint}/artifact-01`,
    sha256, size_bytes: bytes.byteLength, fingerprint, provider_state: "succeeded",
    provider_response_json: JSON.stringify({ schema_version: 2, machine_state: {
      run_id: runId, provider: "google_colab", workload: "owner-selected-colab-training-v1",
      state: "succeeded", cleanup_state: "unknown",
    } }) };
  const env = {
    BUCKET: { async get() { throw new Error("unconfirmed cleanup must stop before R2 access"); } },
    DB: { prepare() { return { bind() { return { async first() { return row; } }; } }; } },
  };
  const result = await readRetiredColabArtifact(env, owner,
    { run_id: runId, artifact_id: "artifact-01", offset: 0, max_bytes: 8 });
  assert.equal(result.status, "blocked");
  assert.equal(result.blocking_reason, "CLEANUP_UNCONFIRMED");
  assert.equal(result.machine_state.cleanup_state, "unknown");
});
