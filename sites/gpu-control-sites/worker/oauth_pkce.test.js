import test from "node:test";
import assert from "node:assert/strict";
import { createPkceS256Challenge, isValidPkceVerifier } from "./oauth_pkce.js";

test("PKCE S256 matches the RFC 7636 verifier vector", async () => {
  assert.equal(await createPkceS256Challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"),
    "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM");
});

test("PKCE challenge rejects values outside the verifier contract", async () => {
  for (const verifier of [null, "", "short", "x".repeat(129), "x".repeat(42), "x".repeat(43) + "/"]) {
    assert.equal(isValidPkceVerifier(verifier), false);
    await assert.rejects(createPkceS256Challenge(verifier),
      { name: "TypeError", message: "PKCE_VERIFIER_INVALID" });
  }
  assert.equal(isValidPkceVerifier("x".repeat(43)), true);
  assert.equal(isValidPkceVerifier("x".repeat(128)), true);
});
