import { githubAppJwtConfigured, githubAppSlug as configuredGithubAppSlug } from "./github_app_jwt.js";
import {
  exchangeGithubOAuthCode as exchangeGithubUserOAuthCode,
  githubUserOAuthClientSettings,
  githubUserOAuthConfigured,
} from "./github_user_oauth.js";
import { githubTokenStorageConfigured } from "./github_user_token_vault.js";

export const GITHUB_APP_SETUP_GUIDE_URL =
  "https://github.com/Unjuno/gpu-control/blob/main/docs/CHATGPT_SETUP.md#connecting-owner-repositories-on-github";

export function githubAppConfigured(env) {
  return githubAppJwtConfigured(env);
}

export function githubAppOAuthConfigured(env) {
  return githubAppConfigured(env) && githubUserOAuthConfigured(env);
}

/** Return only the public values needed to start or verify the OAuth redirect. */
export function githubAppOAuthClientSettings(env) {
  if (!githubAppOAuthConfigured(env)) return null;
  return githubUserOAuthClientSettings(env);
}

/** Return the public app slug only after the app identity has been validated. */
export function githubAppSlug(env) {
  return configuredGithubAppSlug(env);
}

export function githubAppOwnerConnectionConfigured(env) {
  return githubAppOAuthConfigured(env) && githubTokenStorageConfigured(env);
}

export async function exchangeGithubOAuthCode(env, code, codeVerifier, options = {}) {
  if (!githubAppOAuthConfigured(env)) throw new Error("GITHUB_USER_AUTHORIZATION_INVALID");
  return exchangeGithubUserOAuthCode(env, code, codeVerifier, options);
}
