import assert from "node:assert/strict";
import test from "node:test";

import {
  isValidRunpodCleanupReceipt,
  runpodManagedStatusReceipt,
  runpodNoJobReceipt,
  runpodTerminationReceipt,
} from "./runpod_cleanup_receipt.js";
import { resumeRunpodTerminalLease } from "./runpod_terminal_lease.js";

test("RunPod cleanup receipts share one provider identity and timestamp shape", () => {
  assert.deepEqual(runpodNoJobReceipt("not_submitted", 12), {
    provider: "runpod_gpu", serverless_job_id: null, provider_managed: true,
    termination: "not_submitted", observed_at: 12,
  });
  assert.deepEqual(runpodTerminationReceipt("job-1234", "already_expired", 13), {
    provider: "runpod_gpu", serverless_job_id: "job-1234", provider_managed: true,
    termination: "already_expired", observed_at: 13,
  });
  assert.deepEqual(runpodManagedStatusReceipt("job-1234", "COMPLETED", 14), {
    provider: "runpod_gpu", serverless_job_id: "job-1234", provider_managed: true,
    provider_status: "COMPLETED", observed_at: 14,
  });
});

test("RunPod cleanup receipt builders reject evidence that does not fit their variant", () => {
  for (const [build, args] of [
    [runpodNoJobReceipt, ["cancelled_or_terminal", 1]],
    [runpodNoJobReceipt, ["not_submitted", -1]],
    [runpodNoJobReceipt, ["not_submitted", 1.5]],
    [runpodTerminationReceipt, ["bad/id", "already_expired", 1]],
    [runpodTerminationReceipt, ["job-1234", "not_submitted", 1]],
    [runpodManagedStatusReceipt, ["job-1234", "IN_PROGRESS", 1]],
  ]) {
    assert.throws(() => build(...args), { message: "RUNPOD_CLEANUP_RECEIPT_INVALID" });
  }
});

test("RunPod cleanup receipt validation accepts exact variants and pre-owner legacy records", () => {
  const receipts = [runpodNoJobReceipt("not_submitted", 12),
    runpodTerminationReceipt("job-1234", "already_expired", 13),
    runpodManagedStatusReceipt("job-1234", "COMPLETED", 14)];
  for (const receipt of receipts) assert.equal(isValidRunpodCleanupReceipt(receipt), true);

  const legacyReceipt = { ...receipts[0] };
  delete legacyReceipt.provider_managed;
  assert.equal(isValidRunpodCleanupReceipt(legacyReceipt), true,
    "legacy no-job receipts may omit provider_managed");
  const legacyManagedReceipt = { ...receipts[1] };
  delete legacyManagedReceipt.provider_managed;
  assert.equal(isValidRunpodCleanupReceipt(legacyManagedReceipt), false,
    "known-job receipts require provider-managed evidence");
});

test("RunPod cleanup receipt validation rejects unknown, conflicting, and malformed variants", () => {
  const noJob = runpodNoJobReceipt("not_submitted", 12);
  const knownJob = runpodTerminationReceipt("job-1234", "already_expired", 13);
  for (const receipt of [
    null,
    [],
    { ...noJob, provider: "modal_cpu" },
    { ...noJob, provider_managed: false },
    { ...noJob, extra: true },
    { ...noJob, serverless_job_id: "job-1234" },
    { ...knownJob, serverless_job_id: null },
    { ...knownJob, termination: "not_submitted" },
    { ...knownJob, termination: "unknown" },
    { ...knownJob, provider_status: "FAILED" },
    { ...knownJob, observed_at: 1.5 },
    { ...runpodManagedStatusReceipt("job-1234", "COMPLETED", 14), provider_status: "IN_PROGRESS" },
  ]) {
    assert.equal(isValidRunpodCleanupReceipt(receipt), false);
  }
});

test("RunPod lease recovery refuses malformed persisted cleanup receipts", async () => {
  await assert.rejects(resumeRunpodTerminalLease({}, {
    cleanup_state: "confirmed",
    cleanup_receipt_json: JSON.stringify({ provider: "runpod_gpu", termination: "not_submitted" }),
  }, { state: "reserved" }, "a".repeat(64), 20),
  { message: "RUNPOD_TERMINAL_CLEANUP_EVIDENCE_MISSING" });
});

test("RunPod lease recovery binds receipt job identity to both run and lease", async () => {
  const receipt = runpodTerminationReceipt("job-2222", "already_expired", 13);
  const row = { id: "a".repeat(32), state: "failed", cleanup_state: "confirmed",
    provider_job_id: "job-1111", cleanup_receipt_json: JSON.stringify(receipt) };
  const lease = { state: "active", provider_job_id: "job-1111" };
  await assert.rejects(resumeRunpodTerminalLease({}, row, lease, "a".repeat(64), 20),
    { message: "RUNPOD_TERMINAL_CLEANUP_EVIDENCE_MISSING" });

  const matchingRow = { ...row, provider_job_id: "job-2222" };
  await assert.rejects(resumeRunpodTerminalLease({}, matchingRow,
    { ...lease, provider_job_id: "job-1111" }, "a".repeat(64), 20),
  { message: "RUNPOD_TERMINAL_CLEANUP_EVIDENCE_MISSING" });
});
