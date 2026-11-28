import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { chmodSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import test from "node:test";
import { buildGoogleColabExecutionCode } from "./google_colab_execution_code.js";
import { parseGoogleColabExecutionReceipt } from "./google_colab_result.js";
import { GOOGLE_COLAB_MAX_ARTIFACT_BYTES, GOOGLE_COLAB_MAX_RUNTIME_SECONDS,
  GOOGLE_COLAB_MAX_TOTAL_ARTIFACT_BYTES } from "./google_colab_execution_limits.js";

const manifest = { schema_version: 1, task: "train", entrypoint: "train.py", python_version: "3.11",
  dependencies_lock: "requirements.lock", gpu_profiles: ["T4"],
  outputs: ["metrics.json", "checkpoints/final.pt", "artifacts/result.json"] };

test("Colab execution code pins public source and hash-locked dependencies without embedding credentials", () => {
  const code = buildGoogleColabExecutionCode({ runId: "a".repeat(32), repository: "Owner/Model",
    commit: "b".repeat(40), visibility: "public", manifest, runtimeSeconds: 300, accelerator: "T4" });
  assert.match(code, /https:\/\/github\.com\/owner\/model\.git/);
  assert.match(code, /'fetch', '--depth=1', 'origin', CFG\['commit'\]/);
  assert.match(code, /'--require-hashes'/);
  assert.match(code, /timeout=remaining\(CFG\['runtime_seconds'\]\)/);
  assert.match(code, /deadline = started \+ CFG\['runtime_seconds'\]/);
  assert.match(code, /actual_python != CFG\['python_version'\]/);
  assert.match(code, /GPU_CONTROL_RECEIPT:/);
  assert.match(code, /\.receipt\.json/);
  assert.match(code, /nvidia-smi/);
  assert.match(code, /torch\.cuda\.is_available\(\)/);
  assert.match(code, /GPU_SPEC_MISMATCH/);
  assert.match(code, /def finite_json\(value\):/);
  assert.match(code, /math\.isfinite\(value\)/);
  assert.match(code, /if outcome\['exit_code'\] == 0 and outcome\['metrics'\] is None:\s+outcome\['state'\] = 'failed'\s+outcome\['error_code'\] = 'METRICS_INVALID'/);
  assert.match(code, /stdout=subprocess\.DEVNULL, stderr=subprocess\.DEVNULL/);
  assert.equal((code.match(/capture_output=True, text=True/g) || []).length, 1,
    "only the bounded single-GPU nvidia-smi query may capture output");
  assert.match(code, /process = subprocess\.run\(\[sys\.executable, str\(ROOT \/ CFG\['entrypoint'\]\)\], cwd=str\(ROOT\),\s*timeout=remaining\(CFG\['runtime_seconds'\]\), stdout=subprocess\.DEVNULL,\s*stderr=subprocess\.DEVNULL\)/);
  assert.match(code, new RegExp(String(GOOGLE_COLAB_MAX_ARTIFACT_BYTES)));
  assert.match(code, new RegExp(String(GOOGLE_COLAB_MAX_TOTAL_ARTIFACT_BYTES)));
  assert.doesNotMatch(code, /Bearer |token|secret/i);
  const checked = spawnSync("python3", ["-c", `compile(${JSON.stringify(code)}, '<colab-run>', 'exec')`], { encoding: "utf8" });
  assert.equal(checked.status, 0, checked.stderr);
});

test("Colab execution code rejects mutable, malformed, or overlong plans", () => {
  const valid = { runId: "a".repeat(32), repository: "owner/model", commit: "b".repeat(40), manifest,
    visibility: "public", runtimeSeconds: 300, accelerator: "T4" };
  assert.throws(() => buildGoogleColabExecutionCode({ ...valid, repository: "https://attacker.example/model" }),
    { message: "TRAINING_SOURCE_INVALID" });
  assert.throws(() => buildGoogleColabExecutionCode({ ...valid, commit: "main" }),
    { message: "TRAINING_SOURCE_INVALID" });
  assert.throws(() => buildGoogleColabExecutionCode({ ...valid, runtimeSeconds: GOOGLE_COLAB_MAX_RUNTIME_SECONDS + 1 }),
    { message: "GOOGLE_COLAB_EXECUTION_PLAN_INVALID" });
  assert.throws(() => buildGoogleColabExecutionCode({ ...valid,
    manifest: { ...manifest, entrypoint: "../outside.py" } }),
  { message: "GOOGLE_COLAB_EXECUTION_PLAN_INVALID" });
  assert.throws(() => buildGoogleColabExecutionCode({ ...valid, accelerator: "H100" }),
    { message: "GOOGLE_COLAB_EXECUTION_PLAN_INVALID" });
  assert.throws(() => buildGoogleColabExecutionCode({ ...valid, visibility: "private" }),
    { message: "GOOGLE_COLAB_EXECUTION_PLAN_INVALID" });
});

test("Colab execution rejects missing, malformed, non-finite and unsafe metrics values", () => {
  const fakeRoot = mkdtempSync(join(tmpdir(), "gpu-control-colab-receipt-test-"));
  const runIds = [];
  const bin = join(fakeRoot, "bin");
  const fakeModules = join(fakeRoot, "modules");
  mkdirSync(bin);
  mkdirSync(fakeModules);
  writeFileSync(join(fakeModules, "torch.py"), `
__version__ = 'test'
version = type('Version', (), {'cuda': 'test'})()
cuda = type('Cuda', (), {'is_available': staticmethod(lambda: True),
    'get_device_name': staticmethod(lambda _index: 'Tesla T4'), 'device_count': staticmethod(lambda: 1)})()
`);
  writeFileSync(join(fakeModules, "pip.py"), "raise SystemExit(0)\n");
  for (const [name, body] of [["nvidia-smi", "#!/bin/sh\nprintf 'Tesla T4\\n'\n"],
    ["git", "#!/bin/sh\nexit 0\n"]]) {
    const path = join(bin, name);
    writeFileSync(path, body);
    chmodSync(path, 0o755);
  }

  try {
    for (const [suffix, metricsFile, expectedState] of [
      ["missing", null, "failed"], ["invalid", "not-json", "failed"],
      ["nan", "{\"loss\":NaN}", "failed"], ["nested-infinity", "{\"nested\":[{\"loss\":Infinity}]}", "failed"],
      ["overflow", "{\"loss\":1e999}", "failed"], ["oversized-integer", `{"step":${"9".repeat(400)}}`, "failed"],
      ["empty", "", "failed"], ["finite", "{\"loss\":0.42,\"step\":100}", "succeeded"],
    ]) {
      const runId = randomUUID().replaceAll("-", "");
      runIds.push(runId);
      const root = `/tmp/gpu-control-${runId}`;
      mkdirSync(root);
      writeFileSync(join(root, "requirements.lock"), "");
      writeFileSync(join(root, "train.py"), metricsFile === null ? "pass\n" :
        `from pathlib import Path\nPath('metrics.json').write_text(${JSON.stringify(metricsFile)})\n`);
      const code = buildGoogleColabExecutionCode({ runId, repository: "owner/model", commit: "b".repeat(40),
        visibility: "public", manifest: { ...manifest, python_version: "3.12" },
        runtimeSeconds: 60, accelerator: "T4" }).replace(
        "actual_python = f'{sys.version_info.major}.{sys.version_info.minor}'",
        "actual_python = CFG['python_version']");
      const result = spawnSync("python3", ["-c", code], { encoding: "utf8", env: {
        ...process.env, PATH: `${bin}:${process.env.PATH}`, PYTHONPATH: `${fakeModules}:${process.env.PYTHONPATH || ""}`,
      } });
      assert.equal(result.status, 0, `${result.stderr}\n${result.stdout}`);
      const receiptLine = result.stdout.split(/\r?\n/).find((line) => line.startsWith("GPU_CONTROL_RECEIPT:"));
      assert.ok(receiptLine, result.stdout);
      const receipt = JSON.parse(receiptLine.slice("GPU_CONTROL_RECEIPT:".length));
      assert.doesNotThrow(() => parseGoogleColabExecutionReceipt(receiptLine, { runId,
        repository: "owner/model", commit: "b".repeat(40), outputs: manifest.outputs, accelerator: "T4" }));
      assert.equal(receipt.exit_code, 0, JSON.stringify(receipt));
      assert.equal(receipt.state, expectedState);
      if (expectedState === "failed") {
        assert.equal(receipt.error_code, "METRICS_INVALID");
        assert.equal(receipt.metrics, null);
        if (suffix === "empty") assert.deepEqual(receipt.artifacts, []);
      } else {
        assert.equal(receipt.metrics.loss, 0.42);
        assert.equal(receipt.metrics.step, 100);
      }
      rmSync(root, { recursive: true, force: true });
      rmSync(`/tmp/gpu-control-${runId}.receipt.json`, { force: true });
    }
  } finally {
    for (const runId of runIds) {
      rmSync(`/tmp/gpu-control-${runId}`, { recursive: true, force: true });
      rmSync(`/tmp/gpu-control-${runId}.receipt.json`, { force: true });
    }
    rmSync(fakeRoot, { recursive: true, force: true });
  }
});
