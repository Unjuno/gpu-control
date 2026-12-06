import assert from "node:assert/strict";
import test from "node:test";

import { projectTerminalTrainingObservation, projectTrainingRun } from "./training_run_projection.js";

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

test("conflicting historical cleanup aliases cannot authorize a terminal result", () => {
  const projected = projectTrainingRun({
    provider_result_json: JSON.stringify({ state: "succeeded", cleanup_state: "pending", cleanup: "confirmed" }),
    provider_observation_json: null,
    cleanup_confirmed_at: null,
    dispatch_claimed_at: 1,
    dispatch_rejection: null,
    cancelled_at: null,
    expires_at: 100,
  }, 10);
  assert.equal(projected.state, "dispatching");
  assert.equal(projected.cleanup_state, "unknown");
  assert.equal(Object.hasOwn(projected, "provider_result"), false);
});
