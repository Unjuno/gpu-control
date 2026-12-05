import assert from "node:assert/strict";
import test from "node:test";
import { hasDuplicateProviderTerminalStateSet, hasDuplicatePublicTerminalStateSet } from "./lifecycle-terminal-literal-guard.mjs";

test("provider terminal set guard catches any ordering of the duplicated triplet", () => {
  assert.equal(hasDuplicateProviderTerminalStateSet('["succeeded", "failed", "cancelled"]'), true);
  assert.equal(hasDuplicateProviderTerminalStateSet("['cancelled','succeeded','failed']"), true);
  assert.equal(hasDuplicateProviderTerminalStateSet("['failed', /*terminal*/ 'cancelled', 'succeeded',]"), true);
  assert.equal(hasDuplicateProviderTerminalStateSet("state IN ('cancelled', 'succeeded', 'failed')"), true);
});

test("provider terminal set guard ignores partial, repeated, and unrelated arrays", () => {
  assert.equal(hasDuplicateProviderTerminalStateSet('["succeeded", "failed"]'), false);
  assert.equal(hasDuplicateProviderTerminalStateSet('["succeeded", "failed", "failed"]'), false);
  assert.equal(hasDuplicateProviderTerminalStateSet('["running", "queued", "failed"]'), false);
  assert.equal(hasDuplicateProviderTerminalStateSet(null), false);
});

test("public run terminal guard covers expired states in arrays and SQL", () => {
  assert.equal(hasDuplicatePublicTerminalStateSet('["expired", "cancelled", "failed", "succeeded",]'), true);
  assert.equal(hasDuplicatePublicTerminalStateSet("state IN ('failed', /* final */ 'expired', 'succeeded', 'cancelled')"), true);
  assert.equal(hasDuplicatePublicTerminalStateSet('["succeeded", "failed", "cancelled"]'), false);
  assert.equal(hasDuplicatePublicTerminalStateSet('["succeeded", "failed", "cancelled", "uncertain"]'), false);
});
