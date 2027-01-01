import {kaggleComputeReceipts,kaggleReleaseFields} from './kaggle_compute_evidence.js';
import {kaggleMachine,kaggleProgress} from './kaggle_progress.js';
import {runpodFundingSql} from './owner_runpod_prepaid.js';
import {kaggleRecoveryFor,pendingKaggleRecords,unresolvedKaggleFields} from './kaggle_pending_history.js';
import {readProviderObservation, readProviderResult, savedFailure, savedGpuObservation, savedResultDetails,
  savedStatusSummary} from './training_stored_record.js';
import { ownerTrainingExecutionConfig, trainingRuntimeProfileConfigured } from "./training_runtime_profile.js";
import { mapTrainingConfiguration } from "./map_training_configuration.js";
import { readBoundedResponseBytes } from "./http_response_body.js";

export function validRelativePythonPath(value) {
  return typeof value === "string" && value.length <= 240 && value.endsWith(".py") &&
    !value.startsWith("/") && value.split("/").every((part) =>
      part && part !== "." && part !== ".." && /^[A-Za-z0-9_.-]+$/.test(part));
}

// The filename distinguishes same-commit experiments. Never return inline
// arguments, arbitrary stored text, source data or the lock file in history.
function historyIdentity({history_entrypoint,...item}) {
  return validRelativePythonPath(history_entrypoint) ? {...item, entrypoint:history_entrypoint} : item;
}

export const MAP_TRAINING_REPOSITORY = "unjuno/model-as-a-paper";

// Rows created before migration, including old-worker inserts during rollout,
// keep the historic repository-based routing without modifying their history.
export function resolveRegistrationLane(row) {
  if (row.execution_kind !== "legacy_unclassified") return row;
  return { ...row, execution_kind: row.repository === MAP_TRAINING_REPOSITORY
    ? "map_training" : "owner_selected_python" };
}

// Parse a source reference without accepting arbitrary network destinations.
export function parseTrainingRepository(repository) {
  if (typeof repository !== "string") throw new Error("TRAINING_SOURCE_INVALID");
  const slug = repository.startsWith("https://github.com/")
    ? repository.slice("https://github.com/".length)
    : repository;
  const parts = slug.split("/");
  if (parts.length !== 2 ||
      !/^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/.test(parts[0]) ||
      !/^[A-Za-z0-9_.-]{1,100}$/.test(parts[1]) ||
      [".", ".."].includes(parts[1]) || repository.trim() !== repository) {
    throw new Error("TRAINING_SOURCE_INVALID");
  }
  return slug.toLowerCase();
}

export function parseTrainingSource(repository, commit) {
  const slug = parseTrainingRepository(repository);
  if (typeof commit !== "string" || commit.length !== 40 || !/^[0-9a-f]{40}$/.test(commit)) {
    throw new Error("TRAINING_SOURCE_INVALID");
  }
  return { repository: slug.toLowerCase(), commit };
}

async function readGithubJson(response) {
  if (response.status === 404) throw new Error("TRAINING_GITHUB_REPOSITORY_NOT_PUBLIC");
  if (response.status === 403 || response.status === 429) throw new Error("TRAINING_GITHUB_RATE_LIMITED");
  if (!response.ok) throw new Error("TRAINING_GITHUB_LOOKUP_FAILED");
  const bytes = await readBoundedResponseBytes(response, {
    maxBytes: 16_384, tooLargeCode: "TRAINING_GITHUB_RESPONSE_TOO_LARGE",
    missingBodyCode: "TRAINING_GITHUB_RESPONSE_INVALID",
  });
  try {
    return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw new Error("TRAINING_GITHUB_RESPONSE_INVALID");
  }
}

export function validGithubBranch(branch) {
  return typeof branch === "string" && branch.length <= 255 &&
    /^[A-Za-z0-9._/-]+$/.test(branch) && !branch.startsWith("/") &&
    !branch.endsWith("/") && !branch.endsWith(".") && !branch.includes("..") &&
    !branch.includes("//") && !branch.includes("@{") &&
    branch.split("/").every((part) => part && part !== "." && part !== ".." && !part.endsWith(".lock"));
}

