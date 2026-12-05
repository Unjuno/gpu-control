import { GOOGLE_COLAB_WORKLOAD, decodeLegacyGoogleColabResult } from "./retired_colab_history.js";
import { MAX_RUN_ARTIFACT_BYTES } from "./artifact_transfer_policy.js";
import { readVerifiedColabHistoryArtifactChunk } from "./run_artifacts.js";
import { RETIRED_COLAB_PROVIDER_ID } from "./retired_provider_policy.js";
import { parseJsonTextOrNull } from "./json_codec.js";

function artifactResult(status, summary, runId, state, actions, blocker) {
  return { schema_version: 2, status, human_summary: summary,
    machine_state: { run_id: runId, provider: RETIRED_COLAB_PROVIDER_ID, workload: GOOGLE_COLAB_WORKLOAD,
      state, cleanup_state: "unknown" }, next_allowed_actions: actions, blocking_reason: blocker };
}

function base64(bytes) {
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
  }
  return btoa(binary);
}

/** Return one owner-scoped artifact chunk after validating its ledger and full-object digest. */
export async function readRetiredColabArtifact(env, owner, args) {
  const row = await env.DB.prepare(`SELECT a.run_id, a.artifact_id, a.object_key, a.sha256, a.size_bytes,
      p.fingerprint, p.provider_state, p.provider_response_json FROM google_colab_run_artifacts a
    JOIN gateway_delegated_plans p ON p.id=a.run_id AND p.owner_id=a.owner_id AND p.fingerprint=a.plan_fingerprint
    WHERE a.owner_id=? AND a.run_id=? AND a.artifact_id=?`)
    .bind(owner, args.run_id, args.artifact_id).first();
  if (!row) {
    const colabRun = await env.DB.prepare(`SELECT id FROM gateway_delegated_plans
      WHERE owner_id=? AND id=? AND workload=?`).bind(owner, args.run_id, GOOGLE_COLAB_WORKLOAD).first();
    return colabRun ? artifactResult("blocked", "このColab runには該当artifactがありません。",
      args.run_id, "unknown", ["experiment_result"], "ARTIFACT_NOT_READY") : null;
  }
  if (row.provider_state !== "succeeded") {
    return artifactResult("blocked", "Colab artifactはまだ取得できません。", args.run_id,
      row.provider_state || "unknown", ["experiment_status"], "ARTIFACT_NOT_READY");
  }
  const saved = parseJsonTextOrNull(row.provider_response_json);
  const historicalResult = decodeLegacyGoogleColabResult(saved, args.run_id);
  if (historicalResult?.cleanup_state !== "confirmed") {
    return artifactResult("blocked", "Colab cleanup未確認のため、保存済みartifactは取得できません。",
      args.run_id, "succeeded", ["experiment_status"], "CLEANUP_UNCONFIRMED");
  }
  const chunk = await readVerifiedColabHistoryArtifactChunk(env, { key: row.object_key,
    expected: { run_id: args.run_id, owner_id: owner, plan_fingerprint: row.fingerprint,
      artifact_id: row.artifact_id, sha256: row.sha256, size_bytes: row.size_bytes },
    offset: args.offset, maxBytes: args.max_bytes });
  return { schema_version: 2, status: "ok", human_summary: "Colab artifact chunk retrieved and checksum verified.",
    machine_state: { run_id: args.run_id, artifact_id: row.artifact_id, sha256: row.sha256,
      size_bytes: chunk.size_bytes, offset: args.offset, next_offset: chunk.next_offset, eof: chunk.eof,
      encoding: "base64", data: base64(chunk.bytes) },
    next_allowed_actions: [], blocking_reason: null };
}
