import { handleGithubTool, isGithubTool } from "./github_tools.js";
import { handleTrainingTool, isTrainingTool } from "./training_tools.js";
import { createOwnedRepositoryReadToken } from "./github_app_repository_access.js";
import { callProviderAdapterTool, providerAdapterConfigured } from "./provider_adapter_client.js";
import { dispatchExperimentTool, isExperimentTool } from "./experiment_tool_dispatch.js";

/**
 * Route one already-authenticated, schema-validated MCP tool call to its domain.
 * HTTP transport and public MCP envelope construction stay in the entrypoint.
 */
export async function dispatchMcpTool(name, args, request, env, context, principal, services) {
  const owner = principal?.owner_id;
  if (!owner) throw new Error(principal?.denied === "forbidden" ? "SITE_USER_NOT_AUTHORIZED" : "AUTHENTICATED_SITE_USER_REQUIRED");
  if (!env.DB) return { schema_version: 2, status: "blocked", human_summary: "D1 database is not configured.", machine_state: {}, next_allowed_actions: [], blocking_reason: "D1_NOT_CONFIGURED" };
  const getSourceToken = async (repository) =>
    (await createOwnedRepositoryReadToken(env, env.DB, owner, repository)).token;
  if (isGithubTool(name)) return handleGithubTool(name, env, owner);
  if (isTrainingTool(name)) return handleTrainingTool(name, args, { env, owner,
    delegate: callProviderAdapterTool, isConfigured: providerAdapterConfigured,
    getSourceToken, authMethod: principal.auth_method });
  if (isExperimentTool(name)) return dispatchExperimentTool(name, args, request, env, context, owner, {
    readModalGpuProviderEvidence: services.readModalGpuProviderEvidence,
    getSourceToken,
    randomHex: services.randomHex,
    authorizationUrl: services.authorizationUrl,
    submitSummary: services.submitSummary,
  });
  throw new Error("UNKNOWN_TOOL");
}
