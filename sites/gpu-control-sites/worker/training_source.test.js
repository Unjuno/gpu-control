import assert from "node:assert/strict";
import test from "node:test";

import { resolvePublicDefaultBranchCommit, verifyGithubCommit } from "./training_source.js";

test("source lookups reject redirects without forwarding repository credentials", async () => {
  let calls = 0;
  await assert.rejects(resolvePublicDefaultBranchCommit("owner/project", async (_url, options) => {
    calls += 1;
    assert.equal(options.redirect, "manual");
    return new Response(null, { status: 302, headers: { location: "https://example.invalid/" } });
  }, "private-token"), { message: "TRAINING_GITHUB_LOOKUP_FAILED" });
  assert.equal(calls, 1);
});

test("resolves only a public repository default branch to a pinned immutable commit", async () => {
  const urls = [];
  const fetchImpl = async (url, options) => {
    urls.push({ url: String(url), options });
    if (urls.length === 1) return new Response(JSON.stringify({
      private: false, archived: false, default_branch: "experiment/main",
    }), { status: 200, headers: { "content-type": "application/json" } });
    return new Response(JSON.stringify([{ sha: "f".repeat(40) }]), {
      status: 200, headers: { "content-type": "application/json" },
    });
  };
  const source = await resolvePublicDefaultBranchCommit("Owner/Project", fetchImpl);
  assert.deepEqual(source, { repository: "owner/project", commit: "f".repeat(40),
    default_branch: "experiment/main", visibility: "public" });
  assert.equal(urls.length, 2);
  assert.equal(urls[0].url, "https://api.github.com/repos/owner/project");
  const commitUrl = new URL(urls[1].url);
  assert.equal(commitUrl.origin, "https://api.github.com");
  assert.equal(commitUrl.pathname, "/repos/owner/project/commits");
  assert.equal(commitUrl.searchParams.get("sha"), "experiment/main");
  assert.equal(commitUrl.searchParams.get("per_page"), "1");
  for (const { options } of urls) {
    assert.equal(options.method, "GET");
    assert.equal(options.redirect, "manual");
    assert.equal(options.headers["x-github-api-version"], "2022-11-28");
  }
});

test('resolves only the requested exact branch using the scoped repository token', async () => {
  const calls=[];
  const fetchImpl=async (url,options)=>{
    calls.push({url:String(url),options});
    return new Response(JSON.stringify(calls.length===1
      ? {private:true,archived:false,default_branch:'main'}
      : {name:'feat/trainable-map44m',commit:{sha:'a'.repeat(40)}}));
  };
  const selected=await resolvePublicDefaultBranchCommit('Owner/Project',fetchImpl,'scoped-token','feat/trainable-map44m');
  assert.equal(selected.commit,'a'.repeat(40));
  assert.equal(selected.selected_branch,'feat/trainable-map44m');
  assert.equal(calls[1].url,'https://api.github.com/repos/owner/project/branches/feat%2Ftrainable-map44m');
  assert.ok(calls.every(call=>call.options.redirect==='manual' && call.options.headers.authorization==='Bearer scoped-token'));
  assert.ok(!JSON.stringify(selected).includes('scoped-token'));
  await assert.rejects(resolvePublicDefaultBranchCommit('owner/project',async()=>assert.fail('invalid branch must not fetch'),
    null,'../../bad'),{message:'TRAINING_SOURCE_INVALID'});
  let count=0;
  await assert.rejects(resolvePublicDefaultBranchCommit('owner/project',async()=>new Response(JSON.stringify(++count===1
    ? {private:false,default_branch:'main'} : {name:'other',commit:{sha:'a'.repeat(40)}})),null,'feature'),
    {message:'TRAINING_GITHUB_DEFAULT_COMMIT_UNAVAILABLE'});
});

test("verifies an explicitly selected custom commit with the exact-repository GitHub token", async () => {
  const token = "installation-token-never-return-this";
  const requested = [];
  const result = await verifyGithubCommit("Owner/Project", "a".repeat(40), async (url, options) => {
    requested.push({ url: String(url), options });
    return new Response(JSON.stringify(requested.length === 1 ? { sha: "a".repeat(40) } : {private:true}), { status: 200 });
  }, token);
  assert.equal(result.repository, "owner/project");
  assert.equal(result.commit, "a".repeat(40));
  assert.equal(result.visibility, 'private');
  assert.equal(requested[0].url, `https://api.github.com/repos/owner/project/git/commits/${"a".repeat(40)}`);
  assert.equal(requested[1].url, 'https://api.github.com/repos/owner/project');
  for (const call of requested) {
    assert.equal(call.options.headers.authorization, `Bearer ${token}`);
    assert.equal(call.options.redirect, 'manual');
  }
  assert.equal(JSON.stringify(result).includes(token), false);
  await assert.rejects(verifyGithubCommit("owner/project", "b".repeat(40), async () =>
    new Response(JSON.stringify({ sha: "c".repeat(40) }), { status: 200 })),
  { message: "TRAINING_GITHUB_COMMIT_UNAVAILABLE" });
});

test('explicit commit fails closed if repository visibility cannot be verified', async () => {
  for (const metadata of [{}, {private:'false'}, {private:true}]) {
    let calls=0;
    await assert.rejects(verifyGithubCommit('owner/project','a'.repeat(40),async () =>
      new Response(JSON.stringify(++calls === 1 ? {sha:'a'.repeat(40)} : metadata),{status:200})),
      {message:metadata.private === true ? 'TRAINING_GITHUB_PRIVATE_REQUIRES_APP' : 'TRAINING_GITHUB_RESPONSE_INVALID'});
  }
});

test("fails closed for private, archived, and malformed GitHub source metadata", async () => {
  await assert.rejects(resolvePublicDefaultBranchCommit("owner/project", async () =>
    new Response(JSON.stringify({ private: true }), { status: 200 })),
  { message: "TRAINING_GITHUB_PRIVATE_REQUIRES_APP" });
  await assert.rejects(resolvePublicDefaultBranchCommit("owner/project", async () =>
    new Response(JSON.stringify({ private: false, archived: true, default_branch: "main" }), { status: 200 })),
  { message: "TRAINING_GITHUB_REPOSITORY_ARCHIVED" });
  await assert.rejects(resolvePublicDefaultBranchCommit("owner/project", async () =>
    new Response(JSON.stringify({ private: false, archived: false, default_branch: "../../evil" }), { status: 200 })),
  { message: "TRAINING_GITHUB_RESPONSE_INVALID" });
  await assert.rejects(resolvePublicDefaultBranchCommit("owner/project", async () =>
    new Response("not found", { status: 404 })),
  { message: "TRAINING_GITHUB_REPOSITORY_NOT_PUBLIC" });
});

