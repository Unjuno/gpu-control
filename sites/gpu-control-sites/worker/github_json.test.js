import assert from "node:assert/strict";
import test from "node:test";
import { githubJson } from "./github_json.js";

test("GitHub response reader uses caller bounds and error codes with the shared JSON codec", async () => {
  assert.deepEqual(await githubJson(new Response('{"ok":true}', { status: 200 })), { ok: true });
  await assert.rejects(githubJson(new Response("{}", { status: 200 }), {
    maxBytes: 1,
    responseInvalidCode: "AUTH_REQUIRED",
  }), { message: "AUTH_REQUIRED" });
  await assert.rejects(githubJson(new Response(new Uint8Array([0xff]), { status: 200 }), {
    responseInvalidCode: "AUTH_REQUIRED",
  }), { message: "AUTH_REQUIRED" });
  await assert.rejects(githubJson(new Response("{}", { status: 401 }), {
    requestFailedCode: "AUTH_REQUIRED",
  }), { message: "AUTH_REQUIRED" });
});
