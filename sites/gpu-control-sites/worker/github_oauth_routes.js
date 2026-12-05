import {
  beginGithubInstallationOAuth,
  completeGithubInstallationOAuth,
} from "./github_app_connection.js";
import { exchangeGithubOAuthCode, githubAppOAuthClientSettings } from "./github_app_configuration.js";
import { verifyGithubInstallation } from "./github_app_installation_api.js";
import { githubTokenStorageConfigured } from "./github_user_token_vault.js";
import { completeMcpOAuthGitHubLogin, isMcpOAuthGitHubState } from "./mcp_oauth.js";
import { isMcpOwnerAllowed } from "./mcp_request_auth.js";
import { isLowercaseHex } from "./hex.js";
import { isCanonicalBase64Url } from "./base64url.js";
import { isValidPkceVerifier } from "./oauth_pkce.js";
import { escapeHtml, htmlPage } from "./html_response.js";

function finish(response, oauthKind = "github") {
  response.headers.append("set-cookie", "__Host-gpu-control-oauth=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax");
  if (oauthKind === "mcp") {
    response.headers.append("set-cookie", "__Host-gpu-control-mcp-oauth=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax");
  }
  response.headers.set("cache-control", "no-store");
  response.headers.set("referrer-policy", "no-referrer");
  return response;
}

function cookieValue(request, name) {
  const prefix = `${name}=`;
  const cookie = request.headers.get("cookie") || "";
  return cookie.split(";").map((item) => item.trim())
    .find((item) => item.startsWith(prefix))?.slice(prefix.length) || "";
}

/** Compose GitHub App connection and external MCP owner-proof OAuth routes. */
export function createGithubOAuthRoutes({ fetchImpl = fetch } = {}) {
  async function setup(request, env) {
    if (request.method !== "GET") return htmlPage("GitHub接続", "<p>このcallbackはGETのみ受け付けます。</p>", 405);
    if (!env.DB || !githubAppOAuthClientSettings(env) || !githubTokenStorageConfigured(env)) return htmlPage("GitHub接続を確認できません",
      "<p>GPU Control側のGitHub App設定がまだ完了していません。</p>", 503);
    const url = new URL(request.url);
    const state = url.searchParams.get("state") || "";
    const installationId = url.searchParams.get("installation_id") || "";
    if (!["install", "update"].includes(url.searchParams.get("setup_action"))) return htmlPage("GitHub接続を完了できません",
      "<p>GitHub Appのinstallまたは設定更新から接続を開始してください。設定変更後はチャットで新しい接続linkを作成してください。</p>", 400);
    try {
      const installation = await verifyGithubInstallation(env, installationId, { fetchImpl });
      const authorization = await beginGithubInstallationOAuth(env.DB, state, installationId,
        installation, env);
      return new Response(null, { status: 302, headers: { location: authorization.authorization_url,
        "set-cookie": authorization.pkce_cookie, "cache-control": "no-store", "referrer-policy": "no-referrer" } });
    } catch {
      return htmlPage("GitHub接続を完了できません",
        "<p>接続linkが期限切れ、使用済み、またはAppのrepository権限が条件を満たしません。チャットで新しい接続linkを作成してください。</p>", 400);
    }
  }

  async function callback(request, env) {
    if (request.method !== "GET") return htmlPage("GitHub接続", "<p>このcallbackはGETのみ受け付けます。</p>", 405);
    const githubOAuth = githubAppOAuthClientSettings(env);
    if (!env.DB || !githubOAuth || !githubTokenStorageConfigured(env)) return htmlPage("GitHub接続を確認できません",
      "<p>GPU Control側のGitHub App設定がまだ完了していません。</p>", 503);
    const url = new URL(request.url);
    const callbackUrl = new URL(githubOAuth.callbackUrl);
    if (`${url.origin}${url.pathname}` !== `${callbackUrl.origin}${callbackUrl.pathname}`) {
      return finish(htmlPage("GitHub接続を完了できません", "<p>接続先URLが設定と一致しません。</p>", 400));
    }
    const state = url.searchParams.get("state") || "";
    if (url.searchParams.has("error")) {
      const mcpOAuth = await isMcpOAuthGitHubState(env.DB, state);
      return finish(htmlPage("GitHub接続をキャンセルしました",
        "<p>接続を許可しませんでした。MCPクライアントへ戻ってください。</p>", 400), mcpOAuth ? "mcp" : "github");
    }
    const code = url.searchParams.get("code") || "";
    const mcpOAuth = await isMcpOAuthGitHubState(env.DB, state);
    const [cookieState, codeVerifier, ...extra] = cookieValue(request,
      mcpOAuth ? "__Host-gpu-control-mcp-oauth" : "__Host-gpu-control-oauth").split(".");
    if (!(mcpOAuth ? isCanonicalBase64Url(state, 32) : isLowercaseHex(state, 32)) ||
        cookieState !== state || extra.length !== 0 || !isValidPkceVerifier(codeVerifier)) {
      return finish(htmlPage("GitHub接続を完了できません",
        "<p>本人確認stateまたはPKCE verifierを確認できません。新しい接続linkを作成してください。</p>", 400));
    }
    try {
      const tokens = await exchangeGithubOAuthCode(env, code, codeVerifier);
      if (mcpOAuth) {
        const completed = await completeMcpOAuthGitHubLogin(env.DB, state, tokens.access_token,
          fetch, Math.floor(Date.now() / 1000), (owner) => isMcpOwnerAllowed(owner, env));
        return finish(completed.response, "mcp");
      }
      const connected = await completeGithubInstallationOAuth(env, env.DB, state, tokens);
      return finish(htmlPage("GitHub接続完了", `<p>${escapeHtml(connected.account_login)}のGitHub App installationをGPU Controlへ接続しました（scope: ${escapeHtml(connected.repository_selection)}）。</p>
        <p>GitHub利用者本人がinstallationへアクセスできることを確認しました。期限付きuser tokenは暗号化して保存し、読み取り時にGitHub権限を再確認します。</p>
        <p>all scopeでは現在と今後の全repository、selected scopeでは選択したrepositoryが読み取り対象です。GPU Controlは接続ユーザーも現在アクセスできるrepositoryだけを表示します。Contents readとMetadata readのみで、実験コンテナへtokenは渡しません。読み取りアクセスは登録やGPU実行の許可とは別です。</p>
        <p>チャットへ戻り、github_repositoriesで接続結果を確認できます。</p>`));
    } catch {
      return finish(htmlPage("GitHub接続を完了できません",
        "<p>GitHub本人確認が期限切れ、使用済み、またはこのGPU Control ownerへリンク済みの本人確認を完了できません。必要ならChatGPTのGPU ControlでGitHub接続を確認し、MCP clientから最初の接続をやり直してください。</p>", 400), mcpOAuth ? "mcp" : "github");
    }
  }

  return { setup, callback };
}
