import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { acceptZeroGpuCompletionReceipt } from "./zero_gpu_completion_receipt.js";
import { canonicalJson } from "./canonical_json.js";
import { deriveZeroGpuCompletionCapability } from "./provider_adapter_client.js";

const runId = "a".repeat(32);
const fingerprint = "b".repeat(64);
const requestId = `${runId}-${fingerprint.slice(0, 12)}`;
const secret = Buffer.alloc(32, 7).toString("base64");
const expiry = 2000;
const capability = await deriveZeroGpuCompletionCapability({ PROVIDER_ADAPTER_HMAC_KEY_B64: secret },
  runId, fingerprint, requestId, expiry);
await assert.rejects(deriveZeroGpuCompletionCapability({ PROVIDER_ADAPTER_HMAC_KEY_B64: secret },
  runId + "\n", fingerprint, requestId, expiry), { message: "GATEWAY_DELEGATION_INVALID_ARGUMENTS" });
await assert.rejects(deriveZeroGpuCompletionCapability({ PROVIDER_ADAPTER_HMAC_KEY_B64: secret },
  runId, fingerprint, requestId + "\n", expiry), { message: "GATEWAY_DELEGATION_INVALID_ARGUMENTS" });
const capabilityHash = createHash("sha256").update(capability).digest("hex");

function envWith(row) {
  return { PROVIDER_ADAPTER_HMAC_KEY_B64: secret, DB: { prepare(sql) {
    return { bind(...values) { return {
      async first() {
        if (values[0] !== row.id) return null;
        if (sql.includes("SELECT id, workload")) return { ...row };
        if (sql.includes("SELECT zero_gpu_receipt_sha256")) return { zero_gpu_receipt_sha256: row.zero_gpu_receipt_sha256 };
        throw new Error("unexpected query");
      },
      async run() {
        assert.equal(values[0], canonicalJson(receipt));
        if (row.zero_gpu_receipt_json !== null) return { meta: { changes: 0 } };
        Object.assign(row, { zero_gpu_receipt_json: values[0], zero_gpu_receipt_sha256: values[1],
          zero_gpu_receipt_received_at: values[2] });
        return { meta: { changes: 1 } };
      },
    }; } };
  } } };
}

const receipt = { request_id: requestId, state: "succeeded", result: { gpu_used: true } };
function row(overrides = {}) {
  return { id: runId, workload: "orbitune-zero-gpu-eval-v1", state: "submitted", fingerprint,
    zero_gpu_request_id: requestId, zero_gpu_capability_sha256: capabilityHash,
    zero_gpu_capability_expires_at: 2000, zero_gpu_receipt_sha256: null,
    zero_gpu_receipt_json: null, ...overrides };
}

test("accepts one exact, unexpired run receipt and permits only its identical replay", async () => {
  const plan = row();
  const env = envWith(plan);
  const body = { run_id: runId, plan_fingerprint: fingerprint, expires_at: expiry, capability, receipt };

  assert.deepEqual(await acceptZeroGpuCompletionReceipt(env, body, 1000), { status: 204, code: "ACCEPTED" });
  assert.deepEqual(await acceptZeroGpuCompletionReceipt(env, body, 1000), { status: 204, code: "ALREADY_ACCEPTED" });
  assert.equal(plan.zero_gpu_receipt_received_at, 1000);
});

test("rejects wrong, expired, cross-run, and conflicting receipts", async () => {
  assert.equal((await acceptZeroGpuCompletionReceipt(envWith(row()),
    { run_id: runId, plan_fingerprint: fingerprint, expires_at: expiry,
      capability: "d".repeat(64), receipt }, 1000)).status, 404);
  assert.equal((await acceptZeroGpuCompletionReceipt(envWith(row()),
    { run_id: runId, plan_fingerprint: fingerprint, expires_at: expiry, capability, receipt }, 2001)).status, 404);
  assert.equal((await acceptZeroGpuCompletionReceipt(envWith(row()),
    { run_id: "d".repeat(32), plan_fingerprint: fingerprint, expires_at: expiry,
      capability, receipt }, 1000)).status, 404);
  const existing = row({ zero_gpu_receipt_json: '{"different":true}', zero_gpu_receipt_sha256: "e".repeat(64) });
  assert.equal((await acceptZeroGpuCompletionReceipt(envWith(existing),
    { run_id: runId, plan_fingerprint: fingerprint, expires_at: expiry, capability, receipt }, 1000)).status, 409);
});


test("invalid capability bursts do not reach D1", async () => {
  let dbCalls = 0;
  const env = { PROVIDER_ADAPTER_HMAC_KEY_B64: secret, DB: { prepare() {
    dbCalls += 1;
    throw new Error("database must not be read for an invalid capability");
  } } };
  const body = { run_id: runId, plan_fingerprint: fingerprint, expires_at: expiry,
    capability: "d".repeat(64), receipt };
  for (let index = 0; index < 25; index++) {
    assert.equal((await acceptZeroGpuCompletionReceipt(env, body, 1000)).status, 404);
  }
  assert.equal(dbCalls, 0);
});
