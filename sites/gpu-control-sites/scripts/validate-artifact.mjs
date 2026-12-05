import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../dist/", import.meta.url));
const sourceHostingManifest = fileURLToPath(new URL("../.openai/hosting.json", import.meta.url));
const sourceMigrations = fileURLToPath(new URL("../drizzle/", import.meta.url));
const artifactHostingManifest = join(root, ".openai/hosting.json");
assert.deepEqual(
  readFileSync(artifactHostingManifest),
  readFileSync(sourceHostingManifest),
  "built artifact hosting manifest must match its source bytes",
);
const hostingManifest = JSON.parse(readFileSync(artifactHostingManifest, "utf8"));
assert.deepEqual(
  Object.keys(hostingManifest).sort(),
  ["capabilities", "d1", "project_id", "r2"],
  "Sites hosting metadata must keep one explicit, minimal binding contract",
);
assert.match(hostingManifest.project_id, /^appgprj_[A-Za-z0-9_-]+$/,
  "Sites hosting metadata must identify a ChatGPT Sites project");
assert.equal(hostingManifest.d1, "DB", "D1 binding alias must match the Worker owner");
assert.equal(hostingManifest.r2, "BUCKET", "R2 binding alias must match the artifact store");
assert.deepEqual(hostingManifest.capabilities, ["mcp"],
  "GPU Control's Sites deployment exposes the MCP capability");
const sourceMigrationNames = readdirSync(sourceMigrations)
  .filter((name) => name.endsWith(".sql"))
  .sort();
const artifactMigrationsRoot = join(root, ".openai/drizzle");
const artifactMigrationNames = readdirSync(artifactMigrationsRoot)
  .filter((name) => name.endsWith(".sql"))
  .sort();
assert.ok(sourceMigrationNames.length > 0, "source migration history must not be empty");
assert.deepEqual(artifactMigrationNames, sourceMigrationNames,
  "built artifact must include exactly the source D1 migration files");
for (const name of sourceMigrationNames) {
  assert.deepEqual(
    readFileSync(join(artifactMigrationsRoot, name)),
    readFileSync(join(sourceMigrations, name)),
    `built artifact migration ${name} must match its source bytes`,
  );
}
const worker = await import(new URL("../dist/server/index.js", import.meta.url));
assert.equal(typeof worker.default.fetch, "function");
console.log("Site Worker artifact is complete.");
