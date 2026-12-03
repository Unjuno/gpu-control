import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const workerRoot = fileURLToPath(new URL("../worker/", import.meta.url));
const configuration = readFileSync(`${workerRoot}github_app_configuration.js`, "utf8");
const connection = readFileSync(`${workerRoot}github_app_connection.js`, "utf8");
const githubTools = readFileSync(`${workerRoot}github_tools.js`, "utf8");
const trainingCapabilities = readFileSync(`${workerRoot}owner_training_capabilities.js`, "utf8");

test("GitHub setup guide URL belongs to shared App configuration, not connection orchestration", () => {
  assert.match(configuration, /export const GITHUB_APP_SETUP_GUIDE_URL\s*=/);
  assert.doesNotMatch(connection, /export const GITHUB_APP_SETUP_GUIDE_URL\s*=/);
  assert.match(connection, /import\s*\{[^}]*GITHUB_APP_SETUP_GUIDE_URL[^}]*\}\s*from\s*["']\.\/github_app_configuration\.js["']/s);
  assert.match(githubTools, /import\s*\{[^}]*GITHUB_APP_SETUP_GUIDE_URL[^}]*\}\s*from\s*["']\.\/github_app_configuration\.js["']/s);
  assert.match(trainingCapabilities, /import\s*\{[^}]*GITHUB_APP_SETUP_GUIDE_URL[^}]*\}\s*from\s*["']\.\/github_app_configuration\.js["']/s);
  assert.doesNotMatch(trainingCapabilities, /from\s*["']\.\/github_app_connection\.js["']/);
});
