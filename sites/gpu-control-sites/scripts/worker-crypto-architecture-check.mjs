import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/** Verify that Worker crypto, token encoding, and PKCE rules have canonical owners. */
export function checkWorkerCryptoArchitecture({ workerRoot, workerFiles }) {
  const base64UrlCodec = join(workerRoot, "base64url.js");
  const duplicateBase64UrlCodecs = workerFiles.filter((file) => file !== base64UrlCodec &&
    /replaceAll\("\+", "-"\)\.replaceAll\("\/", "_"\)|replaceAll\("-", "\+"\)\.replaceAll\("_", "\/"\)/
      .test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateBase64UrlCodecs, [],
    "Worker modules must use base64url.js instead of duplicating base64url alphabet conversion");
  const fixedBase64UrlTextCopies = workerFiles.filter((file) => file !== base64UrlCodec &&
    /\[A-Za-z0-9_-\]\{(?:32|43)\}/.test(readFileSync(file, "utf8")));
  assert.deepEqual(fixedBase64UrlTextCopies, [],
    "Worker modules must use base64url.js for fixed-byte-count URL-safe token validation");

  const standardBase64Codec = join(workerRoot, "base64.js");
  const duplicateStandardBase64Codecs = workerFiles.filter((file) => file !== standardBase64Codec &&
    /\[A-Za-z0-9\+\/\]\{(?:4|2|3)\}/.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateStandardBase64Codecs, [],
    "Worker modules must use base64.js instead of duplicating padded standard-Base64 validation");
  assert.ok(workerFiles.includes(standardBase64Codec),
    "Standard Base64 codec must be a reachable Worker runtime module");

  const githubUserTokenOwner = join(workerRoot, "github_user_token.js");
  const duplicateGithubUserTokenPatterns = workerFiles.filter((file) => file !== githubUserTokenOwner &&
    /\^gh[ur]_\[A-Za-z0-9_\]\{16,508\}\$/.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateGithubUserTokenPatterns, [],
    "GitHub OAuth flows must use github_user_token.js for access and refresh token syntax");
  assert.ok(workerFiles.includes(githubUserTokenOwner),
    "GitHub user-token contract must be a reachable Worker runtime module");
  const githubTokenVault = readFileSync(join(workerRoot, "github_user_token_vault.js"), "utf8");
  assert.match(githubTokenVault,
    /tokenType === "access" \? isGithubUserAccessToken\(token\) :\s*tokenType === "refresh" \? isGithubUserRefreshToken\(token\)/,
    "Encrypted GitHub token storage must validate the token kind through github_user_token.js");
  assert.match(githubTokenVault,
    /tokenType === "access" && !isGithubUserAccessToken\(token\)[\s\S]*tokenType === "refresh" && !isGithubUserRefreshToken\(token\)/,
    "Encrypted GitHub token reads must revalidate the decrypted token kind");

  const pkceChallengeOwners = workerFiles.filter((file) => file !== join(workerRoot, "oauth_pkce.js") &&
    (/function\s+pkceChallenge\s*\(/.test(readFileSync(file, "utf8")) ||
     /\^\[A-Za-z0-9\._~-\]\{43,128\}\$/.test(readFileSync(file, "utf8"))));
  assert.deepEqual(pkceChallengeOwners, [],
    "Worker OAuth flows must use oauth_pkce.js for PKCE S256 derivation and verifier validation");

  const secureRandomBoundary = join(workerRoot, "secure_random.js");
  const directRandomSources = workerFiles.filter((file) => file !== secureRandomBoundary &&
    /\bcrypto\.getRandomValues\s*\(/.test(readFileSync(file, "utf8")));
  assert.deepEqual(directRandomSources, [],
    "Worker cryptographic random generation must use secure_random.js");

  const hexCodec = join(workerRoot, "hex.js");
  const byteToHexPattern = /\.toString\(\s*16\s*\)\.padStart\(\s*2\s*,\s*(?:0|["']0["'])\s*\)/;
  assert.match("byte.toString(16).padStart(2, 0)", byteToHexPattern,
    "Hex ownership guard must recognize a numeric zero padding literal");
  assert.match('byte.toString(16).padStart(2, "0")', byteToHexPattern,
    "Hex ownership guard must recognize a string zero padding literal");
  const duplicateHexCodecs = workerFiles.filter((file) => file !== hexCodec &&
    byteToHexPattern.test(readFileSync(file, "utf8")));
  assert.deepEqual(duplicateHexCodecs, [],
    "Worker modules must use hex.js instead of duplicating byte-to-hex conversion");
}
