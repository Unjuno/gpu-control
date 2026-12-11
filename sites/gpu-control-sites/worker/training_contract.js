import { trainingRuntimeProfileConfigured } from "./training_runtime_profile.js";
export { trainingRuntimeProfileConfigured } from "./training_runtime_profile.js";
import { parseTrainingSource } from "./training_source.js";
import { sha256Hex } from "./sha256.js";
import { readBoundedResponseBytes } from "./http_response_body.js";

export const TRAINING_MANIFEST_PATH = ".gpu-control/experiment.json";
const MANIFEST_PATH = TRAINING_MANIFEST_PATH;
const MAX_MANIFEST_BYTES = 8 * 1024;

function validRelativePythonPath(value) {
  return typeof value === "string" && value.length <= 240 && value.endsWith(".py") &&
    !value.startsWith("/") && value.split("/").every((part) =>
      part && part !== "." && part !== ".." && /^[A-Za-z0-9_.-]+$/.test(part));
}

/** Check existence at the immutable commit; staging still verifies file type. */
export async function probeTrainingEntrypoint(repository, commit, path, fetchImpl = fetch, installationToken = null) {
  const source = parseTrainingSource(repository, commit);
  if (!validRelativePythonPath(path)) throw new Error('TRAINING_SOURCE_FILE_INVALID');
  const encoded = path.split('/').map(encodeURIComponent).join('/');
  const url = new URL(`https://api.github.com/repos/${source.repository}/contents/${encoded}`);
  url.searchParams.set('ref', source.commit);
  let response;
  try {
    response = await fetchImpl(url.toString(), { method:'HEAD', redirect:'manual',
      headers:{accept:'application/vnd.github+json','user-agent':'gpu-control-sites',
        'x-github-api-version':'2022-11-28', ...(installationToken ? {authorization:`Bearer ${installationToken}`} : {})},
      signal:AbortSignal.timeout(5000) });
  } catch { throw new Error('TRAINING_GITHUB_LOOKUP_FAILED'); }
  if (response.status === 404) throw new Error('TRAINING_SOURCE_FILE_INVALID');
  if (response.status === 403 || response.status === 429) throw new Error('TRAINING_GITHUB_RATE_LIMITED');
  if (response.status !== 200) throw new Error('TRAINING_GITHUB_LOOKUP_FAILED');
  return 'present_not_type_verified';
}

function validOutputPath(value) {
  if (typeof value !== "string" || value.length > 240 || value.startsWith("/") || value.includes("*")) return false;
  const parts = value.split("/");
  if (parts.some((part) => !part || part === "." || part === ".." || !/^[A-Za-z0-9_.-]+$/.test(part))) return false;
  return value === "metrics.json" || /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(value) ||
    value.startsWith("artifacts/") && parts.length >= 2;
}