// Resolve a public repository anonymously or a private repository only with
// the exact-repository installation token minted by the owner's GitHub App.
// The ChatGPT GitHub connector's OAuth token is not available to this Worker.
export async function resolvePublicDefaultBranchCommit(repository, fetchImpl = fetch, installationToken = null, selectedBranch = null) {
  const slug = parseTrainingRepository(repository);
  if (selectedBranch !== null && !validGithubBranch(selectedBranch)) throw new Error('TRAINING_SOURCE_INVALID');
  const headers = { accept: "application/vnd.github+json", "user-agent": "gpu-control-sites", "x-github-api-version": "2022-11-28",
    ...(installationToken ? { authorization: `Bearer ${installationToken}` } : {}) };
  const request = async (url) => {
    let response;
    try {
      response = await fetchImpl(url, { method: "GET", headers, redirect: "manual",
        signal: AbortSignal.timeout(5_000) });
    } catch {
      throw new Error("TRAINING_GITHUB_LOOKUP_FAILED");
    }
    return readGithubJson(response);
  };
  const metadata = await request(`https://api.github.com/repos/${slug}`);
  if (!metadata || typeof metadata.private !== "boolean" || (metadata.private && !installationToken) || metadata.archived === true ||
      !validGithubBranch(metadata.default_branch)) {
    throw new Error(metadata?.archived === true ? "TRAINING_GITHUB_REPOSITORY_ARCHIVED"
      : metadata?.private === true ? "TRAINING_GITHUB_PRIVATE_REQUIRES_APP"
        : "TRAINING_GITHUB_RESPONSE_INVALID");
  }
  if (selectedBranch !== null) {
    const branch = await request(`https://api.github.com/repos/${slug}/branches/${encodeURIComponent(selectedBranch)}`);
    if (branch?.name !== selectedBranch || typeof branch?.commit?.sha !== 'string' ||
        !/^[a-f0-9]{40}$/.test(branch.commit.sha)) throw new Error('TRAINING_GITHUB_DEFAULT_COMMIT_UNAVAILABLE');
    return {repository:slug,commit:branch.commit.sha,default_branch:metadata.default_branch,
      selected_branch:selectedBranch,visibility:metadata.private ? 'private' : 'public'};
  }
  const commitsUrl = new URL(`https://api.github.com/repos/${slug}/commits`);
  commitsUrl.searchParams.set("sha", metadata.default_branch);
  commitsUrl.searchParams.set("per_page", "1");
  const commits = await request(commitsUrl.toString());
  const commit = Array.isArray(commits) ? commits[0]?.sha : null;
  if (typeof commit !== "string" || !/^[0-9a-f]{40}$/.test(commit)) {
    throw new Error("TRAINING_GITHUB_DEFAULT_COMMIT_UNAVAILABLE");
  }
  return { repository: slug, commit, default_branch: metadata.default_branch,
    visibility: metadata.private ? "private" : "public" };
}

export async function verifyGithubCommit(repository, commit, fetchImpl = fetch, installationToken = null) {
  const source = parseTrainingSource(repository, commit);
  let response;
  try {
    response = await fetchImpl(`https://api.github.com/repos/${source.repository}/git/commits/${source.commit}`, {
      method: "GET", redirect: "manual", headers: { accept: "application/vnd.github+json", "user-agent": "gpu-control-sites",
        "x-github-api-version": "2022-11-28",
        ...(installationToken ? { authorization: `Bearer ${installationToken}` } : {}) },
      signal: AbortSignal.timeout(5_000),
    });
  } catch { throw new Error("TRAINING_GITHUB_LOOKUP_FAILED"); }
  const value = await readGithubJson(response);
  if (value?.sha !== source.commit) throw new Error("TRAINING_GITHUB_COMMIT_UNAVAILABLE");
  // Git's commit endpoint does not include repository visibility. Fetch the
  // repository itself; missing metadata must never turn a private source into
  // an assumed public one.
  let metadataResponse;
  try {
    metadataResponse = await fetchImpl(`https://api.github.com/repos/${source.repository}`, {
      method: "GET", redirect: "manual", headers: { accept: "application/vnd.github+json", "user-agent": "gpu-control-sites",
        "x-github-api-version": "2022-11-28", ...(installationToken ? { authorization: `Bearer ${installationToken}` } : {}) },
      signal: AbortSignal.timeout(5_000),
    });
  } catch { throw new Error("TRAINING_GITHUB_LOOKUP_FAILED"); }
  const metadata = await readGithubJson(metadataResponse);
  if (typeof metadata?.private !== "boolean") throw new Error("TRAINING_GITHUB_RESPONSE_INVALID");
  if (metadata.private && !installationToken) throw new Error("TRAINING_GITHUB_PRIVATE_REQUIRES_APP");
  return { ...source, visibility: metadata.private ? "private" : "public" };
}

