import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const workerRoot = fileURLToPath(new URL("../worker/", import.meta.url));
const configuration = readFileSync(`${workerRoot}github_app_configuration.js`, "utf8");
const connection = readFileSync(`${workerRoot}github_app_connection.js`, "utf8");
const githubTools = readFileSync(`${workerRoot}github_tools.js`, "utf8");
const installationApi = readFileSync(`${workerRoot}github_app_installation_api.js`, "utf8");
const mcpContract = readFileSync(`${workerRoot}mcp_tool_contract.js`, "utf8");
const trainingCapabilities = readFileSync(`${workerRoot}owner_training_capabilities.js`, "utf8");
const setupGuide = readFileSync(new URL("../../../docs/CHATGPT_SETUP.md", import.meta.url), "utf8");

test("GitHub setup guide URL belongs to shared App configuration, not connection orchestration", () => {
  assert.match(configuration, /export const GITHUB_APP_SETUP_GUIDE_URL\s*=/);
  assert.doesNotMatch(connection, /export const GITHUB_APP_SETUP_GUIDE_URL\s*=/);
  assert.match(connection, /import\s*\{[^}]*GITHUB_APP_SETUP_GUIDE_URL[^}]*\}\s*from\s*["']\.\/github_app_configuration\.js["']/s);
  assert.match(githubTools, /import\s*\{[^}]*GITHUB_APP_SETUP_GUIDE_URL[^}]*\}\s*from\s*["']\.\/github_app_configuration\.js["']/s);
  assert.match(trainingCapabilities, /import\s*\{[^}]*GITHUB_APP_SETUP_GUIDE_URL[^}]*\}\s*from\s*["']\.\/github_app_configuration\.js["']/s);
  assert.doesNotMatch(trainingCapabilities, /from\s*["']\.\/github_app_connection\.js["']/);
});

test("GitHub App repository permissions have one runtime owner and stay aligned with setup guidance", () => {
  assert.match(configuration, /GITHUB_APP_REPOSITORY_PERMISSIONS\s*=\s*Object\.freeze\(\{\s*contents:\s*["']read["'],\s*metadata:\s*["']read["']/s);
  assert.match(configuration, /GITHUB_APP_REPOSITORY_PERMISSION_SUMMARY\s*=\s*["']Contents: read, Metadata: read["']/);
  for (const consumer of [installationApi, githubTools]) {
    assert.match(consumer, /GITHUB_APP_REPOSITORY_PERMISSIONS/);
    assert.doesNotMatch(consumer, /permissions:\s*\{\s*contents:\s*["']read["'],\s*metadata:\s*["']read["']/s);
  }
  assert.match(mcpContract, /GITHUB_APP_REPOSITORY_PERMISSION_SUMMARY/);
  assert.match(setupGuide, /Contents:\s*read,\s*Metadata:\s*read/);
});