function validManifest(value) {
  const keys = ["dependencies_lock", "entrypoint", "gpu_profiles", "outputs", "python_version", "schema_version", "task"];
  const hasKagglePackages = value && Object.hasOwn(value, 'kaggle_runtime_packages');
  const hasArguments = value && Object.hasOwn(value, 'arguments');
  const hasPythonpath = value && Object.hasOwn(value, 'pythonpath');
  const hasModule = value && Object.hasOwn(value, 'entrypoint_module');
  const packages = hasKagglePackages ? value.kaggle_runtime_packages : null;
  if (!value || typeof value !== "object" || Array.isArray(value) ||
      Object.keys(value).sort().join(",") !== [...keys, ...(hasKagglePackages ? ['kaggle_runtime_packages'] : []),
        ...(hasArguments ? ['arguments'] : []), ...(hasPythonpath ? ['pythonpath'] : []),
        ...(hasModule ? ['entrypoint_module'] : [])].sort().join(',') ||
      (hasModule && (typeof value.entrypoint_module !== 'string' || value.entrypoint_module.length > 240 ||
        !/^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$/.test(value.entrypoint_module))) ||
      (hasArguments && (!Array.isArray(value.arguments) || value.arguments.length > 16 ||
        value.arguments.some(arg => typeof arg !== 'string' || !arg || new TextEncoder().encode(arg).length > 256 ||
          /[\u0000-\u001f\u007f]/.test(arg)))) ||
      (hasPythonpath && (!Array.isArray(value.pythonpath) || value.pythonpath.length < 1 || value.pythonpath.length > 4 ||
        new Set(value.pythonpath).size !== value.pythonpath.length || value.pythonpath.some(path =>
          typeof path !== 'string' || path.length > 240 || (path !== '.' && path.split('/').some(part =>
            !part || part === '.' || part === '..' || !/^[A-Za-z0-9_.-]+$/.test(part)))))) ||
      (hasKagglePackages && (!packages || typeof packages !== 'object' || Array.isArray(packages) ||
        Object.keys(packages).length < 1 || Object.keys(packages).length > 32 ||
        Object.entries(packages).some(([name, version]) => !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name) ||
          name.length > 128 || typeof version !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9.!+_-]{0,127}$/.test(version)))) ||
      value.schema_version !== 1 ||
      !["train", "evaluate"].includes(value.task) ||
      !validRelativePythonPath(value.entrypoint) ||
      !["3.11", "3.12", "3.13"].includes(value.python_version) ||
      typeof value.dependencies_lock !== "string" || value.dependencies_lock.length > 240 ||
      value.dependencies_lock.startsWith("/") ||
      !value.dependencies_lock.split("/").every((part) =>
        part && part !== "." && part !== ".." && /^[A-Za-z0-9_.-]+$/.test(part)) ||
      !value.dependencies_lock.endsWith(".lock") ||
      !Array.isArray(value.gpu_profiles) || value.gpu_profiles.length < 1 || value.gpu_profiles.length > 2 ||
      value.gpu_profiles.some((profile) => !["T4", "L4"].includes(profile)) ||
      new Set(value.gpu_profiles).size !== value.gpu_profiles.length ||
      !Array.isArray(value.outputs) || value.outputs.length > 16 ||
      new Set(value.outputs).size !== value.outputs.length || value.outputs.some((path) => !validOutputPath(path))) {
    return false;
  }
  if (hasModule) {
    const relative = value.entrypoint_module.replaceAll('.', '/') + '.py';
    const roots = ['.', ...(value.pythonpath || [])];
    if (!roots.some((root) => (root === '.' ? relative : `${root}/${relative}`) === value.entrypoint)) return false;
  }
  return true;
}

export function validateDependencyLock(bytes, runtimePackages = null) {
  if (!(bytes instanceof Uint8Array) || bytes.byteLength < 1 || bytes.byteLength > 64 * 1024) return false;
  let text;
  try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
  catch { return false; }
  const packages = new Set();
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const [requirement, ...hashes] = line.split(/\s+/);
    const match = /^([A-Za-z0-9][A-Za-z0-9_.-]{0,127})==([A-Za-z0-9][A-Za-z0-9.!+_-]{0,127})$/.exec(requirement || "");
    if (!match || hashes.length < 1 || hashes.some((value) => !/^--hash=sha256:[0-9a-f]{64}$/.test(value))) return false;
    const normalized = match[1].replace(/[-_.]+/g, "-").toLowerCase();
    if (packages.has(normalized) ||
        Object.hasOwn(runtimePackages ?? {}, normalized) && runtimePackages[normalized] !== match[2]) return false;
    packages.add(normalized);
    if (packages.size > 128) return false;
  }
  return packages.size > 0 || Boolean(runtimePackages);
}

