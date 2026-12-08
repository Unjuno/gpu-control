import { createGithubOAuthStartUrl, disconnectGithubApp, githubAppConfigured, githubAppOwnerConnectionConfigured,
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
    const link = await createGithubOAuthStartUrl(env.DB, owner, env.GITHUB_APP_OAUTH_CALLBACK_URL);
    return { schema_version: 2, status: "ok", human_summary: "GitHub接続リンクを作成しました。リンクを開いてGitHub本人認証を完了すると、GPU ControlがそのGitHubアカウントから利用可能な既存GPU Control App installationを検証して接続します。All repositories設定の再保存は不要です。接続完了ページへ戻ったらチャットで状態を確認できます。リンクは10分で失効します。実験は開始しません。",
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
      : !connection.connected
        ? "GitHubはまだGPU Controlに接続されていません。All repositories設定が保存済みなら再保存は不要です。github_connection_startの新しいリンクを開き、GitHub再認証とGPU Controlへの本人確認を完了してください。『GitHub接続完了』ページに戻った後、接続状態を再確認します。"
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
