import test from "node:test";
import assert from "node:assert/strict";
import { encodeHex, isLowercaseHex, lowercaseHexDigitsFragment, lowercaseHexFragment,
  lowercaseHexPattern } from "./hex.js";

test("hex encoding uses lowercase two-digit bytes", () => {
  assert.equal(encodeHex(Uint8Array.of(0, 15, 16, 255)), "000f10ff");
  assert.equal(encodeHex(new Uint8Array()), "");
});

test("hex encoding accepts bytes only", () => {
  assert.throws(() => encodeHex([0, 255]), { name: "TypeError", message: "HEX_INPUT_INVALID" });
});

test("lowercase hex validation uses a byte length and rejects other encodings", () => {
  assert.equal(isLowercaseHex("00af", 2), true);
  for (const value of ["00AF", "00ag", "0af", "00af00"]) assert.equal(isLowercaseHex(value, 2), false);
  assert.equal(isLowercaseHex("00", 0), false);
  assert.equal(isLowercaseHex("00", 1.5), false);
  assert.equal(isLowercaseHex(null, 1), false);
});

test("lowercase hex JSON Schema patterns match runtime byte lengths", () => {
  assert.equal(lowercaseHexPattern(16), "^(?:[0-9a-f]{32})(?![\\s\\S])");
  assert.equal(lowercaseHexPattern(20), "^(?:[0-9a-f]{40})(?![\\s\\S])");
  assert.equal(lowercaseHexPattern(32), "^(?:[0-9a-f]{64})(?![\\s\\S])");
  const exactEnd = new RegExp(lowercaseHexPattern(16));
  assert.equal(exactEnd.test("a".repeat(32)), true);
  assert.equal(exactEnd.test(`${"a".repeat(32)}\n`), false);
  assert.equal(exactEnd.test(`${"a".repeat(32)}\r\n`), false);
  assert.throws(() => lowercaseHexPattern(0), { name: "TypeError", message: "HEX_BYTE_LENGTH_INVALID" });
  assert.equal(lowercaseHexFragment(6), "[0-9a-f]{12}");
  assert.throws(() => lowercaseHexFragment(4097), { name: "TypeError", message: "HEX_BYTE_LENGTH_INVALID" });
  assert.equal(lowercaseHexDigitsFragment(3), "[0-9a-f]{3}");
  assert.throws(() => lowercaseHexDigitsFragment(0), { name: "TypeError", message: "HEX_DIGIT_LENGTH_INVALID" });
});
