import assert from "node:assert/strict";
import test from "node:test";
import { modalCpuConfiguration } from "./modal_cpu_configuration.js";

const valid = {
  CPU_WORKLOAD_REPOSITORY: "Unjuno/gpu-control",
  CPU_WORKLOAD_SOURCE_SHA: "a".repeat(40),
  CPU_WORKLOAD_IMAGE_DIGEST: `sha256:${"b".repeat(64)}`,
  MODAL_WORKLOAD_IMAGE_FINGERPRINT: "c".repeat(64),
};

test("Modal CPU configuration returns one immutable normalized source and image profile", () => {
  assert.deepEqual(modalCpuConfiguration(valid), {
    repository: valid.CPU_WORKLOAD_REPOSITORY,
    source_sha: valid.CPU_WORKLOAD_SOURCE_SHA,
    image_digest: valid.CPU_WORKLOAD_IMAGE_DIGEST,
    image_fingerprint: valid.MODAL_WORKLOAD_IMAGE_FINGERPRINT,
  });
  assert.equal(Object.isFrozen(modalCpuConfiguration(valid)), true);
});

test("Modal CPU configuration rejects invalid fields independently and fails closed when absent", () => {
  assert.deepEqual(modalCpuConfiguration({
    ...valid,
    CPU_WORKLOAD_REPOSITORY: "https://example.invalid/repo",
    CPU_WORKLOAD_SOURCE_SHA: "A".repeat(40),
    CPU_WORKLOAD_IMAGE_DIGEST: `sha256:${"g".repeat(64)}`,
    MODAL_WORKLOAD_IMAGE_FINGERPRINT: "not-a-fingerprint",
  }), { repository: null, source_sha: null, image_digest: null, image_fingerprint: null });
  assert.deepEqual(modalCpuConfiguration(undefined), {
    repository: null, source_sha: null, image_digest: null, image_fingerprint: null,
  });
});
