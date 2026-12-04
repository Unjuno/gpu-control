import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { assertWorkerRuntimeReachable, discoverWorkerModules } from "./worker-module-graph.mjs";

function withWorkerFiles(files, callback) {
  const root = mkdtempSync(join(tmpdir(), "gpu-control-worker-graph-"));
  try {
    for (const [path, source] of Object.entries(files)) {
      const destination = join(root, path);
      mkdirSync(join(destination, ".."), { recursive: true });
      writeFileSync(destination, source);
    }
    return callback(root);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test("the Worker graph includes named and wildcard re-export dependencies", () => {
  withWorkerFiles({
    "index.js": 'export { run } from "./facade.js";\n',
    "facade.js": 'export * from "./domain.js";\n',
    "domain.js": "export const run = () => true;\n",
  }, (root) => {
    const modules = discoverWorkerModules(root);
    const entrypoint = join(root, "index.js");
    const facade = join(root, "facade.js");
    const domain = join(root, "domain.js");
    assert.deepEqual(modules.graph.get(entrypoint), [facade]);
    assert.deepEqual(modules.graph.get(facade), [domain]);
    assertWorkerRuntimeReachable(modules);
  });
});

test("one reachability contract rejects unreferenced runtime modules", () => {
  withWorkerFiles({
    "index.js": 'import "./domain.js";\n',
    "domain.js": "export const run = () => true;\n",
    "orphan.js": "export const unused = true;\n",
  }, (root) => assert.throws(() => assertWorkerRuntimeReachable(discoverWorkerModules(root)),
    /Unreachable Worker modules from index\.js: orphan\.js/));
});

test("the Worker graph rejects re-export declarations without a semicolon", () => {
  withWorkerFiles({
    "index.js": 'export { run } from "./domain.js"\n',
    "domain.js": "export const run = () => true;\n",
  }, (root) => assert.throws(() => discoverWorkerModules(root), /static re-export declaration/));
});

test("discovery rejects a cycle before the graph can be packaged", () => {
  withWorkerFiles({
    "index.js": 'import "./domain.js";\n',
    "domain.js": 'import "./index.js";\n',
  }, (root) => assert.throws(() => discoverWorkerModules(root),
    /Worker module cycle: (?:index\.js -> domain\.js -> index\.js|domain\.js -> index\.js -> domain\.js)/));
});

test("the Worker graph rejects dynamic ESM imports", () => {
  withWorkerFiles({
    "index.js": 'import("./domain.js");\n',
    "domain.js": "export const run = () => true;\n",
  }, (root) => assert.throws(() => discoverWorkerModules(root), /dynamic imports make the dependency graph incomplete/));
});

test("the Worker graph rejects CommonJS and classic-script loaders", () => {
  for (const loader of ['require("./domain.js")', 'importScripts("./domain.js")']) {
    withWorkerFiles({
      "index.js": `${loader};\n`,
      "domain.js": "export const run = () => true;\n",
    }, (root) => assert.throws(() => discoverWorkerModules(root),
      /CommonJS or classic-script loading makes the dependency graph incomplete/));
  }
});

test("the Worker graph rejects unresolved local modules and external imports", () => {
  withWorkerFiles({ "index.js": 'import "./missing.js";\n' }, (root) =>
    assert.throws(() => discoverWorkerModules(root), /import is outside the runtime module inventory/));
  withWorkerFiles({ "index.js": 'import "node:crypto";\n' }, (root) =>
    assert.throws(() => discoverWorkerModules(root), /unexpected external Worker import node:crypto/));
});
