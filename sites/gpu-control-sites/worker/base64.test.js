import assert from "node:assert/strict";
import test from "node:test";
import { decodePaddedBase64 } from "./base64.js";

test("padded standard Base64 decodes canonical complete groups", () => {
  for (const [encoded, decoded] of [["", ""], ["Zg==", "f"], ["Zm8=", "fo"], ["Zm9v", "foo"]]) {
    assert.equal(new TextDecoder().decode(decodePaddedBase64(encoded)), decoded);
  }
});

test("padded standard Base64 rejects malformed or non-exact text", () => {
  for (const value of ["Zg", "Zg=", "Zg===", "Zg==\n", "Zg==\r\n", " Zg==", "Zg== ", "_w==", "+/==x"]) {
    assert.equal(decodePaddedBase64(value), null, JSON.stringify(value));
  }
});
