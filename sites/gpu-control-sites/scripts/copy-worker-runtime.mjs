import assert from "node:assert/strict";
import { copyFileSync, mkdirSync } from "node:fs";
import { basename, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { assertWorkerRuntimeReachable, discoverWorkerModules } from "./worker-module-graph.mjs";

const projectRoot = fileURLToPath(new URL("../", import.meta.url));
const workerRoot = resolve(process.argv[2] || join(projectRoot, "worker"));
const outputRoot = resolve(process.argv[3] || join(projectRoot, "dist/server"));
const workerModules = discoverWorkerModules(workerRoot);
assertWorkerRuntimeReachable(workerModules);

mkdirSync(outputRoot, { recursive: true });
for (const source of workerModules.reachableFiles) copyFileSync(source, join(outputRoot, basename(source)));
console.log(`Copied ${workerModules.reachableFiles.length} reachable Worker runtime modules.`);