/** Build explicit owner-provided experiment data without modifying the Git commit. */
export async function inlineTrainingSourceContract(repository, commit, manifest, lockText, fetchImpl = fetch, installationToken = null) {
  const source=parseTrainingSource(repository,commit);
  if (!validManifest(manifest) || manifest.dependencies_lock !== '.gpu-control/generated-requirements.lock' ||
      typeof lockText !== 'string') throw new Error('TRAINING_EXPERIMENT_MANIFEST_INVALID');
  if (lockText.split(/\r?\n/).some(line => line.trim().startsWith('#') && line.trim() !== '# no additional wheels'))
    throw new Error('TRAINING_EXPERIMENT_MANIFEST_INVALID');
  const manifestJson=JSON.stringify(manifest), manifestBytes=new TextEncoder().encode(manifestJson),
    lockBytes=new TextEncoder().encode(lockText);
  if (manifestBytes.length > MAX_MANIFEST_BYTES || lockBytes.length < 1 || lockBytes.length > 32768 ||
      new TextEncoder().encode(JSON.stringify({manifest_json:manifestJson,lock_text:lockText})).length > 49152 ||
      !validateDependencyLock(lockBytes,manifest.kaggle_runtime_packages))
    throw new Error('TRAINING_EXPERIMENT_MANIFEST_INVALID');
  // Probe only fixed paths at the selected commit. A successful HEAD is not
  // proof that an entrypoint is a safe regular file; trusted staging checks it.
  const paths=[manifest.entrypoint,MANIFEST_PATH,manifest.dependencies_lock];
  let statuses;
  try {
    statuses=await Promise.all(paths.map(async path => {
      const encoded=path.split('/').map(encodeURIComponent).join('/');
      const url=new URL(`https://api.github.com/repos/${source.repository}/contents/${encoded}`);
      url.searchParams.set('ref',source.commit);
      const response=await fetchImpl(url.toString(),{method:'HEAD',redirect:'manual',
        headers:{accept:'application/vnd.github+json','user-agent':'gpu-control-sites',
          'x-github-api-version':'2022-11-28',...(installationToken ? {authorization:`Bearer ${installationToken}`} : {})},
        signal:AbortSignal.timeout(5000)});
      return response.status;
    }));
  } catch { throw new Error('TRAINING_GITHUB_LOOKUP_FAILED'); }
  if (statuses[0] === 404) throw new Error('TRAINING_SOURCE_FILE_INVALID');
  if (statuses[0] !== 200 || statuses.slice(1).some(status => ![200,404].includes(status)))
    throw new Error('TRAINING_GITHUB_LOOKUP_FAILED');
  if (statuses[1] === 200 || statuses[2] === 200) throw new Error('TRAINING_EXPERIMENT_OVERLAY_CONFLICT');
  return {repository:source.repository,commit:source.commit,manifest_path:'plan://experiment',manifest,
    manifest_sha256:await sha256Hex(manifestBytes),
    dependency_lock:{path:manifest.dependencies_lock,size_bytes:lockBytes.length,sha256:await sha256Hex(lockBytes),bytes:lockBytes},
    experiment_overlay:{manifest_json:manifestJson,lock_text:lockText},entrypoint_presence:'present_not_type_verified',
    source_readiness:sourceManifestReadiness(manifest,lockBytes)};
}


export async function trainingRuntimeProfileFingerprint(executionConfig, now = Math.floor(Date.now() / 1000)) {
  if (!trainingRuntimeProfileConfigured(executionConfig, now) ||
      !trainingControlPlaneConfigured(executionConfig.control_plane_sha)) return null;
  const fields = ["image_id", "python_version", "hourly_microusd", "staging_hourly_microusd", "quote_expires_at",
    "max_runtime_seconds", "max_cost_microusd", "monthly_microusd", "control_plane_sha"];
  const canonical = JSON.stringify(fields.map((field) => executionConfig[field]));
  return sha256Hex(canonical);
}

export function trainingControlPlaneConfigured(controlPlaneSha) {
  return typeof controlPlaneSha === "string" && /^[0-9a-f]{40}$/.test(controlPlaneSha);
}