export async function registerTrainingSource(db, owner, input, { resolveCommit = resolvePublicDefaultBranchCommit,
  executionKind = null } = {}) {
  const repository = parseTrainingRepository(input.repository);
  const lane = executionKind || (repository === MAP_TRAINING_REPOSITORY ? "map_training" : "owner_selected_python");
  const hasMapOverrides = input.dataset !== undefined || input.run_name !== undefined || input.steps !== undefined;
  if (hasMapOverrides && lane !== "map_training") return {
    schema_version: 2, status: "blocked",
    human_summary: "dataset、run_name、stepsの登録設定は現在MAP-44Mでのみ利用できます。",
    machine_state: { repository, ...(input.commit ? { commit: input.commit } : {}) }, next_allowed_actions: [],
    blocking_reason: "TRAINING_PROFILE_UNAVAILABLE",
  };
  const resolved = input.commit === undefined
    ? await resolveCommit(repository)
    : { repository, commit: input.commit, visibility: "unspecified" };
  const { commit } = parseTrainingSource(repository, resolved.commit);
  const id = crypto.randomUUID().replaceAll("-", "");
  await db.prepare(`INSERT INTO training_registrations (id, owner_id, repository, source_sha, created_at, execution_kind)
    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(owner_id, repository, source_sha) DO NOTHING`)
    .bind(id, owner, repository, commit, Math.floor(Date.now() / 1000), lane).run();
  const row = resolveRegistrationLane(await db.prepare(`SELECT id, repository, source_sha, execution_kind FROM training_registrations
    WHERE owner_id = ? AND repository = ? AND source_sha = ?`).bind(owner, repository, commit).first());
  if (row.execution_kind !== lane) return { schema_version: 2, status: "blocked",
    human_summary: "このコミットは別の実行経路ですでに登録されています。既存の実験履歴を維持するため、自動で切り替えません。",
    machine_state: { repository, commit, existing_execution_kind: row.execution_kind,
      requested_execution_kind: lane }, next_allowed_actions: ["training_list"],
    blocking_reason: "TRAINING_REGISTRATION_LANE_CONFLICT" };
  let executionSpecId;
  const execution = row.execution_kind === "map_training"
    ? { dataset: input.dataset ?? "papers", run_name: input.run_name ?? "map44m", steps: input.steps ?? 100000 }
    : {};
  if (Object.keys(execution).length) {
    const spec = JSON.stringify(execution);
    await db.prepare(`INSERT INTO training_execution_specs (id, owner_id, registration_id, spec_json, created_at)
      VALUES (?, ?, ?, ?, ?) ON CONFLICT(owner_id, registration_id, spec_json) DO NOTHING`)
      .bind(crypto.randomUUID().replaceAll("-", ""), owner, row.id, spec, Math.floor(Date.now() / 1000)).run();
    const saved = await db.prepare(`SELECT id FROM training_execution_specs
      WHERE owner_id=? AND registration_id=? AND spec_json=?`).bind(owner, row.id, spec).first();
    executionSpecId = saved.id;
  }
  return { schema_version: 2, status: "ok",
    human_summary: executionSpecId
      ? "MAP-44Mの設定済み固定コミットと学習設定を登録しました。既定ブランチの最新コミットとは限りません。training_listで実行プロファイルを確認できます。"
      : resolved.visibility === "public"
        ? "GitHubの既定ブランチのコミットを固定しました。実行依頼ならtraining_prepareで検証と計画保存に進みます。確認だけならtraining_previewを使います。"
        : "学習ソースを登録しました。実行依頼ならtraining_prepareで検証と計画保存に進みます。確認だけならtraining_previewを使います。",
    machine_state: { registration_id: row.id, repository: row.repository, commit: row.source_sha,
      execution_kind: row.execution_kind,
      ...(resolved.visibility === "public" ? { visibility: resolved.visibility, default_branch: resolved.default_branch } : {}),
      ...(executionSpecId ? { execution_spec_id: executionSpecId } : {}),
      state: "registered" },
    next_allowed_actions: executionSpecId ? ["training_list"] : ["training_prepare","training_preview"], blocking_reason: null };
}

