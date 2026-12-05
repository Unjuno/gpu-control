import assert from "node:assert/strict";
import test from "node:test";
import { isGithubUserAccessToken, isGithubUserRefreshToken } from "./github_user_token.js";

test("GitHub user tokens accept the supported prefix and length", () => {
  assert.equal(isGithubUserAccessToken(`ghu_${"a".repeat(16)}`), true);
  assert.equal(isGithubUserAccessToken(`ghu_${"A_".repeat(254)}`), true);
  assert.equal(isGithubUserRefreshToken(`ghr_${"b".repeat(16)}`), true);
  assert.equal(isGithubUserRefreshToken(`ghr_${"B_".repeat(254)}`), true);
});

test("GitHub user token predicates reject wrong prefixes, bounds, alphabet, and suffixes", () => {
  for (const token of ["ghu_", `ghu_${"a".repeat(15)}`, `ghu_${"a".repeat(509)}`,
    `ghu_${"a".repeat(16)}!`, `ghu_${"a".repeat(16)}\n`]) {
    assert.equal(isGithubUserAccessToken(token), false, JSON.stringify(token));
  }
  for (const token of ["ghr_", `ghr_${"a".repeat(15)}`, `ghr_${"a".repeat(509)}`,
    `ghr_${"a".repeat(16)}!`, `ghr_${"a".repeat(16)}\r\n`]) {
    assert.equal(isGithubUserRefreshToken(token), false, JSON.stringify(token));
  }
  assert.equal(isGithubUserAccessToken(`ghr_${"a".repeat(20)}`), false);
  assert.equal(isGithubUserRefreshToken(`ghu_${"a".repeat(20)}`), false);
});
