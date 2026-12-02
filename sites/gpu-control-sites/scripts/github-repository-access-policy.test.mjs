import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const root = new URL("../worker/", import.meta.url);
const policyPath = new URL("github_repository_access_policy.js", root);

test("GitHub repository listing bounds have one runtime policy owner", async () => {
  const [policy, appListing, userListing, ownerUnion] = await Promise.all([
    readFile(policyPath, "utf8"),
    readFile(new URL("github_app_installation_api.js", root), "utf8"),
    readFile(new URL("github_user_installation_access.js", root), "utf8"),
    readFile(new URL("github_app_repository_access.js", root), "utf8"),
  ]);

  assert.match(policy, /GITHUB_REPOSITORY_PAGE_SIZE\s*=\s*25\b/);
  assert.match(policy, /MAX_GITHUB_REPOSITORIES_PER_INSTALLATION\s*=\s*500\b/);
  assert.match(policy, /MAX_GITHUB_REPOSITORIES_PER_OWNER\s*=\s*500\b/);
  assert.match(appListing, /from ["']\.\/github_repository_access_policy\.js["']/);
  assert.match(userListing, /from ["']\.\/github_repository_access_policy\.js["']/);
  assert.match(ownerUnion, /from ["']\.\/github_repository_access_policy\.js["']/);
  for (const source of [appListing, userListing, ownerUnion]) {
    assert.doesNotMatch(source, /(?:PAGE_SIZE|MAX_REPOSITORIES|MAX_GITHUB_REPOSITORIES_PER_OWNER)\s*=\s*(?:25|500)\b/);
  }
});
