import test from "node:test";
import assert from "node:assert/strict";
import { providerResponseCleanupState, runCleanupConfirmedAfterTerminal,
  successfulRunOutputAvailable } from "./run_output_policy.js";

test("provider cleanup evidence uses one bounded envelope projection", () => {
  const cases = [
    [{ machine_state: { cleanup_state: "pending" } }, "pending"],
    [{ machine_state: { result: { cleanup_state: "confirmed" } } }, "confirmed"],
    [{ result: { cleanup_state: "not_required" } }, "not_required"],
    [{ cleanup_confirmed: true }, "confirmed"],
    [{ cleanup_confirmed: true, result: { cleanup_state: "pending" } }, "pending"],
    [{ machine_state: { state: "succeeded", result: { cleanup_state: "confirmed" } },
      result: { cleanup_state: "pending" } }, "unknown"],
    [{ machine_state: { cleanup_state: "confirmed", result: { cleanup_state: "confirmed" } },
      result: { cleanup_state: "confirmed" } }, "confirmed"],
    [{ machine_state: { cleanup_state: "provider_says_done" } }, "unknown"],
    [{ machine_state: { cleanup_state: 1 } }, "unknown"],
    [null, "unknown"],
  ];
  for (const [response, expected] of cases) {
    assert.equal(providerResponseCleanupState(response), expected);
  }
  assert.equal(providerResponseCleanupState({}, { cleanup_state: "confirmed" }), "confirmed");
});

test("cleanup projection keeps result availability terminal and confirmed only", () => {
  assert.equal(runCleanupConfirmedAfterTerminal({ state: "succeeded", cleanup_state: "confirmed" }), true);
  assert.equal(runCleanupConfirmedAfterTerminal({ state: "running", cleanup_state: "confirmed" }), false);
  assert.equal(successfulRunOutputAvailable({ state: "succeeded", cleanup_state: "pending" }), false);
});
