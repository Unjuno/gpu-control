import { listMcpTools, OUTPUT_SCHEMA, schemas } from "./mcp_tool_contract.js";
import { validToolArguments } from "./experiment_input_contract.js";
import { normalizeTrainingArguments } from "./training_input_contract.js";
import { executionOrigin } from "./execution_origin.js";
import { authenticateMcpPrincipal, mcpAuthorizationChallenge } from "./mcp_request_auth.js";
import { dispatchMcpTool } from "./mcp_tool_dispatch.js";
import { createMcpOAuthRoutes } from "./mcp_oauth_routes.js";
import { createGithubOAuthRoutes } from "./github_oauth_routes.js";
import { mcpToolErrorCode } from "./mcp_tool_errors.js";
import { CURRENT_MCP_VERSION, LEGACY_MCP_VERSIONS, SUPPORTED_MCP_VERSIONS,
  mcpRpcError, parseMcpProtocolRequest } from "./mcp_protocol.js";
import { mcpToolErrorResponse, mcpToolSuccessResponse } from "./mcp_tool_result.js";
import { readJsonRequest } from "./http_request_body.js";
import { createTrainingAuthorizationRoutes } from "./training_authorization_routes.js";
import { secureRandomHex } from "./secure_random.js";
import { isRetiredProviderCall } from "./retired_provider_policy.js";
import { acceptZeroGpuCompletionReceipt, zeroGpuReceiptLimits } from "./zero_gpu_completion_receipt.js";
import { readModalGpuProviderEvidence } from "./modal_gpu_policy.js";
import { htmlPage } from "./html_response.js";

const SITE_PUBLIC_ORIGIN = "https://gpu-control-sites.unjuno.chatgpt.site";

function json(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...headers },
  });
}

function hasMediaType(request, expected) {
  return (request.headers.get("content-type") || "").split(";", 1)[0].trim().toLowerCase() === expected;
}

function submitSummary(state) {
  const summaries = {
    queued: "この実験はqueue済みです。",
    running: "この実験は実行中です。",
    succeeded: "この実験は完了しています。",
    failed: "この実験は失敗として記録されています。",
    cancelled: "この実験はキャンセル済みです。",
  };
  return summaries[state] || "この実験の保存済み状態を取得しました。";
}

const mcpOAuthRoutes = createMcpOAuthRoutes();
const githubOAuthRoutes = createGithubOAuthRoutes();

function authorizationUrl(_request, runId, fingerprint) {
  const url = new URL("/authorize", SITE_PUBLIC_ORIGIN);
  url.searchParams.set("run_id", runId);
  url.searchParams.set("plan_fingerprint", fingerprint);
  return url.toString();
}

const trainingAuthorizationRoutes = createTrainingAuthorizationRoutes({
  sitePublicOrigin: SITE_PUBLIC_ORIGIN, authorizationUrl });

async function handleMcp(request, env, context = null, principal = null) {
  const parsed = await parseMcpProtocolRequest(request, principal, readJsonRequest);
  if (parsed.response) return parsed.response;
  const { message, id, requestedVersion, params } = parsed;
  if (message.method === "server/discover") {
    return json({ jsonrpc: "2.0", id, result: { supportedVersions: SUPPORTED_MCP_VERSIONS, capabilities: { tools: {} } } });
  }
  if (message.method === "tools/list") {
    return json({ jsonrpc: "2.0", id, result: { tools: listMcpTools(requestedVersion, LEGACY_MCP_VERSIONS[0]) } });
  }
  if (message.method === "tools/call") {
    try {
      const name = message.params?.name;
      const rawArgs = message.params?.arguments ?? {};
      if (isRetiredProviderCall(name, rawArgs)) {
        throw new Error("PROVIDER_RETIRED");
      }
      const args = normalizeTrainingArguments(name, rawArgs, env);
      if (!schemas[name] || !args || typeof args !== "object" || Array.isArray(args) || !validToolArguments(name, args, env)) throw new Error("INVALID_ARGUMENTS");
      const value = await dispatchMcpTool(name, args, request, env, context, principal, {
        readModalGpuProviderEvidence, randomHex: secureRandomHex, authorizationUrl, submitSummary,
      });
      return mcpToolSuccessResponse(id, name, value, requestedVersion);
    } catch (error) {
      const code = mcpToolErrorCode(error);
      return mcpToolErrorResponse(id, code);
    }
  }
  return mcpRpcError(id, -32601, "Method not found");
}

