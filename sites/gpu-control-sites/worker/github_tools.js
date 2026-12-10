import { connectOwnedGithubAppInstallation, createGithubOAuthStartUrl, disconnectGithubApp,
  githubAppConfigured, githubAppOwnerConnectionConfigured,
  githubConnectionStatus, getOwnedGithubInstallation, listOwnedGithubRepositories } from "./github_app_connection.js";

const GITHUB_TOOLS = new Set([
  "github_connection_start", "github_connection_status",
  "github_connection_disconnect", "github_repositories",
]);

export function isGithubTool(name) {
  return GITHUB_TOOLS.has(name);
}

/** Handle the owner-scoped GitHub source connection tools. */
export async function handleGithubTool(name, env, owner) {
  if (!isGithubTool(name)) return null;
  if (name === "github_connection_start") {
    if (!githubAppOwnerConnectionConfigured(env)) return { schema_version: 2, status: "blocked",
      human_summary: "GitHub App接続の初期設定が完了していません。GPU実験は開始していません。",
      machine_state: { configured: false }, next_allowed_actions: [], blocking_reason: "GITHUB_APP_NOT_CONFIGURED" };
    if (env.GITHUB_APP_OWNER_LOGIN) {
      try {
        const connection = await connectOwnedGithubAppInstallation(env, env.DB, owner);
        return { schema_version: 2, status: "ok",
          human_summary: `${connection.account_login}の既存GitHub App接続をGPU Controlへ紐付けました。追加のGitHubログインは不要です。実験は開始していません。`,
          machine_state: connection, next_allowed_actions: ["github_connection_status", "github_repositories"],
          blocking_reason: null };
      } catch (error) {
        const code = typeof error?.message === "string" ? error.message : "GITHUB_APP_API_FAILED";
        const messages = {
          GITHUB_APP_OWNER_BINDING_NOT_CONFIGURED: "GitHub App owner bindingが設定されていません。",
          GITHUB_APP_INSTALLATION_REQUIRED: "指定アカウントにGPU Control GitHub Appの有効なインストールが見つかりません。GitHub側でAll repositoriesのインストール状態を確認してください。",
          GITHUB_APP_INSTALLATION_AMBIGUOUS: "指定アカウントに複数のGitHub Appインストールが見つかり、一意に選べません。",
          GITHUB_INSTALLATION_SCOPE_INVALID: "GitHub Appの権限がContents readとMetadata readだけではありません。",
          GITHUB_CONNECTION_RELINK_REQUIRED: "別のGitHubアカウントが既に紐付いています。切断後に接続先を変更してください。",
          GITHUB_APP_INSTALLATION_EMPTY: "GitHub Appインストールから読み取り可能なリポジトリを確認できませんでした。",
          GITHUB_APP_AUTH_REJECTED: "GitHubがGPU ControlのApp認証を拒否しました。GitHub App IDと秘密鍵の組み合わせを管理者設定で確認してください。ユーザーの再ログインでは解消しません。",
          GITHUB_APP_PERMISSION_OR_RATE_LIMIT: "GitHubがApp API要求を拒否しました。Appの読み取り権限、インストール状態、またはAPIレート制限を確認してください。ユーザーの再ログインは不要です。",
          GITHUB_APP_RATE_LIMITED: "GitHub APIの利用回数上限に達しました。上限がリセットされるまで待ってから再試行してください。ユーザーの再ログインは不要です。",
          GITHUB_APP_RESOURCE_NOT_FOUND: "GitHub Appまたはインストールが見つかりません。App IDとアカウント名の管理設定を確認してください。",
          GITHUB_APP_REQUEST_REJECTED: "GitHub AppのAPI要求形式が拒否されました。管理者がGitHub API契約とApp設定を確認してください。再ログインは不要です。",
          GITHUB_APP_NETWORK_UNAVAILABLE: "Sites WorkerのGitHub API呼び出しが失敗しました。原因を調査してください。ユーザーの再ログインでは解消しません。",
          GITHUB_APP_API_TEMPORARY: "GitHub App APIが一時的に利用できません。時間をおいて同じ接続処理を再試行できます。",
          GITHUB_APP_API_FAILED: "GitHub App APIへ接続できませんでした。時間をおいて再試行してください。",
        };
        const retryable = code === "GITHUB_APP_API_FAILED" || code === "GITHUB_APP_API_TEMPORARY";
        return { schema_version: 2, status: retryable ? "error" : "blocked",
          human_summary: `${messages[code] || "GitHub App接続の照合に失敗しました。"} 実験は開始していません。`,
          machine_state: { connected: false, failure_code: code,
            ...(["timeout", "request_context", "redirect", "dns", "tls", "runtime_limit", "runtime_denied", "request_invalid", "connection", "other"].includes(error?.failureKind)
              ? { failure_kind: error.failureKind } : {}) }, next_allowed_actions: retryable
            ? ["github_connection_start"] : [], blocking_reason: code };
      }
    }
    const link = await createGithubOAuthStartUrl(env.DB, owner, env.GITHUB_APP_OAUTH_CALLBACK_URL);
    return { schema_version: 2, status: "ok", human_summary: "GitHubの一度限りの接続リンクを作成しました。All repositories設定を保存済みなら再保存は不要です。接続完了ページに戻った後、GitHub connection statusを確認します。リンクは10分で失効します。実験は開始しません。",
      machine_state: { connected: false, authorization_url: link.authorization_url,
        expires_at: link.expires_at, requested_repository_permissions: { contents: "read", metadata: "read" },
        repository_selection: "all" }, next_allowed_actions: ["github_connection_status"], blocking_reason: null };
  }
  if (name === "github_connection_status") {
    if (!githubAppConfigured(env)) return { schema_version: 2, status: "blocked",
      human_summary: "GPU Control側のGitHub App設定がまだ完了していません。管理者設定後に接続できます。",
      machine_state: { configured: false, connected: false }, next_allowed_actions: [],
      blocking_reason: "GITHUB_APP_NOT_CONFIGURED" };
    const connection = await githubConnectionStatus(env.DB, owner);
    const setupConfigured = githubAppOwnerConnectionConfigured(env);
    return { schema_version: 2, status: "ok", human_summary: !setupConfigured && !connection.connected
      ? "GPU Control側のGitHub OAuth設定が未完了のため接続できません。管理者設定が必要です。"
      : !connection.connected && env.GITHUB_APP_OWNER_LOGIN
        ? "GitHub Appインストールは設定済みでも、GPU Control所有者への接続がまだありません。github_connection_startが既存の読み取り専用インストールを照合して紐付けます。GitHubへの再ログインは不要です。"
      : !connection.connected
        ? "GitHubはまだGPU Controlに接続されていません。All repositories設定が保存済みなら再保存は不要です。github_connection_startを一度実行して接続を完了します。"
        : "GitHub account is connected to GPU Control.",
      machine_state: { configured: true, setup_configured: setupConfigured, ...connection },
      next_allowed_actions: connection.connected ? ["github_repositories", "github_connection_disconnect"]
        : setupConfigured ? ["github_connection_start"] : [], blocking_reason: null };
  }
  if (name === "github_connection_disconnect") return { schema_version: 2, status: "ok",
    human_summary: "GPU ControlからGitHub repository connectionを削除しました。GitHub App自体のuninstallはGitHub側で行ってください。",
    machine_state: await disconnectGithubApp(env.DB, owner), next_allowed_actions: ["github_connection_start"], blocking_reason: null };
  if (!githubAppOwnerConnectionConfigured(env) || !githubAppConfigured(env)) return { schema_version: 2, status: "blocked",
    human_summary: "GitHub App接続の初期設定が完了していません。",
    machine_state: { repositories: [] }, next_allowed_actions: ["github_connection_start"],
    blocking_reason: "GITHUB_APP_NOT_CONFIGURED" };
  const connection = await getOwnedGithubInstallation(env.DB, owner);
  if (!connection) return { schema_version: 2, status: "blocked",
    human_summary: "GitHub accountがまだGPU Controlへ接続されていません。",
    machine_state: { repositories: [] }, next_allowed_actions: ["github_connection_start"],
    blocking_reason: "GITHUB_CONNECTION_REQUIRED" };
  const repositories = await listOwnedGithubRepositories(env, env.DB, owner);
  return { schema_version: 2, status: "ok", human_summary: `接続済みGitHub accountから${repositories.length}件のrepositoryを取得しました。`,
    machine_state: { account_login: connection.account_login, repositories },
    next_allowed_actions: ["training_register"], blocking_reason: null };
}
