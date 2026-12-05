import assert from "node:assert/strict";
import test from "node:test";

import { modalGpuWorkloadAdmissionEnabled, readModalGpuWorkloadAdmission } from "./modal_gpu_policy.js";

function database(admissionEnabled) {
  return { prepare(sql) {
    assert.match(sql, /FROM modal_gpu_admission_policy/);
    return { first: async () => ({ admission_enabled: admissionEnabled }) };
  } };
}

test("Modal GPU workload admission combines the runtime and workspace gates", async () => {
  assert.equal(modalGpuWorkloadAdmissionEnabled({ MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "true" }), true);
  assert.equal(modalGpuWorkloadAdmissionEnabled({ MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "1" }), false);
  assert.deepEqual(await readModalGpuWorkloadAdmission(database(1),
    { MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "true" }), {
    available: true, enabled: true, environment_enabled: true, workspace_enabled: true, blocker: null,
  });
  assert.deepEqual(await readModalGpuWorkloadAdmission(database(1),
    { MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "false" }), {
    available: true, enabled: false, environment_enabled: false, workspace_enabled: true,
    blocker: "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED",
  });
  assert.deepEqual(await readModalGpuWorkloadAdmission(database(0),
    { MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "true" }), {
    available: true, enabled: false, environment_enabled: true, workspace_enabled: false,
    blocker: "MODAL_GPU_WORKLOAD_ADMISSION_DISABLED",
  });
});

test("missing or malformed workspace admission policy fails closed independently of budgets", async () => {
  assert.deepEqual(await readModalGpuWorkloadAdmission(null,
    { MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "true" }), {
    available: false, enabled: false, environment_enabled: true, workspace_enabled: false,
    blocker: "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE",
  });
  for (const row of [null, { admission_enabled: 2 }]) {
    const db = { prepare() { return { first: async () => row }; } };
    assert.deepEqual(await readModalGpuWorkloadAdmission(db,
      { MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "true" }), {
      available: false, enabled: false, environment_enabled: true, workspace_enabled: false,
      blocker: "MODAL_GPU_WORKLOAD_ADMISSION_POLICY_UNAVAILABLE",
    });
  }
});