export default {
  async fetch(request, env, context) {
    const url = new URL(request.url);
    if (url.pathname === "/.well-known/oauth-protected-resource" && request.method === "GET") {
      return mcpOAuthRoutes.protectedResourceMetadata(request);
    }
    if (url.pathname === "/.well-known/oauth-authorization-server" && request.method === "GET") {
      return mcpOAuthRoutes.authorizationServerMetadata(request);
    }
    if (url.pathname === "/oauth/register") return mcpOAuthRoutes.registration(request, env);
    if (url.pathname === "/oauth/authorize") return mcpOAuthRoutes.authorization(request, env);
    if (url.pathname === "/oauth/token") return mcpOAuthRoutes.token(request, env);
    if (url.pathname === "/oauth/revoke") return mcpOAuthRoutes.revoke(request, env);
    if (url.pathname === "/" && request.method === "GET") {
      return htmlPage("GPU Control", `<p>ChatGPT Sites MCP control plane for registered GPU experiments.</p>
        <p>Viewing this page does not grant execution authority. Stateful tools require an authenticated, allowlisted Sites owner.</p>
        <p><a href="/health">Service health</a></p>`);
    }
    if (url.pathname === "/health" && request.method === "GET") return json({ ok: true, service: "gpu-control-sites", storage: !!env.DB });
    if (url.pathname === "/zerogpu/completion" && request.method === "POST") {
      if (!env.DB || !hasMediaType(request, "application/json")) {
        return json({ error: "INVALID_RECEIPT" }, 400);
      }
      let body;
      try { body = await readJsonRequest(request, zeroGpuReceiptLimits.maxBodyBytes); }
      catch { return json({ error: "INVALID_RECEIPT" }, 400); }
      try {
        const accepted = await acceptZeroGpuCompletionReceipt(env, body);
        return accepted.status === 204 ? new Response(null, { status: 204,
          headers: { "cache-control": "no-store" } }) : json({ error: accepted.code }, accepted.status);
      } catch {
        return json({ error: "RECEIPT_STORE_UNAVAILABLE" }, 503);
      }
    }
    if (url.pathname === "/github/setup") return githubOAuthRoutes.setup(request, env);
    if (url.pathname === "/github/oauth/callback") return githubOAuthRoutes.callback(request, env);
    if (url.pathname === "/google/setup" || url.pathname === "/google/oauth/callback")
      return json({ error: "PROVIDER_RETIRED" }, 410);
    if (url.pathname.startsWith("/runner/")) return json({ error: "NOT_FOUND" }, 404);
    if (url.pathname === "/authorize" || url.pathname === "/authorize-training") {
      try { return await trainingAuthorizationRoutes.handleAuthorizationRequest(request, env); }
      catch { return htmlPage("承認処理を完了できません", "<p>チャットでplanの状態を確認してください。</p>", 500); }
    }
    if (url.pathname === "/mcp" && request.method === "POST") {
      let principal;
      try {
        principal = await authenticateMcpPrincipal(request, env);
      }
      catch { return new Response(null, { status: 503, headers: { "cache-control": "no-store" } }); }
      if (principal?.denied === "forbidden") return mcpAuthorizationChallenge(request, { error: "forbidden" });
      if (!principal) return mcpAuthorizationChallenge(request, {
        error: request.headers.has("authorization") ? "invalid_token" : null,
      });
      try { return await handleMcp(request, env, context, principal); }
      catch { return mcpRpcError(null, -32603, "Internal error"); }
    }
    return json({ error: "NOT_FOUND" }, 404);
  },
};