function sourceManifestReadiness(manifest, lockfile) {
  const checks = {
    immutable_source: true,
    entrypoint: validRelativePythonPath(manifest.entrypoint),
    supported_python: ["3.11", "3.12", "3.13"].includes(manifest.python_version),
    dependency_lock_path: typeof manifest.dependencies_lock === "string" && manifest.dependencies_lock.endsWith(".lock"),
    dependency_lock_present_at_commit: Boolean(lockfile),
    dependency_lock_has_exact_versions_and_hashes: validateDependencyLock(lockfile, manifest.kaggle_runtime_packages),
    supported_gpu_profile: manifest.gpu_profiles.some((profile) => ["T4", "L4"].includes(profile)),
    checkpoint_output: manifest.outputs.some((output) => /(^|\/)(checkpoint|checkpoints)(\/|$)/i.test(output)),
    metrics_output: manifest.outputs.includes("metrics.json"),
  };
  const missing = Object.entries(checks).filter(([, ok]) => !ok).map(([key]) => key);
  return { checks, missing, ready: missing.length === 0 };
}

function manifestReadiness(manifest, lockfile, executionConfig) {
  const source = sourceManifestReadiness(manifest, lockfile);
  const checks = source.checks;
  const missing = [...source.missing];
  if (manifest.kaggle_runtime_packages) missing.push('provider_runtime_packages_unsupported');
  if (Object.hasOwn(manifest,'arguments') || Object.hasOwn(manifest,'pythonpath') ||
      Object.hasOwn(manifest,'entrypoint_module')) missing.push('provider_arguments_unsupported');
  const runtimeConfigured = trainingRuntimeProfileConfigured(executionConfig);
  if (!runtimeConfigured) missing.push("reviewed_runtime_image_and_provider_quote");
  else if (manifest.python_version !== executionConfig.python_version) missing.push("runtime_python_version_mismatch");
  return { checks, missing, ready: missing.length === 0 };
}

async function readPublicFile(repository, path, commit, maxBytes, fetchImpl, installationToken = null) {
  const encodedPath = path.split("/").map(encodeURIComponent).join("/");
  const url = new URL(`https://api.github.com/repos/${repository}/contents/${encodedPath}`);
  url.searchParams.set("ref", commit);
  let response;
  try {
    response = await fetchImpl(url.toString(), { method: "GET", redirect: "manual",
      headers: { accept: "application/vnd.github+json", "user-agent": "gpu-control-sites", "x-github-api-version": "2022-11-28",
        ...(installationToken ? { authorization: `Bearer ${installationToken}` } : {}) },
      signal: AbortSignal.timeout(5_000) });
  } catch {
    throw new Error("TRAINING_GITHUB_LOOKUP_FAILED");
  }
  const value = await boundedJson(response, maxBytes * 2);
  if (!value || value.type !== "file" || value.path !== path || value.encoding !== "base64" ||
      !Number.isSafeInteger(value.size) || value.size < 1 || value.size > maxBytes ||
      typeof value.content !== "string") throw new Error("TRAINING_SOURCE_FILE_INVALID");
  const encoded = value.content.replace(/\s/g, "");
  if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) {
    throw new Error("TRAINING_SOURCE_FILE_INVALID");
  }
  let bytes;
  try { bytes = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0)); }
  catch { throw new Error("TRAINING_SOURCE_FILE_INVALID"); }
  if (bytes.byteLength !== value.size || bytes.byteLength > maxBytes) throw new Error("TRAINING_SOURCE_FILE_INVALID");
  return bytes;
}

