import {
  beginMcpOAuthGitHubLogin,
  createMcpOAuthConsent,
  exchangeMcpOAuthToken,
  mcpAuthorizationServerMetadata,
  mcpOAuthError,
  mcpProtectedResourceMetadata,
  registerMcpOAuthClient,
  revokeMcpOAuthToken,
} from "./mcp_oauth.js";
import { readJsonRequest, readUrlEncodedFormRequest } from "./http_request_body.js";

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
export function createMcpOAuthRoutes({ htmlPage, escapeHtml }) {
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
        const scopeLabels = consent.scopes.map((scope) => ({
          "experiments:read": "MCPのツール一覧と各ツールの使い方の閲覧",
          "experiments:execute": "実験計画と実行操作",
          "experiments:delegated_execute": "このクライアントに、実験の準備・実行・状態更新・結果取得・中止および連携解除を継続的に委任（予算・実行制限の範囲で料金が発生する場合があります）",
          "account:private_read": "非公開GitHubリポジトリの一覧・コミット、実験履歴・結果・成果物、接続済みサービスの利用状況・残予算の閲覧（プロバイダーからの取得に料金が発生する場合があります）",
        })[scope] || "不明な権限");
        const content = `<p><strong>${escapeHtml(consent.client_name)}</strong>（クライアントが申告した未確認の名前）がGPU Controlに接続しようとしています。</p>
          <p>認可コードと権限の送信先（未確認の登録先）: <code>${escapeHtml(redirectOrigin)}</code></p>
          <p>クライアント名と送信先はGPU Controlが運営者を確認したものではありません。知らない送信先なら接続を中止してください。</p>
          <p>許可する操作:</p><ul>${scopeLabels.map((label) => `<li>${escapeHtml(label)}</li>`).join("")}</ul>
          <p>許可時に実験は始まりません。継続的な実行委任を許可すると、このクライアントは今後、個別plan・予算・admissionルールの範囲で実験を開始できます。許可したクライアントを信頼できない場合は接続しないでください。</p>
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
