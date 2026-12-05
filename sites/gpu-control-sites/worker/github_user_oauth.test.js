import assert from "node:assert/strict";
import test from "node:test";

import { githubApiWithUserToken } from "./github_user_oauth.js";

const token = `ghu_${"a".repeat(20)}`;

test("linked GitHub user API allowlist accepts exact repository metadata paths", async () => {
  let requested;
  const result = await githubApiWithUserToken("/repos/Owner/model..archive", token, async (url, init) => {
    requested = { url: String(url), init };
    return new Response(JSON.stringify({ id: 7 }), { status: 200,
      headers: { "content-type": "application/json" } });
  });
  assert.deepEqual(result, { id: 7 });
  assert.equal(requested.url, "https://api.github.com/repos/Owner/model..archive");
  assert.equal(requested.init.headers.authorization, `Bearer ${token}`);
});

test("linked GitHub user API allowlist rejects malformed or broader repository routes", async () => {
  for (const path of ["/repos/-owner/model", "/repos/owner/..", "/repos/owner/model/commits",
    "/repos/owner%2Fother/model", "/repos/owner/model?per_page=1"]) {
    let called = false;
    await assert.rejects(githubApiWithUserToken(path, token, async () => {
      called = true;
      return new Response("{}", { status: 200 });
    }), { message: "GITHUB_USER_AUTHORIZATION_INVALID" }, path);
    assert.equal(called, false, path);
  }
});
