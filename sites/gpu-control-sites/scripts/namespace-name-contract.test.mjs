import assert from "node:assert/strict";
import test from "node:test";
import { isNamespaceName, NAMESPACE_NAME_SCHEMA_PATTERN } from "../worker/namespace_name.js";

test("namespace/name shared grammar accepts the existing identifier shape only", () => {
  for (const value of ["owner/repo", "huggingface.co/model", "_owner/.repo", "a-b/c.d"]) {
    assert.equal(isNamespaceName(value), true, value);
  }
  for (const value of ["owner", "owner/repo/extra", "/repo", "owner/", "owner/repo\n", " owner/repo"]) {
    assert.equal(isNamespaceName(value), false, JSON.stringify(value));
  }
  assert.equal(NAMESPACE_NAME_SCHEMA_PATTERN, "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?![\\s\\S])");
  assert.equal(new RegExp(NAMESPACE_NAME_SCHEMA_PATTERN).test("owner/repo\n"), false);
});