function hasConfiguredExecutionProfile(row, env) {
  const config = mapTrainingConfiguration(env);
  if (row.execution_kind === "owner_selected_python") {
    return trainingRuntimeProfileConfigured(ownerTrainingExecutionConfig(env));
  }
  if (row.commit !== config.source_sha) return false;
  const imageId = config.image_id;
  if (imageId) return /^im-[A-Za-z0-9]{8,128}$/.test(imageId);
  return /^sha256:[0-9a-f]{64}$/.test(config.image_digest || "");
}

// Never send raw plan JSON or executable inputs to a history client.
const historyColumns = `p.id AS run_id, r.repository, r.source_sha AS "commit",
    CASE WHEN json_valid(p.plan_json) THEN CASE json_extract(p.plan_json,'$.provider')
      WHEN 'modal' THEN 'modal' WHEN 'huggingface_space' THEN 'huggingface_space'
      WHEN 'runpod_gpu' THEN 'runpod_gpu' WHEN 'kaggle' THEN 'kaggle' END END AS provider,
    CASE WHEN json_valid(p.plan_json) THEN CASE json_extract(p.plan_json,'$.manifest.task')
      WHEN 'evaluate' THEN 'evaluate' WHEN 'train' THEN 'train' END END AS task,
    CASE WHEN json_valid(p.plan_json) THEN CASE WHEN json_type(p.plan_json,'$.manifest.entrypoint')='text'
      AND length(json_extract(p.plan_json,'$.manifest.entrypoint')) BETWEEN 1 AND 240
      THEN json_extract(p.plan_json,'$.manifest.entrypoint') END END AS history_entrypoint`;

