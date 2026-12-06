import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { MODAL_ACCOUNT_EVIDENCE_KEYS } from "../worker/modal_account_evidence.js";
import { parseJsonText } from "../worker/json_codec.js";

const workerSettingReadPatterns = [
  /\benv(?:\?\.|\.)\s*([A-Z][A-Z0-9_]*)/g,
  /\benv(?:\?\.)?\s*\[\s*["']([A-Z][A-Z0-9_]*)["']\s*\]/g,
];

/** Find statically named Worker environment reads in a source module. */
export function staticallyNamedEnvironmentReads(source) {
  const reads = new Set(workerSettingReadPatterns.flatMap((pattern) =>
    [...source.matchAll(new RegExp(pattern.source, pattern.flags))]
      .filter((match) => source[match.index - 1] !== ".")
      .map((match) => match[1])));
  const destructuring = /\b(?:const|let|var)\s*\{([^}]*)\}\s*=\s*env\b/gs;
  for (const match of source.matchAll(destructuring)) {
    for (const name of match[1].matchAll(/\b([A-Z][A-Z0-9_]*)\b/g)) reads.add(name[1]);
  }
  return reads;
}

/** Verify the scalar setting owner map, runtime reads, and inventory table agree. */
export function checkWorkerConfigurationOwnership({ projectRoot, workerRoot, workerFiles }) {
  const contract = parseJsonText(readFileSync(
    join(projectRoot, "contracts/worker-environment-ownership.json"), "utf8"));
  assert.deepEqual(Object.keys(contract).sort(), ["schema_version", "settings"]);
  assert.equal(contract.schema_version, 1);
  assert.ok(contract.settings && typeof contract.settings === "object" && !Array.isArray(contract.settings));
  const owners = new Map(Object.entries(contract.settings));
  assert.ok([...owners].every(([name, owner]) =>
    /^[A-Z][A-Z0-9_]*$/.test(name) && typeof owner === "string" && owner.endsWith(".js")),
  "Worker setting contract must map uppercase setting names to one module owner");

  const unowned = new Set();
  const violations = [];
  const observed = new Set();
  for (const file of workerFiles) {
    for (const name of staticallyNamedEnvironmentReads(readFileSync(file, "utf8"))) {
      if (name === "DB" || name === "BUCKET") continue;
      observed.add(name);
      const owner = owners.get(name);
      if (!owner) { unowned.add(name); continue; }
      if (file !== join(workerRoot, owner)) violations.push(`${name}: ${file} (owner ${owner})`);
    }
  }
  assert.deepEqual([...unowned].sort(), [],
    "Every statically named Worker setting must have exactly one owner");
  assert.deepEqual(violations, [],
    `Worker settings may only be read by their declared owner:\n${violations.join("\n")}`);
  assert.deepEqual([...owners.keys()].filter((name) => !observed.has(name)), [],
    "Remove Worker settings from the owner map when their runtime reads are removed");

  const dynamicOwners = new Map(MODAL_ACCOUNT_EVIDENCE_KEYS.map((name) => [name, "modal_account_evidence.js"]));
  const ownershipDocument = readFileSync(
    join(projectRoot, "../../docs/architecture/configuration-ownership.md"), "utf8");
  const settingsSection = ownershipDocument.split("## Sites Worker settings\n")[1]?.split("\n## ", 1)[0];
  assert.ok(settingsSection, "Sites Worker settings inventory must have a named section");
  const settingsTable = settingsSection.split("\nAll rows above", 1)[0];
  const documented = new Set([...settingsTable.matchAll(/`([A-Z][A-Z0-9_]+)`/g)].map((match) => match[1]));
  const owned = new Set([...owners.keys(), ...dynamicOwners.keys()]);
  assert.deepEqual([...documented].sort(), [...owned].sort(),
    "Sites Worker configuration docs must list exactly the statically and dynamically owned settings");

  const computedRead = /\benv(?:\?\.)?\s*\[\s*[A-Za-z_$][A-Za-z0-9_$]*\s*\]/;
  const computedSources = workerFiles.filter((file) => computedRead.test(readFileSync(file, "utf8")));
  const expectedComputedSources = [...new Set(dynamicOwners.values())]
    .map((name) => join(workerRoot, name));
  assert.deepEqual(computedSources, expectedComputedSources,
    "Computed Worker environment reads must remain in the bounded account-evidence parser");
  assert.match(readFileSync(join(workerRoot, "modal_account_evidence.js"), "utf8"),
    /ACCOUNT_EVIDENCE_KEYS\.has\(key\)/,
  "Computed account-evidence binding names must be an explicit allowlist");
}
