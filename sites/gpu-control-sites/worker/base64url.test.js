import assert from "node:assert/strict";
import test from "node:test";

import { decodeBase64Url, encodeBase64Url } from "./base64url.js";

test("base64url uses the unpadded URL-safe alphabet and round-trips bytes", () => {
  for (const bytes of [
    Uint8Array.of(),
    Uint8Array.of(0),
    Uint8Array.of(0xfb),
    Uint8Array.of(0xfb, 0xff),
    Uint8Array.of(0xfb, 0xff, 0xef),
    Uint8Array.from({ length: 64 }, (_, index) => index * 3),
  ]) {
    const encoded = encodeBase64Url(bytes);
    assert.match(encoded, /^[A-Za-z0-9_-]*$/);
    assert.deepEqual(decodeBase64Url(encoded), bytes);
  }
  assert.deepEqual(decodeBase64Url(""), Uint8Array.of());
});

test("base64url decoder rejects padding, standard alphabet and malformed lengths", () => {
  for (const value of ["=", "AA==", "+w", "/w", "A", "A A"]) {
    assert.throws(() => decodeBase64Url(value), { name: "TypeError", message: "BASE64URL_INPUT_INVALID" });
  }
});

test("base64url encoder accepts bytes only", () => {
  assert.throws(() => encodeBase64Url("token"), { name: "TypeError", message: "BASE64URL_INPUT_INVALID" });
});
