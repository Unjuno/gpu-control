import test from "node:test";
import assert from "node:assert/strict";
import { isOwnerTrainingReadiness } from "./owner_training_readiness.js";

const ready = {
  profile_configured: true,
  control_plane_configured: true,
  admission_enabled: true,
  profile_fingerprint: "a".repeat(64),
  ready: true,
  blocker: null,
};

test("owner training readiness accepts a consistent configured profile", () => {
  assert.equal(isOwnerTrainingReadiness(ready), true);
});

test("owner training readiness accepts the canonical blocked profile", () => {
  assert.equal(isOwnerTrainingReadiness({
    ...ready,
    admission_enabled: false,
    ready: false,
    blocker: "OWNER_TRAINING_ADMISSION_DISABLED",
  }), true);
});

test("owner training readiness rejects unknown fields and inconsistent readiness claims", () => {
  assert.equal(isOwnerTrainingReadiness({ ...ready, provider_budgets: [] }), false);
  assert.equal(isOwnerTrainingReadiness({ ...ready, ready: false }), false);
  assert.equal(isOwnerTrainingReadiness({ ...ready, blocker: "PROVIDER_ENABLED" }), false);
});

test("owner training readiness requires a fingerprint only when source profile and control plane are configured", () => {
  assert.equal(isOwnerTrainingReadiness({
    ...ready,
    profile_configured: false,
    profile_fingerprint: null,
    ready: false,
    blocker: "OWNER_TRAINING_PROFILE_NOT_CONFIGURED",
  }), true);
  assert.equal(isOwnerTrainingReadiness({
    ...ready,
    control_plane_configured: false,
    profile_fingerprint: null,
    ready: false,
    blocker: "TRAINING_AUTHORIZATION_NOT_CONFIGURED",
  }), true);
});
