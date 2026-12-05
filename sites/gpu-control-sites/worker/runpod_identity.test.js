import test from "node:test";
import assert from "node:assert/strict";
import { isValidRunpodJobId } from "./runpod_identity.js";

test("RunPod provider job IDs use the provider's bounded URL-safe contract", () => {
  for (const value of ["abcd", "A_09-z", "x".repeat(128)]) assert.equal(isValidRunpodJobId(value), true);
  for (const value of [null, "", "abc", "x".repeat(129), "job/id", "job.id", "job id", "job\n"]) {
    assert.equal(isValidRunpodJobId(value), false);
  }
});
