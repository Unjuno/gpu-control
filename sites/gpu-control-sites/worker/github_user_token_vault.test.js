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
const token = "ghu_12345678901234567890";

function environment() {
  return { GITHUB_APP_TOKEN_ENCRYPTION_KEY: randomBytes(32).toString("base64url") };
}

test("GitHub token vault stores a decryptable ciphertext without the plaintext token", async () => {
  const env = environment();
  const sealed = await sealGithubUserToken(env, owner, githubUserId, "access", token);

  assert.equal(githubTokenStorageConfigured(env), true);
  assert.equal(sealed.ciphertext.includes(token), false);
  assert.equal(await openGithubUserToken(env, owner, githubUserId, "access", {
    access_token_iv: sealed.iv,
    access_token_ciphertext: sealed.ciphertext,
  }), token);
});

test("GitHub token vault binds ciphertext to the owner, subject, and token type", async () => {
  const env = environment();
  const sealed = await sealGithubUserToken(env, owner, githubUserId, "refresh", token);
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
  const sealed = await sealGithubUserToken(env, owner, githubUserId, "access", token);

  assert.equal(githubTokenStorageConfigured({ GITHUB_APP_TOKEN_ENCRYPTION_KEY: "short" }), false);
  await assert.rejects(sealGithubUserToken({ GITHUB_APP_TOKEN_ENCRYPTION_KEY: "short" }, owner,
    githubUserId, "access", token), { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "id", token),
    { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
  await assert.rejects(sealGithubUserToken(env, owner, githubUserId, "access", "bad token"),
    { message: "GITHUB_USER_AUTHORIZATION_INVALID" });
  await assert.rejects(openGithubUserToken(env, owner, githubUserId, "access", {
    access_token_iv: "invalid", access_token_ciphertext: sealed.ciphertext,
  }), { message: "GITHUB_CREDENTIAL_UNAVAILABLE" });
});
