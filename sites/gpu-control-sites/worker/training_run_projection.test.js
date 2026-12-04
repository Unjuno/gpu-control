import assert from "node:assert/strict";
import test from "node:test";

import { projectTerminalTrainingObservation } from "./training_run_projection.js";

test("terminal execution stays cleanup-pending until cleanup is independently verified", () => {
  assert.deepEqual(projectTerminalTrainingObservation("succeeded", "unknown"), {
    state: "cleanup_pending", execution_state: "succeeded", cleanup_state: "unknown",
  });
  assert.deepEqual(projectTerminalTrainingObservation("failed", "pending"), {
    state: "cleanup_pending", execution_state: "failed", cleanup_state: "pending",
  });
  assert.deepEqual(projectTerminalTrainingObservation("failed", "confirmed"), {
    state: "cleanup_pending", execution_state: "failed", cleanup_state: "unknown",
  });
  assert.deepEqual(projectTerminalTrainingObservation("failed", "confirmed", true), {
    state: "failed", cleanup_state: "confirmed",
  });
  assert.equal(projectTerminalTrainingObservation("running", "unknown"), null);
});
