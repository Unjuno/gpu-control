import { decodeBase64Url, encodeBase64Url } from "./base64url.js";
import { secureRandomBytes } from "./secure_random.js";
import { isValidOwnerId } from "./owner_identity.js";
import { isGithubUserAccessToken, isGithubUserRefreshToken } from "./github_user_token.js";

function utf8(value) {
  return new TextEncoder().encode(value);
}

function fromBase64Url(value, errorCode) {
  try { return decodeBase64Url(value); }
  catch { throw new Error(errorCode); }
}

function tokenAad(owner, githubUserId, tokenType) {
  if (!isValidOwnerId(owner) || !/^[1-9][0-9]{0,19}$/.test(githubUserId || "") ||
      !["access", "refresh"].includes(tokenType)) throw new Error("GITHUB_CREDENTIAL_UNAVAILABLE");
  return utf8(`gpu-control:github-user-token:v1:${owner}:${githubUserId}:${tokenType}`);
}

async function tokenKey(env) {
  const bytes = fromBase64Url(env?.GITHUB_APP_TOKEN_ENCRYPTION_KEY, "GITHUB_CREDENTIAL_UNAVAILABLE");
  if (bytes.length !== 32) throw new Error("GITHUB_CREDENTIAL_UNAVAILABLE");
  return crypto.subtle.importKey("raw", bytes, { name: "AES-GCM" }, false, ["encrypt", "decrypt"]);
}

export function githubTokenStorageConfigured(env) {
  try { return fromBase64Url(env?.GITHUB_APP_TOKEN_ENCRYPTION_KEY, "invalid").length === 32; }
  catch { return false; }
}

export async function sealGithubUserToken(env, owner, githubUserId, tokenType, token) {
  const tokenValid = tokenType === "access" ? isGithubUserAccessToken(token) :
    tokenType === "refresh" ? isGithubUserRefreshToken(token) :
      typeof token === "string" && token.length >= 8 && token.length <= 4096 && !/\s/.test(token);
  if (!tokenValid) {
    throw new Error("GITHUB_USER_AUTHORIZATION_INVALID");
  }
  const key = await tokenKey(env);
  const iv = secureRandomBytes(12);
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv,
    additionalData: tokenAad(owner, githubUserId, tokenType), tagLength: 128 }, key, utf8(token));
  return { iv: encodeBase64Url(iv), ciphertext: encodeBase64Url(new Uint8Array(ciphertext)) };
}

export async function openGithubUserToken(env, owner, githubUserId, tokenType, row) {
  const key = await tokenKey(env);
  const iv = fromBase64Url(row?.[`${tokenType}_token_iv`], "GITHUB_CREDENTIAL_UNAVAILABLE");
  const ciphertext = fromBase64Url(row?.[`${tokenType}_token_ciphertext`], "GITHUB_CREDENTIAL_UNAVAILABLE");
  if (iv.length !== 12 || ciphertext.length < 24 || ciphertext.length > 8192) {
    throw new Error("GITHUB_CREDENTIAL_UNAVAILABLE");
  }
  try {
    const clear = await crypto.subtle.decrypt({ name: "AES-GCM", iv,
      additionalData: tokenAad(owner, githubUserId, tokenType), tagLength: 128 }, key, ciphertext);
    const token = new TextDecoder("utf-8", { fatal: true }).decode(clear);
    if ((tokenType === "access" && !isGithubUserAccessToken(token)) ||
        (tokenType === "refresh" && !isGithubUserRefreshToken(token))) {
      throw new Error("GITHUB_CREDENTIAL_UNAVAILABLE");
    }
    return token;
  } catch { throw new Error("GITHUB_CREDENTIAL_UNAVAILABLE"); }
}
