import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

export function checkWorkerDomainDependencyArchitecture({ workerRoot, workerFiles, graph, entrypoint }) {
  const providerJournalOwners = new Map([
    ["provider_account_leases", "provider_account_lease.js"],
    ["modal_gpu_active_lease", "modal_gpu_active_lease.js"],
  ]);
  for (const [table, owner] of providerJournalOwners) {
    const ownerFile = join(workerRoot, owner);
    const mutation = new RegExp(String.raw`\b(?:INSERT(?:\s+OR\s+(?:IGNORE|REPLACE))?\s+INTO|REPLACE\s+INTO|UPDATE|DELETE\s+FROM)\s+${table}\b`, "i");
    const otherWriters = workerFiles.filter((file) => file !== ownerFile && mutation.test(readFileSync(file, "utf8")));
    assert.deepEqual(otherWriters, [],
      `${table} mutations must use its lifecycle owner ${owner}`);
  }

  const trainingUseCases = new Set(["training_preview.js", "training_prepare.js", "training_submit.js"]);
  const forbiddenTrainingDependencies = new Map([
    ["training_preview.js", new Set(["training_prepare.js", "training_submit.js"])],
    ["training_prepare.js", new Set(["training_submit.js"])],
  ]);
  for (const [file, dependencies] of graph) {
    assert.ok(workerFiles.includes(file));
    assert.ok(!dependencies.includes(entrypoint), `${file}: domain modules must not import the Worker entrypoint`);
    if (file.endsWith("_contract.js")) {
      const useCases = dependencies.filter((dependency) => trainingUseCases.has(dependency.split("/").at(-1)));
      assert.deepEqual(useCases, [], `${file}: contracts must consume training policy/contracts, not training use cases`);
    }
    const forbidden = forbiddenTrainingDependencies.get(file.split("/").at(-1));
    if (forbidden) {
      const dependenciesByUseCase = dependencies.map((dependency) => dependency.split("/").at(-1));
      assert.deepEqual(dependenciesByUseCase.filter((dependency) => forbidden.has(dependency)), [],
        `${file}: training use-case dependencies must flow from preview to prepare to submit`);
    }
  }
}
