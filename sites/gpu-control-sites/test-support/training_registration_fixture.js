import worker from "../worker/index.js";
import { callMcpTool } from "./mcp_tools_call.js";
import { createMigratedSitesDatabase } from "./migrated_sites_database.js";

const IMAGE_DIGEST = `sha256:${"a".repeat(64)}`;
const SOURCE_SHA = "b".repeat(40);

export function createTrainingRegistrationFixture() {
  const { sqlite: db, DB, close } = createMigratedSitesDatabase();
  db.prepare("UPDATE modal_gpu_admission_policy SET admission_enabled=1 WHERE scope='workspace'").run();
  const env = {
    CPU_WORKLOAD_ADMISSION_ENABLED: "false",
    MODAL_GPU_WORKLOAD_ADMISSION_ENABLED: "true",
    GPU_CONTROL_ALLOWED_USER_IDS: "test-owner",
    CPU_WORKLOAD_REPOSITORY: "Unjuno/gpu-control",
    CPU_WORKLOAD_SOURCE_SHA: SOURCE_SHA,
    CPU_WORKLOAD_IMAGE_DIGEST: IMAGE_DIGEST,
    MAP_TRAINING_CONTROL_PLANE_SHA: "e".repeat(40),
    MAP_TRAINING_MONTHLY_MICROUSD: "1000000",
    DB,
  };
  const call = async (owner, name, args) => {
    const response = await callMcpTool(worker, env, owner, name, args);
    if (response.status === 403) return { error: "SITE_USER_NOT_AUTHORIZED" };
    return JSON.parse((await response.json()).result.content[0].text);
  };
  return { db, env, call, close, sourceSha: SOURCE_SHA, imageDigest: IMAGE_DIGEST };
}
