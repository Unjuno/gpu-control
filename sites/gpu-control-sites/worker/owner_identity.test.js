import test from "node:test";
import assert from "node:assert/strict";
import { isValidOwnerId } from "./owner_identity.js";

test("owner identity accepts the established Sites subject alphabet and bounds", () => {
  for (const owner of ["owner", "A", "site.owner:42", "org_user-name@tenant", "a".repeat(256)]) {
    assert.equal(isValidOwnerId(owner), true, owner);
  }
});

test("owner identity rejects empty, overlong, or syntactically unsafe subjects", () => {
  for (const owner of ["", "a".repeat(257), "_owner", "owner/name", "owner name", null, 42]) {
    assert.equal(isValidOwnerId(owner), false, String(owner));
  }
});
