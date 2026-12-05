import {
  beginMcpOAuthGitHubLogin,
  createMcpOAuthConsent,
  exchangeMcpOAuthToken,
  mcpOAuthError,
  revokeMcpOAuthToken,
} from "./mcp_oauth.js";
import { mcpAuthorizationServerMetadata, mcpProtectedResourceMetadata, registerMcpOAuthClient }
  from "./mcp_oauth_client_registry.js";
import { readJsonRequest, readUrlEncodedFormRequest } from "./http_request_body.js";
import { escapeHtml, htmlPage } from "./html_response.js";

function json(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    pragma: "no-cache",
    "x-content-type-options": "nosniff",
  } });
}

function hasMediaType(request, expected) {
  return (request.headers.get("content-type") || "").split(";", 1)[0].trim().toLowerCase() === expected;
}

/** Compose the external MCP client's OAuth and discovery HTTP surface. */
export function createMcpOAuthRoutes() {
  async function authorization(request, env) {
    if (!env.DB) return htmlPage("GPU Control OAuthを利用できません", "<p>owner-scoped storage is not configured.</p>", 503);
    if (request.method === "GET") {
      try {
        const url = new URL(request.url);
        const getOne = (name) => url.searchParams.getAll(name).length === 1 ? url.searchParams.get(name) : null;
        const consent = await createMcpOAuthConsent(env.DB, {
          client_id: getOne("client_id"), redirect_uri: getOne("redirect_uri"), response_type: getOne("response_type"),
          scope: getOne("scope"), state: getOne("state"), code_challenge: getOne("code_challenge"),
          code_challenge_method: getOne("code_challenge_method"), resource: getOne("resource"),
        }, url.origin, request.headers.get("cf-connecting-ip"));
        const redirectOrigin = new URL(consent.redirect_uri).origin;
        const scopeLabels = consent.scopes.map((scope) => scope === "experiments:read"
          ? "実験と結果の閲覧" : "実験計画の作成と実行操作");
        const content = `<p><strong>${escapeHtml(consent.client_name)}</strong>（クライアントが申告した未確認の名前）がGPU Controlに接続しようとしています。</p>
          <p>認可コードと権限の送信先（未確認の登録先）: <code>${escapeHtml(redirectOrigin)}</code></p>
          <p>クライアント名と送信先はGPU Controlが運営者を確認したものではありません。知らない送信先なら接続を中止してください。</p>
          <p>許可する操作:</p><ul>${scopeLabels.map((label) => `<li>${escapeHtml(label)}</li>`).join("")}</ul>
          <p>この許可だけでprovider設定や実験が変更されることはありません。実験の実行には、GPU Controlの個別plan・予算・admissionルールが引き続き適用されます。</p>
          <form method="post" action="/oauth/authorize"><input type="hidden" name="csrf" value="${escapeHtml(consent.csrf)}">
          <button type="submit">GitHubで本人確認して接続</button></form>`;
        const response = htmlPage("GPU Controlへの接続", content);
        response.headers.append("set-cookie", `__Host-gpu-control-mcp-consent=${consent.csrf}; Max-Age=${consent.expires_in}; Path=/; Secure; HttpOnly; SameSite=Lax`);
        return response;
      } catch (error) {
        const message = mcpOAuthError(error);
        const status = message === "MCP_OAUTH_AUTHORIZATION_RATE_LIMITED" ? 429
          : ["MCP_OAUTH_AUTHORIZATION_RATE_LIMIT_UNAVAILABLE", "MCP_OAUTH_AUTHORIZATION_STORAGE_UNAVAILABLE"].includes(message)
            ? 503 : 400;
        return htmlPage("GPU Controlへの接続を開始できません",
          `<p>OAuth要求を確認できませんでした（${escapeHtml(message)}）。MCPクライアント設定を確認してください。</p>`, status);
      }
    }
    if (request.method !== "POST") return htmlPage("Method Not Allowed", "<p>GETまたはPOSTを使用してください。</p>", 405);
    try {
      const form = await readUrlEncodedFormRequest(request);
      const csrf = form.get("csrf") || "";
      const cookie = request.headers.get("cookie") || "";
      const savedCsrf = cookie.split(";").map((item) => item.trim())
        .find((item) => item.startsWith("__Host-gpu-control-mcp-consent="))
        ?.slice("__Host-gpu-control-mcp-consent=".length) || "";
      if (!csrf || csrf !== savedCsrf) throw new Error("MCP_OAUTH_CONSENT_CSRF_INVALID");
      const login = await beginMcpOAuthGitHubLogin(env.DB, csrf, env);
      return new Response(null, { status: 302, headers: { location: login.authorization_url,
        "set-cookie": login.cookie, "cache-control": "no-store", "referrer-policy": "no-referrer" } });
    } catch (error) {
      const message = mcpOAuthError(error);
      const detail = message === "MCP_OAUTH_OWNER_LINK_REQUIRED"
        ? "先にChatGPTのGPU ControlでGitHub接続を完了してください。"
        : `認可を開始できませんでした（${escapeHtml(message)}）。最初のMCP接続からやり直してください。`;
      const response = htmlPage("GPU Controlへの接続を完了できません", `<p>${detail}</p>`, 400);
      response.headers.append("set-cookie", "__Host-gpu-control-mcp-consent=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax");
      return response;
    }
  }

  async function registration(request, env) {
    if (request.method !== "POST") return json({ error: "invalid_request" }, 405);
    if (!env.DB || !hasMediaType(request, "application/json")) return json({ error: "invalid_client_metadata" }, 400);
    try {
      const body = await readJsonRequest(request, 16 * 1024);
      const result = await registerMcpOAuthClient(env.DB, body, request.headers.get("cf-connecting-ip"));
      return json(result, 201);
    } catch (error) {
      const code = mcpOAuthError(error);
      const status = code === "MCP_OAUTH_REGISTRATION_RATE_LIMITED" ? 429
        : ["MCP_OAUTH_REGISTRATION_RATE_LIMIT_UNAVAILABLE", "MCP_OAUTH_REGISTRATION_STORAGE_UNAVAILABLE"].includes(code) ? 503 : 400;
      return json({ error: status === 429 ? "temporarily_unavailable" : "invalid_client_metadata" }, status);
    }
  }

  async function token(request, env) {
    if (request.method !== "POST") return json({ error: "invalid_request" }, 405);
    if (!env.DB || request.headers.has("authorization") || !hasMediaType(request, "application/x-www-form-urlencoded")) {
      return json({ error: "invalid_request" }, 400);
    }
    try { return await exchangeMcpOAuthToken(env.DB, await readUrlEncodedFormRequest(request), new URL(request.url).origin); }
    catch { return json({ error: "server_error" }, 500); }
  }

  async function revoke(request, env) {
    if (request.method !== "POST") return json({ error: "invalid_request" }, 405);
    if (!env.DB || request.headers.has("authorization") || !hasMediaType(request, "application/x-www-form-urlencoded")) {
      return json({ error: "invalid_request" }, 400);
    }
    try { return await revokeMcpOAuthToken(env.DB, await readUrlEncodedFormRequest(request)); }
    catch { return json({ error: "server_error" }, 500); }
  }

  return {
    authorization,
    registration,
    token,
    revoke,
    protectedResourceMetadata(request) {
      try { return json(mcpProtectedResourceMetadata(new URL(request.url).origin)); }
      catch { return json({ error: "NOT_FOUND" }, 404); }
    },
    authorizationServerMetadata(request) {
      try { return json(mcpAuthorizationServerMetadata(new URL(request.url).origin)); }
      catch { return json({ error: "NOT_FOUND" }, 404); }
    },
  };
}
