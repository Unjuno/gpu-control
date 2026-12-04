import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const workerRoot = fileURLToPath(new URL("../worker/", import.meta.url));
const connection = readFileSync(`${workerRoot}github_app_connection.js`, "utf8");
const store = readFileSync(`${workerRoot}github_app_installation_store.js`, "utf8");

test("GitHub connection orchestration delegates installation persistence to its store", () => {
  assert.doesNotMatch(connection,
    /\b(?:FROM|INTO|UPDATE|DELETE\s+FROM)\s+github_(?:owner_identities|app_installations)\b/i);
  assert.match(connection, /persistGithubInstallationOAuthCompletion\(/);
  assert.match(connection, /disconnectGithubInstallation\(/);
  assert.match(store, /INSERT INTO github_owner_identities/);
  assert.match(store, /INSERT INTO github_app_installations/);
  assert.match(store, /DELETE FROM github_app_installations/);
  assert.match(store, /UPDATE github_owner_identities/);
  assert.match(store, /claimGithubInstallationOAuthCompletion\(/);
});
