import { createGithubInstallationUrl, disconnectGithubApp, githubConnectionStatus } from "./github_app_connection.js";
import { GITHUB_APP_REPOSITORY_PERMISSIONS, GITHUB_APP_SETUP_GUIDE_URL, githubAppConfigured,
  githubAppOwnerConnectionConfigured, githubAppSlug } from "./github_app_configuration.js";
import { getOwnedGithubInstallations, MAX_GITHUB_INSTALLATIONS_PER_OWNER } from "./github_app_installation_store.js";
import { listOwnedGithubRepositories } from "./github_app_repository_access.js";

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
      human_summary: "GPU Control側のGitHub App設定が未完了です。管理者がセットアップガイドの設定を完了した後に接続できます。GPU実験は開始していません。",
      machine_state: { configured: githubAppConfigured(env), setup_configured: false, setup_required: true,
        setup_guide_url: GITHUB_APP_SETUP_GUIDE_URL },
      next_allowed_actions: [], blocking_reason: "GITHUB_APP_NOT_CONFIGURED" };
    const installations = await getOwnedGithubInstallations(env.DB, owner);
    if (installations.length >= MAX_GITHUB_INSTALLATIONS_PER_OWNER) return { schema_version: 2, status: "blocked",
      human_summary: `接続できるGitHubアカウント/Organizationは最大${MAX_GITHUB_INSTALLATIONS_PER_OWNER}件です。`,
      machine_state: { connected: true, installation_count: installations.length },
      next_allowed_actions: ["github_repositories", "github_connection_disconnect"],
      blocking_reason: "GITHUB_INSTALLATION_LIMIT_REACHED" };
    const link = await createGithubInstallationUrl(env.DB, owner, githubAppSlug(env));
    return { schema_version: 2, status: "ok", human_summary: "GitHub Appの接続リンクを作成しました。リンク自体はrepository scopeを選択しません。GitHub画面でAll repositoriesを選ぶと、そのアカウント/Organizationの現在と今後のrepoを対象にできます。scopeは接続完了後にGitHubから再確認します。複数Organizationがある場合は接続linkを繰り返し作成してください。GitHub利用者本人の確認後、各repoには個別の短期読み取りtokenを使います。",
      machine_state: { connected: installations.length > 0, installation_count: installations.length,
        authorization_url: link.authorization_url,
        expires_at: link.expires_at, requested_repository_permissions: GITHUB_APP_REPOSITORY_PERMISSIONS,
        repository_selection: "pending_user_choice" }, next_allowed_actions: ["github_connection_status"], blocking_reason: null };
  }
  if (name === "github_connection_status") {
    if (!githubAppConfigured(env)) return { schema_version: 2, status: "blocked",
      human_summary: "GPU Control側のGitHub App設定が未完了です。管理者がセットアップガイドの設定を完了した後に接続できます。",
      machine_state: { configured: false, setup_configured: false, connected: false, setup_required: true,
        setup_guide_url: GITHUB_APP_SETUP_GUIDE_URL }, next_allowed_actions: [],
      blocking_reason: "GITHUB_APP_NOT_CONFIGURED" };
    const connection = await githubConnectionStatus(env.DB, owner);
    const setupConfigured = githubAppOwnerConnectionConfigured(env);
    return { schema_version: 2, status: setupConfigured ? "ok" : "blocked",
      human_summary: !setupConfigured && !connection.connected
      ? "GPU Control側のGitHub OAuth・暗号化設定が未完了です。管理者がセットアップガイドの設定を完了した後に接続できます。"
      : connection.connected
        ? `GPU ControlにはGitHub App installation ${connection.installation_count}件が接続済みです。接続ユーザー本人の現在のrepoアクセス権はgithub_repositoriesで確認します。`
        : "このChatGPT所有者には、GPU Control内のGitHubアカウント連携がまだ保存されていません。これはブラウザーでGitHubにログイン済みか、GitHub Appをインストール済みかを示す状態ではありません。github_connection_startの一回限りのリンクを開き、GitHubの連携を最後まで完了してください。",
      machine_state: { configured: true, setup_configured: setupConfigured, ...connection,
        ...(!setupConfigured ? { setup_required: true, setup_guide_url: GITHUB_APP_SETUP_GUIDE_URL } : {}) },
      next_allowed_actions: connection.connected ? ["github_repositories", "github_connection_start", "github_connection_disconnect"]
        : setupConfigured ? ["github_connection_start"] : [],
      blocking_reason: setupConfigured ? null : "GITHUB_APP_NOT_CONFIGURED" };
  }
  if (name === "github_connection_disconnect") return { schema_version: 2, status: "ok",
    human_summary: "GPU ControlからGitHub repository connectionを削除しました。GitHub App自体のuninstallはGitHub側で行ってください。",
    machine_state: await disconnectGithubApp(env.DB, owner), next_allowed_actions: ["github_connection_start"], blocking_reason: null };
  if (!githubAppOwnerConnectionConfigured(env) || !githubAppConfigured(env)) return { schema_version: 2, status: "blocked",
    human_summary: "GPU Control側のGitHub App設定が未完了です。管理者がセットアップガイドの設定を完了した後に接続できます。",
    machine_state: { repositories: [], setup_required: true, setup_guide_url: GITHUB_APP_SETUP_GUIDE_URL },
    next_allowed_actions: [],
    blocking_reason: "GITHUB_APP_NOT_CONFIGURED" };
  const connection = await githubConnectionStatus(env.DB, owner);
  if (!connection.connected) return { schema_version: 2, status: "blocked",
    human_summary: "このChatGPT所有者には、GPU Control内のGitHubアカウント連携がまだ保存されていません。これはブラウザーでGitHubにログイン済みか、GitHub Appをインストール済みかを示す状態ではありません。github_connection_startの一回限りのリンクを開き、GitHubの連携を最後まで完了してください。",
    machine_state: { repositories: [], installation_count: 0 }, next_allowed_actions: ["github_connection_start"],
    blocking_reason: "GITHUB_CONNECTION_REQUIRED" };
  const repositories = await listOwnedGithubRepositories(env, env.DB, owner);
  return { schema_version: 2, status: "ok", human_summary: `GitHub App installと接続ユーザーの両方からアクセス可能なrepositoryを${repositories.length}件取得しました。repositoryの登録やGPU実行の許可とは別です。`,
    machine_state: { installation_count: connection.installation_count,
      installations: connection.installations, repositories },
    next_allowed_actions: ["training_register", "github_connection_start"], blocking_reason: null };
}