async function boundedJson(response, maxBytes) {
  if (!response.ok) {
    if (response.status === 404) throw new Error("TRAINING_EXPERIMENT_MANIFEST_NOT_FOUND");
    if (response.status === 403 || response.status === 429) throw new Error("TRAINING_GITHUB_RATE_LIMITED");
    throw new Error("TRAINING_GITHUB_LOOKUP_FAILED");
  }
  const bytes = await readBoundedResponseBytes(response, {
    maxBytes, tooLargeCode: "TRAINING_EXPERIMENT_MANIFEST_TOO_LARGE",
    missingBodyCode: "TRAINING_GITHUB_RESPONSE_INVALID",
  });
  try { return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID"); }
}

export function validateTrainingManifest(value) {
  return validManifest(value);
}

export async function readTrainingSourceContract(repository, commit, fetchImpl = fetch, installationToken = null) {
  const source = parseTrainingSource(repository, commit);
  const url = new URL(`https://api.github.com/repos/${source.repository}/contents/${MANIFEST_PATH}`);
  url.searchParams.set("ref", source.commit);
  let response;
  try {
    response = await fetchImpl(url.toString(), { method: "GET", redirect: "manual",
      headers: { accept: "application/vnd.github+json", "user-agent": "gpu-control-sites", "x-github-api-version": "2022-11-28",
        ...(installationToken ? { authorization: `Bearer ${installationToken}` } : {}) },
      signal: AbortSignal.timeout(5_000) });
  } catch {
    throw new Error("TRAINING_GITHUB_LOOKUP_FAILED");
  }
  const value = await boundedJson(response, MAX_MANIFEST_BYTES * 2);
  if (Number.isSafeInteger(value?.size) && value.size > MAX_MANIFEST_BYTES) {
    throw new Error("TRAINING_EXPERIMENT_MANIFEST_TOO_LARGE");
  }
  if (!value || value.type !== "file" || value.path !== MANIFEST_PATH ||
      value.encoding !== "base64" || value.size < 2 || value.size > MAX_MANIFEST_BYTES ||
      typeof value.content !== "string") throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID");
  const encoded = value.content.replace(/\s/g, "");
  if (!/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(encoded)) {
    throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID");
  }
  let manifestBytes;
  try { manifestBytes = Uint8Array.from(atob(encoded), (char) => char.charCodeAt(0)); }
  catch { throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID"); }
  if (manifestBytes.byteLength !== value.size || manifestBytes.byteLength > MAX_MANIFEST_BYTES) {
    throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID");
  }
  let manifest;
  try { manifest = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(manifestBytes)); }
  catch { throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID"); }
  if (!validManifest(manifest)) throw new Error("TRAINING_EXPERIMENT_MANIFEST_INVALID");
  let lockBytes;
  try {
    lockBytes = await readPublicFile(source.repository, manifest.dependencies_lock, source.commit,
      64 * 1024, fetchImpl, installationToken);
  } catch (error) {
    if (error?.message === "TRAINING_GITHUB_LOOKUP_FAILED") throw error;
    lockBytes = null;
  }
  const lockSha256 = lockBytes ? await sha256Hex(lockBytes) : null;
  const sourceReadiness = sourceManifestReadiness(manifest, lockBytes);
  return { repository: source.repository, commit: source.commit, manifest_path: MANIFEST_PATH,
    manifest, manifest_sha256: await sha256Hex(manifestBytes),
    dependency_lock: lockBytes ? { path: manifest.dependencies_lock, size_bytes: lockBytes.byteLength,
      sha256: lockSha256, bytes: lockBytes } : { path: manifest.dependencies_lock, state: "unavailable" },
    source_readiness: sourceReadiness };
}

/** Add a provider runtime profile to the source-only manifest contract. */
export async function readPublicTrainingContract(repository, commit, fetchImpl = fetch, installationToken = null,
  executionConfig = null) {
  const sourceContract = await readTrainingSourceContract(repository, commit, fetchImpl, installationToken);
  const readiness = manifestReadiness(sourceContract.manifest, sourceContract.dependency_lock.bytes || null, executionConfig);
  const { bytes: _lockBytes, ...dependencyLock } = sourceContract.dependency_lock;
  return { ...sourceContract, dependency_lock: dependencyLock,
    readiness, execution_available: readiness.ready,
    execution_blocking_reason: readiness.ready ? null :
      readiness.missing.length === 1 && readiness.missing[0] === "reviewed_runtime_image_and_provider_quote"
        ? "CUSTOM_TRAINING_RUNTIME_NOT_CONNECTED" :
      readiness.missing.includes("runtime_python_version_mismatch")
        ? "TRAINING_RUNTIME_PYTHON_MISMATCH" : "TRAINING_MANIFEST_OR_LOCK_INVALID" };
}
