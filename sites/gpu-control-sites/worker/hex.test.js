import test from "node:test";
import assert from "node:assert/strict";
import { encodeHex } from "./hex.js";

test("hex encoding uses lowercase two-digit bytes", () => {
  assert.equal(encodeHex(Uint8Array.of(0, 15, 16, 255)), "000f10ff");
  assert.equal(encodeHex(new Uint8Array()), "");
});

test("hex encoding accepts bytes only", () => {
  assert.throws(() => encodeHex([0, 255]), { name: "TypeError", message: "HEX_INPUT_INVALID" });
});
