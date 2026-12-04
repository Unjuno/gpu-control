import assert from "node:assert/strict";
import test from "node:test";

import {
  runpodManagedStatusReceipt,
  runpodNoJobReceipt,
  runpodTerminationReceipt,
} from "./runpod_cleanup_receipt.js";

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
