import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import test from "node:test";

import {
  githubTokenStorageConfigured,
  openGithubUserToken,
  sealGithubUserToken,
} from "./github_user_token_vault.js";

const owner = "owner-123";
const githubUserId = "12345";
const accessToken = "ghu_12345678901234567890";
const refreshToken = "ghr_12345678901234567890";

function environment() {
  return { GITHUB_APP_TOKEN_ENCRYPTION_KEY: randomBytes(32).toString("base64url") };
}

async function encryptedTokenRow(env, ownerId, userId, tokenType, token) {
  const rawKey = Buffer.from(env.GITHUB_APP_TOKEN_ENCRYPTION_KEY, "base64url");
  const key = await crypto.subtle.importKey("raw", rawKey, { name: "AES-GCM" }, false, ["encrypt"]);
  const iv = randomBytes(12);
  const aad = new TextEncoder().encode(`gpu-control:github-user-token:v1:${ownerId}:${userId}:${tokenType}`);
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: aad, tagLength: 128 }, key,
    new TextEncoder().encode(token));
  return { [`${tokenType}_token_iv`]: iv.toString("base64url"),
    [`${tokenType}_token_ciphertext`]: Buffer.from(ciphertext).toString("base64url") };
}

test("GitHub token vault stores a decryptable ciphertext without the plaintext token", async () => {
  const env = environment();
  const sealed = await sealGithubUserToken(env, owner, githubUserId, "access", accessToken);

  assert.equal(githubTokenStorageConfigured(env), true);
  assert.equal(sealed.ciphertext.includes(accessToken), false);
  assert.equal(await openGithubUserToken(env, owner, githubUserId, "access", {
    access_token_iv: sealed.iv,
    access_token_ciphertext: sealed.ciphertext,
  }), accessToken);
});

test("GitHub token vault binds ciphertext to the owner, subject, and token type", async () => {
  const env = environment();
  const sealed = await sealGithubUserToken(env, owner, githubUserId, "refresh", refreshToken);
  const row = { refresh_token_iv: sealed.iv, refresh_token_ciphertext: sealed.ciphertext };

  await assert.rejects(openGithubUserToken(env, "owner-456", githubUserId, "refresh", row),
    { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
  await assert.rejects(openGithubUserToken(env, owner, "54321", "refresh", row),
    { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
  await assert.rejects(openGithubUserToken(env, owner, githubUserId, "access", row),
    { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
});

test("GitHub token vault rejects malformed keys, envelopes, identities, and plaintext tokens", async () => {
  const env = environment();
  const sealed = await sealGithubUserToken(env, owner, githubUserId, "access", accessToken);

  assert.equal(githubTokenStorageConfigured({ GITHUB_APP_TOKEN_ENCRYPTION_KEY: "short" }), false);
  await assert.rejects(sealGithubUserToken({ GITHUB_APP_TOKEN_ENCRYPTION_KEY: "short" }, owner,
    githubUserId, "access", accessToken), { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "id", accessToken),
    { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "access", "bad token"),
    { message: "GITHUB_USER_AUTHORIZATION_INVALID" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "access", `${accessToken}\n`),
    { message: "GITHUB_USER_AUTHORIZATION_INVALID" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "access", refreshToken),
    { message: "GITHUB_USER_AUTHORIZATION_INVALID" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "refresh", accessToken),
    { message: "GITHUB_USER_AUTHORIZATION_INVALID" });
  await assert.rejects(openGithubUserToken(env, owner, githubUserId, "access", {
    access_token_iv: "invalid", access_token_ciphertext: sealed.ciphertext,
  }), { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
});

test("GitHub token vault rejects a decrypted token with the wrong kind", async () => {
  const env = environment();
  const row = await encryptedTokenRow(env, owner, githubUserId, "refresh", accessToken);
  await assert.rejects(openGithubUserToken(env, owner, githubUserId, "refresh", row),
    { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
});
