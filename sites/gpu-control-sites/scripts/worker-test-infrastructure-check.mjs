import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

/** Keep Worker tests on the shared migrated D1 and canonical-JSON fixtures. */
export function checkWorkerTestInfrastructure({ projectRoot, workerRoot }) {
  const workerTests = readdirSync(workerRoot)
    .filter((name) => name.endsWith(".test.js"))
    .map((name) => join(workerRoot, name));
  const testSupportRoot = join(projectRoot, "test-support");
  const testSupportFiles = readdirSync(testSupportRoot)
    .filter((name) => name.endsWith(".js"))
    .map((name) => join(testSupportRoot, name));
  const migratedDatabaseFixture = join(testSupportRoot, "migrated_sites_database.js");
  const duplicateSqliteSetups = [...workerTests, ...testSupportFiles]
    .filter((file) => file !== migratedDatabaseFixture &&
      /from\s+["']node:sqlite["']/.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateSqliteSetups, [],
    "Sites tests must use migrated_sites_database.js instead of creating local SQLite/D1 fixtures");

  const duplicateCanonicalJsonFixtures = workerTests.filter((file) =>
    /function\s+(?:canonicalJson|canonical)\s*\(/.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateCanonicalJsonFixtures, [],
    "Worker tests must import canonical_json.js instead of defining local canonical serializers");
}