// Both modes use the same owner-bound dispatch rows. Only an explicit
// single-run request includes result details, even beyond the history page.
async function readDispatchHistory(db,owner,runId=null) {
  const { results: storedRuns } = await db.prepare(`SELECT ${historyColumns},
      p.dispatch_claimed_at, p.dispatch_rejection, p.cleanup_confirmed_at, p.provider_result_json, p.provider_observation_json, p.cancel_requested_at,
      p.fingerprint AS saved_fingerprint,
      CASE WHEN json_valid(p.plan_json) THEN CASE
        WHEN json_extract(p.plan_json,'$.execution_kind')='owner_selected_python'
          AND json_extract(p.plan_json,'$.accelerator')='NvidiaTeslaT4'
          AND json_type(p.plan_json,'$.gpu_count')='integer'
          AND json_extract(p.plan_json,'$.gpu_count')=1
        THEN 'NvidiaTeslaT4' END END AS kaggle_profile,
      CASE WHEN json_valid(p.plan_json) THEN CASE
        WHEN json_extract(p.plan_json,'$.accelerator')='ZeroGPU'
          AND json_extract(p.plan_json,'$.gpu_count')=1
          AND json_type(p.plan_json,'$.gpu_count')='integer'
        THEN json_extract(p.plan_json,'$.expected_space_revision') END END AS hf_revision
    FROM training_plans p JOIN training_registrations r
      ON p.registration_id=r.id AND p.owner_id=r.owner_id
    WHERE p.owner_id=? AND p.dispatch_claimed_at IS NOT NULL
      ${runId ? 'AND p.id=?' : ''}
    ORDER BY p.dispatch_claimed_at DESC, p.id DESC LIMIT 50`).bind(...(runId ? [owner,runId] : [owner])).all();
  const receipts=await kaggleComputeReceipts(db,owner,storedRuns.filter(r=>r.provider==='kaggle' &&
    r.provider_result_json && !r.dispatch_rejection).map(r=>r.run_id));
  return storedRuns.map(({ provider_result_json: resultJson, provider_observation_json: observationJson,
    dispatch_rejection, cleanup_confirmed_at, cancel_requested_at, saved_fingerprint, hf_revision, kaggle_profile, ...run }) => {
    const result=readProviderResult(resultJson);
    const observation=readProviderObservation(observationJson);
    const observedState=observation?.state;
    const notebook=run.provider==='kaggle'?kaggleProgress(observation):{};
    const state = result
      ? result.state : dispatch_rejection ? 'blocked' : cancel_requested_at != null ? "cancel_requested" : observedState || "dispatching";
    return { ...historyIdentity(run), state, result_available: Boolean(result),
      ...(runId && result && !dispatch_rejection ? savedResultDetails(run,result) : {}),
      ...(!dispatch_rejection ? savedGpuObservation(run,result,saved_fingerprint,hf_revision) : {}),
      ...notebook,
      ...(runId && !dispatch_rejection && kaggle_profile==='NvidiaTeslaT4' && notebook.provider_state==='complete' &&
          result?.state==='completed_gpu_unverified' && result.execution_kind==='owner_selected_python' &&
          result.exit_code===0 && result.gpu_used===null
        ? {...kaggleMachine(kaggle_profile),machine_evidence:'requested_profile_only'} : {}),
      cleanup_state: state==='blocked' ? 'not_required' : cleanup_confirmed_at !== null ? "confirmed" : "unknown",
      ...(notebook.provider_state==='complete' ? kaggleReleaseFields(receipts.get(run.run_id),saved_fingerprint,result) : {}),
      ...(state==='blocked' ? {submitted:false,resubmit_allowed:false} : {}),
        ...(state==='blocked' && run.provider==='runpod_gpu' && dispatch_rejection==='RUNPOD_DEPENDENCY_SIZE_EXCEEDED' ?
          {reason:'RUNPOD_DEPENDENCY_SIZE_EXCEEDED',staging_cleanup_state:'confirmed',staging_reservation_retained:true} : {}),
      ...(observedState === 'cleanup_pending' && ['completed','failed','timed_out','cancelled'].includes(observation?.provider_terminal_state)
        ? {provider_terminal_state:observation.provider_terminal_state} : {}),
      ...(!dispatch_rejection ? savedFailure(run,result) : {}),
      ...(observation?.observed_at ? { observed_at: observation.observed_at } : {}) };
  });
}

export async function savedTrainingStatus(env,owner,runId) {
  if (typeof runId!=='string' || !/^[a-f0-9]{32}$/.test(runId)) throw new Error('INVALID_ARGUMENTS');
  const [run]=await readDispatchHistory(env.DB,owner,runId);
  if (!run || run.run_id!==runId) throw new Error('RUN_NOT_FOUND');
  const recovery=run.provider==='kaggle' && !run.result_available && run.cleanup_state==='unknown'
    ? kaggleRecoveryFor(await pendingKaggleRecords(env,owner,runId),run) : null;
  const snapshot={...run,saved_only:true,provider_contacted:false};
  if (recovery?.run_id===runId) return {schema_version:2,status:'blocked',blocking_reason:recovery.reason,
    human_summary:recovery.owner_action, machine_state:{...snapshot,...unresolvedKaggleFields(recovery.reason),
      kaggle_recovery:recovery},next_allowed_actions:[]};
  return {schema_version:2,status:'ok',blocking_reason:null,next_allowed_actions:[],
    human_summary:savedStatusSummary(run),
    machine_state:snapshot};
}

