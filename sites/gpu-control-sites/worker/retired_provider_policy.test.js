import assert from "node:assert/strict";
import test from "node:test";
import {
  isRetiredColabToolName, isRetiredProvider, isRetiredProviderCall,
  RETIRED_COLAB_PROVIDER_ID, RETIRED_COLAB_TOOL_NAMES, RETIRED_COLAB_WORKLOAD_ID,
} from "./retired_provider_policy.js";

test("retired Colab identity and legacy tool names have one policy owner", () => {
  assert.equal(RETIRED_COLAB_PROVIDER_ID, "google_colab");
  assert.equal(RETIRED_COLAB_WORKLOAD_ID, "owner-selected-colab-training-v1");
  assert.deepEqual(RETIRED_COLAB_TOOL_NAMES, [
    "colab_connection_start", "colab_connection_status", "colab_connection_disconnect", "colab_capabilities",
  ]);
});

test("retired provider calls are identified at the boundary without matching active providers", () => {
  for (const name of RETIRED_COLAB_TOOL_NAMES) assert.equal(isRetiredColabToolName(name), true);
  assert.equal(isRetiredColabToolName("experiment_capabilities"), false);
  assert.equal(isRetiredProvider(RETIRED_COLAB_PROVIDER_ID), true);
  assert.equal(isRetiredProvider("modal"), false);
  assert.equal(isRetiredProviderCall("experiment_prepare", { provider: RETIRED_COLAB_PROVIDER_ID }), true);
  assert.equal(isRetiredProviderCall("experiment_submit", {
    provider_approved_plan: { provider: RETIRED_COLAB_PROVIDER_ID },
  }), true);
  assert.equal(isRetiredProviderCall("experiment_prepare", { provider: "kaggle" }), false);
  assert.equal(isRetiredProviderCall("experiment_prepare", {}), false);
});
