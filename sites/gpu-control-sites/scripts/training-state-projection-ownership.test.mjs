import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const workerRoot = fileURLToPath(new URL("../worker/", import.meta.url));
const canonicalModule = "training_run_projection.js";
const projectionName = "projectTerminalTrainingObservation";
const persistedProjectionName = "projectTrainingRun";

test("owner-training lifecycle projections have one owner and shared readers", () => {
  const implementations = readdirSync(workerRoot)
    .filter((name) => name.endsWith(".js") && !name.endsWith(".test.js"))
    .filter((name) => new RegExp(`export\\s+function\\s+${projectionName}\\b`)
      .test(readFileSync(join(workerRoot, name), "utf8")));
  assert.deepEqual(implementations, [canonicalModule]);

  const persistedProjectionOwners = readdirSync(workerRoot)
    .filter((name) => name.endsWith(".js") && !name.endsWith(".test.js"))
    .filter((name) => new RegExp(`export\\s+function\\s+${persistedProjectionName}\\b`)
      .test(readFileSync(join(workerRoot, name), "utf8")));
  assert.deepEqual(persistedProjectionOwners, [canonicalModule]);

  const liveStatus = readFileSync(join(workerRoot, "training_tool_reconciliation.js"), "utf8");
  assert.match(liveStatus, new RegExp(`import \\{ ${projectionName} \\} from "\\./${canonicalModule}";`));
  assert.match(liveStatus, new RegExp(`${projectionName}\\(providerState, reportedCleanup`));

  const persistedProjection = readFileSync(join(workerRoot, canonicalModule), "utf8");
  assert.match(persistedProjection, new RegExp(`${projectionName}\\(\\s*terminalEvidence\\.state`));
  for (const caller of ["training_plan_state.js", "training_source.js", "training_prepare.js"]) {
    const source = readFileSync(join(workerRoot, caller), "utf8");
    assert.match(source, /import \{[^}]*projectTrainingRun[^}]*\} from "\.\/training_run_projection\.js";/);
    assert.match(source, /projectTrainingRun\(/);
  }
});