// Display only. Keep the original epoch for admission and ordering.
export function planDeadlineJst(seconds) {
  if (!Number.isSafeInteger(seconds)) return {};
  const local=new Date((seconds+9*3600)*1000);
  return Number.isFinite(local.getTime()) ? {expires_at_jst:local.toISOString().replace('.000Z','+09:00')} : {};
}

export async function listTrainingSources(db, owner, env = {}) {
  const { results } = await db.prepare(`SELECT id AS registration_id, repository, source_sha AS "commit", created_at, execution_kind
    FROM training_registrations WHERE owner_id = ?
    ORDER BY created_at DESC, id DESC LIMIT 50`).bind(owner).all();
  // Keep the active page intact. A second bounded page proves that a
  // specific plan expired before dispatch, even when the chat that created
  // it is gone. Use one D1 snapshot and a single clock for the boundary.
  const now=Math.floor(Date.now()/1000);
  const { results: unsent } = await db.prepare(`WITH pending AS (
    SELECT p.id,p.created_at,p.expires_at FROM training_plans p
    WHERE p.owner_id=? AND p.dispatch_claimed_at IS NULL AND p.cancelled_at IS NULL
      AND p.cancel_requested_at IS NULL AND p.dispatch_rejection IS NULL AND p.expires_at>?
      AND p.provider_result_json IS NULL AND p.provider_observation_json IS NULL AND p.cleanup_confirmed_at IS NULL
  ), active AS (
    SELECT id FROM pending WHERE expires_at>? ORDER BY created_at DESC,id DESC LIMIT 10
  ), expired AS (
    SELECT id FROM pending WHERE expires_at<=? ORDER BY expires_at DESC,id DESC LIMIT 5
  )
  SELECT ${historyColumns}, p.created_at,p.expires_at,
    CASE WHEN json_valid(p.plan_json) THEN json_extract(p.plan_json,'$.provider')='runpod_gpu' AND
      (json_extract(p.plan_json,'$.price_source')='catalog_estimate' OR
       (json_type(p.plan_json,'$.provider_charge_hard_capped') IS NOT 'true' AND
         COALESCE(${runpodFundingSql('p.plan_json')},0)=0) OR
       json_type(p.plan_json,'$.release_bound') IS NOT 'true') END AS estimate
    FROM training_plans p JOIN training_registrations r
      ON p.registration_id=r.id AND p.owner_id=r.owner_id
    WHERE p.owner_id=? AND p.id IN (SELECT id FROM active UNION ALL SELECT id FROM expired)
    ORDER BY p.created_at DESC,p.id DESC`).bind(owner,now-86400,now,now,owner).all();
  // A different chat may have claimed a plan between the two reads.
  // Prefer the later dispatch record over either unsent category.
  const runs=await readDispatchHistory(db,owner);
  const dispatched=new Set(runs.map(run=>run.run_id));
  const prepared_plans=[], expired_unsent_plans=[];
  for (const {estimate,...item} of unsent) {
    if (dispatched.has(item.run_id)) continue;
    const record={...historyIdentity(item),submitted:false,estimate_only:estimate===1,cleanup_state:'not_required',
      ...planDeadlineJst(item.expires_at)};
    if (item.expires_at>now) prepared_plans.push({...record,state:'prepared'});
    else expired_unsent_plans.push({...record,state:'expired',resubmit_allowed:false});
  }
  expired_unsent_plans.sort((a,b)=>b.expires_at-a.expires_at);
  const { results: specs } = await db.prepare(`SELECT id AS execution_spec_id, registration_id, spec_json, created_at
    FROM training_execution_specs WHERE owner_id=?
    ORDER BY created_at DESC, id DESC LIMIT 50`).bind(owner).all();
  const registrations = results.map((storedRow) => {
    const row = resolveRegistrationLane(storedRow);
    const executionProfileConfigured = hasConfiguredExecutionProfile(row, env);
    // Preserve the legacy prevalidated bit. A history read performs no source
    // checks. Prepare can run those checks without a separate preview call.
    const customSource = row.execution_kind === "owner_selected_python";
    return { ...row, state: "registered", execution_profile_configured: executionProfileConfigured,
      can_prepare: customSource ? false : executionProfileConfigured,
      ...(customSource ? { preview_available: true, source_readiness: "unchecked",
        validate_for_run_with: "training_prepare" } : {}) };
  });
  // Preview performs the same manifest/lock checks as inspect and adds current
  // runtime, GPU, quote and budget readiness. Keep inspect available as an
  // explicitly requested diagnostic, not a mandatory extra hop.
  const nextActions = registrations.length ? ["training_prepare","training_preview"] : [];
  const recoveries=await pendingKaggleRecords({...env,DB:db},owner);
  const [recovery]=recoveries;
  const protectedRuns=new Set();
  for (const run of runs) {
    const held=kaggleRecoveryFor(recoveries,run);
    if (held) {
      Object.assign(run,unresolvedKaggleFields(held.reason));
      protectedRuns.add(run.run_id);
    }
  }
  if (runs.some(run=>!protectedRuns.has(run.run_id)) || prepared_plans.length) nextActions.push("training_status");
  return { schema_version: 2, status: "ok",
    human_summary: (prepared_plans.length ? '別の会話から有効な未送信計画の条件を引き継ぐときだけ、対象を一つ特定してtraining_statusのresume_prepared=trueで確認します。計画の再作成は不要です。' : '') +
      (expired_unsent_plans.length ? '未送信で失効した計画はexpired_unsent_plansに分けています。直近24時間の最大5件で、再送できません。' : '') +
      (recovery ? (recoveries.length>1?'Kaggleの未確定送信はkaggle_recoveriesの各保存記録を参照してください。先頭の記録では、':'Kaggleの未確定送信はkaggle_recoveryの保存記録を参照してください。')+
      recovery.owner_action+'他の実験は実行ファイル名も照合してください。同一コミットでも異なるファイルは別実験です。'
      : "実行履歴はruns、未送信の計画はprepared_plansです。同じコミットでも実行ファイルが違えば別実験です。実験の続きは同じrunのtraining_statusで確認します。独自ソースのuncheckedは未検査です。新たな実行依頼なら指定先を保ってtraining_prepareで検証と計画保存に進み、確認だけならtraining_previewを使います。"),
    machine_state: { registrations, runs, prepared_plans, ...(expired_unsent_plans.length ? {expired_unsent_plans} : {}),
      ...(recovery ? {kaggle_recovery:recovery} : {}),
      ...(recoveries.length>1 ? {kaggle_recoveries:recoveries.slice(0,50)} : {}),
      ...(recoveries.length>50 ? {kaggle_recoveries_truncated:true} : {}),
      execution_specs: specs.map(({ spec_json, ...item }) => ({ ...item, ...JSON.parse(spec_json) })) },
    next_allowed_actions: nextActions, blocking_reason: null };
}

// Used by planning to resolve the immutable source through the caller's registration.
export async function getOwnedTrainingSource(db, owner, registrationId) {
  if (typeof registrationId !== "string" || !/^[0-9a-f]{32}$/.test(registrationId)) {
    throw new Error("TRAINING_REGISTRATION_NOT_FOUND");
  }
  const row = await db.prepare(`SELECT id AS registration_id, repository, source_sha AS "commit", execution_kind
    FROM training_registrations WHERE owner_id = ? AND id = ?`)
    .bind(owner, registrationId).first();
  if (!row) throw new Error("TRAINING_REGISTRATION_NOT_FOUND");
  return resolveRegistrationLane(row);
}

export async function findOwnedTrainingSource(db, owner, input) {
  const { repository, commit } = parseTrainingSource(input.repository, input.commit);
  const row = await db.prepare(`SELECT id AS registration_id, repository, source_sha AS "commit", execution_kind
    FROM training_registrations WHERE owner_id = ? AND repository = ? AND source_sha = ?`)
    .bind(owner, repository, commit).first();
  if (!row) throw new Error("TRAINING_REGISTRATION_NOT_FOUND");
  return resolveRegistrationLane(row);
}
