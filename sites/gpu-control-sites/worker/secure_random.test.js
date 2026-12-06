import test from "node:test";
import assert from "node:assert/strict";
import { decodeBase64Url } from "./base64url.js";
import { secureRandomBase64Url, secureRandomBytes, secureRandomHex } from "./secure_random.js";

test("secure random helpers preserve requested byte lengths and encodings", () => {
  assert.equal(secureRandomBytes(12).byteLength, 12);
  assert.match(secureRandomHex(16), /^[0-9a-f]{32}$/);
  assert.equal(decodeBase64Url(secureRandomBase64Url(32)).byteLength, 32);
});

test("secure random helpers reject lengths outside Web Crypto's contract", () => {
  for (const value of [0, -1, 1.5, Number.NaN, Number.MAX_SAFE_INTEGER + 1, 65_537]) {
    assert.throws(() => secureRandomBytes(value), { name: "RangeError", message: "SECURE_RANDOM_LENGTH_INVALID" });
    assert.throws(() => secureRandomHex(value), { name: "RangeError", message: "SECURE_RANDOM_LENGTH_INVALID" });
    assert.throws(() => secureRandomBase64Url(value), { name: "RangeError", message: "SECURE_RANDOM_LENGTH_INVALID" });
  }
});
