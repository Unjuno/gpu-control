import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { readGithubApiJson } from "./github_api_read.js";

const ROOT = new URL("./", import.meta.url);
const errors = {
  maxBytes: 4096,
  notFoundCode: "REPOSITORY_NOT_FOUND",
  rateLimitedCode: "RATE_LIMITED",
  requestFailedCode: "LOOKUP_FAILED",
  responseTooLargeCode: "RESPONSE_TOO_LARGE",
  responseInvalidCode: "RESPONSE_INVALID",
  invalidJsonCode: "JSON_INVALID",
};

test("GitHub API reader owns the bounded authenticated GET contract", async () => {
  const token = "repository-installation-token";
  let request;
  const result = await readGithubApiJson("https://api.github.com/repos/owner/model", {
    ...errors,
    installationToken: token,
    fetchImpl: async (url, options) => {
      request = { url, options };
      return new Response(JSON.stringify({ private: true }), { status: 200 });
    },
  });

  assert.deepEqual(result, { private: true });
  assert.equal(request.url, "https://api.github.com/repos/owner/model");
  assert.equal(request.options.method, "GET");
  assert.equal(request.options.redirect, "error");
  assert.equal(request.options.headers.accept, "application/vnd.github+json");
  assert.equal(request.options.headers["x-github-api-version"], "2022-11-28");
  assert.equal(request.options.headers.authorization, `Bearer ${token}`);
  assert.equal(request.options.signal.aborted, false);
});

test("GitHub installation credentials cannot be sent to another origin", async () => {
  let called = false;
  await assert.rejects(readGithubApiJson("https://attacker.invalid/collect", {
    ...errors,
    installationToken: "must-not-leak",
    fetchImpl: async () => { called = true; return new Response("{}", { status: 200 }); },
  }), { message: "LOOKUP_FAILED" });
  assert.equal(called, false);
});

test("GitHub API errors map to bounded caller-owned codes", async () => {
  for (const [status, code] of [[404, "REPOSITORY_NOT_FOUND"], [403, "RATE_LIMITED"], [429, "RATE_LIMITED"],
    [500, "LOOKUP_FAILED"]]) {
    await assert.rejects(readGithubApiJson("https://api.github.com/repos/owner/model", {
      ...errors,
      fetchImpl: async () => new Response("provider details are not surfaced", { status }),
    }), { message: code });
  }
});

test("GitHub JSON parsing rejects oversized and malformed responses", async () => {
  await assert.rejects(readGithubApiJson("https://api.github.com/repos/owner/model", {
    ...errors, maxBytes: 1,
    fetchImpl: async () => new Response("{}", { status: 200 }),
  }), { message: "RESPONSE_TOO_LARGE" });
  await assert.rejects(readGithubApiJson("https://api.github.com/repos/owner/model", {
    ...errors,
    fetchImpl: async () => new Response("not-json", { status: 200 }),
  }), { message: "JSON_INVALID" });
  await assert.rejects(readGithubApiJson("https://api.github.com/repos/owner/model", {
    ...errors,
    fetchImpl: async () => new Response(new Uint8Array([0xff]), { status: 200 }),
  }), { message: "JSON_INVALID" });
});

test("training source and manifest flows share the GitHub request boundary", async () => {
  for (const file of ["training_source.js", "training_contract.js"]) {
    const source = await readFile(new URL(file, ROOT), "utf8");
    assert.doesNotMatch(source, /fetchImpl\s*\(/, `${file} must use github_api_read.js`);
    assert.doesNotMatch(source, /x-github-api-version|redirect:\s*["']error["']|AbortSignal\.timeout\(5_000\)/,
      `${file} must not duplicate GitHub transport policy`);
  }
});
