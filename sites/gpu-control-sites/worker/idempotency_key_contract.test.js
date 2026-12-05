import test from "node:test";
import assert from "node:assert/strict";
import { isValidExperimentIdempotencyKey } from "./idempotency_key_contract.js";
import { schemas } from "./mcp_tool_contract.js";

test("experiment idempotency keys follow their shared 8–128 character grammar", () => {
  for (const value of ["12345678", "agent.intent:1", "x".repeat(128)]) {
    assert.equal(isValidExperimentIdempotencyKey(value), true);
  }
  for (const value of [null, "", "1234567", "x".repeat(129), "has space", "bad/slash",
    "12345678\n", "line\nbreak"]) {
    assert.equal(isValidExperimentIdempotencyKey(value), false);
  }
});

test("the public MCP schema uses the exact runtime idempotency-key grammar", () => {
  const schemaPattern = new RegExp(schemas.experiment_prepare.properties.idempotency_key.pattern);
  for (const value of ["valid-key-1", "1234567", "x".repeat(129), "12345678\n", "bad/slash"]) {
    assert.equal(schemaPattern.test(value), isValidExperimentIdempotencyKey(value), value);
  }
});
