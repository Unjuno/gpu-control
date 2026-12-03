import assert from "node:assert/strict";
import test from "node:test";
import { getUserAccessibleRepository, listUserAccessibleInstallationRepositories,
  verifyUserAccessibleInstallation } from "./github_user_installation_access.js";

const token = `ghu_${"a".repeat(20)}`;

function response(value, status = 200) {
  return new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json" } });
}

test("exact repository access checks the linked user without enumerating installation repositories", async () => {
  let request;
  const repository = await getUserAccessibleRepository("Private-Owner", "new-private-model", token,
    async (url, init) => {
      request = { url: String(url), init };
      return response({ id: 8675309, full_name: "Private-Owner/new-private-model",
        owner: { login: "Private-Owner" }, private: true });
    });
  assert.deepEqual(repository, { id: "8675309", repository: "private-owner/new-private-model" });
  assert.equal(request.url, "https://api.github.com/repos/Private-Owner/new-private-model");
  assert.equal(request.init.headers.authorization, `Bearer ${token}`);
});

test("exact repository access fails closed when the linked user cannot read it", async () => {
  await assert.rejects(getUserAccessibleRepository("Private-Owner", "not-visible", token,
    async () => response({ message: "Not Found" }, 404)), { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
});

test("exact repository access rejects malformed paths before network access", async () => {
  let called = false;
  await assert.rejects(getUserAccessibleRepository("owner/other", "repo", token, async () => {
    called = true;
    return response({});
  }), { message: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
  assert.equal(called, false);
});

test("GitHub user installation access returns the complete normalized set across bounded pages", async () => {
  const seen = [];
  const rows = Array.from({ length: 26 }, (_, index) => ({ id: index + 1,
    full_name: `Owner/Repo-${index + 1}` }));
  const repositories = await listUserAccessibleInstallationRepositories("98765", token, async (url) => {
    const parsed = new URL(url);
    seen.push(parsed.searchParams.get("page"));
    const offset = (Number(parsed.searchParams.get("page")) - 1) * 25;
    return response({ total_count: rows.length, repositories: rows.slice(offset, offset + 25) });
  });
  assert.deepEqual(seen, ["1", "2"]);
  assert.equal(repositories.length, 26);
  assert.deepEqual(repositories[0], { id: "1", repository: "owner/repo-1" });
  assert.deepEqual(repositories.at(-1), { id: "26", repository: "owner/repo-26" });
});

test("GitHub user installation access rejects incomplete, duplicate, or over-limit listings", async (t) => {
  const invalidListings = [
    { total_count: 2, repositories: [{ id: 1, full_name: "Owner/one" }] },
    { total_count: 2, repositories: [{ id: 1, full_name: "Owner/one" }, { id: 1, full_name: "Owner/two" }] },
    { total_count: 501, repositories: [] },
    { total_count: 1, repositories: [{ id: 1, full_name: "../unsafe" }] },
  ];
  for (const listing of invalidListings) {
    await t.test(JSON.stringify(listing), async () => {
      await assert.rejects(listUserAccessibleInstallationRepositories("98765", token,
        async () => response(listing)), { message: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
    });
  }
});

test("GitHub user installation access rejects invalid identities before network access", async () => {
  let called = false;
  await assert.rejects(listUserAccessibleInstallationRepositories("bad/id", token, async () => {
    called = true;
    return response({ total_count: 0, repositories: [] });
  }), { message: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
  assert.equal(called, false);
});

test("all-repository installation access uses one exact-installation probe", async () => {
  let request;
  await verifyUserAccessibleInstallation("98765", "Owner", token, async (url, init) => {
    request = { url: String(url), init };
    return response({ total_count: 42, repositories: [{ id: 12, full_name: "Owner/one",
      owner: { login: "Owner" } }] });
  });
  assert.equal(request.url, "https://api.github.com/user/installations/98765/repositories?per_page=1");
  assert.equal(request.init.headers.authorization, `Bearer ${token}`);
});

test("all-repository installation probe accepts an empty installation without pagination", async () => {
  let calls = 0;
  await verifyUserAccessibleInstallation("98765", "Owner", token, async () => {
    calls += 1;
    return response({ total_count: 0, repositories: [] });
  });
  assert.equal(calls, 1);
});

test("all-repository installation access fails closed for inaccessible or mismatched installations", async (t) => {
  await t.test("inaccessible installation", async () => {
    await assert.rejects(verifyUserAccessibleInstallation("98765", "Owner", token,
      async () => response({ message: "Not Found" }, 404)),
    { message: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
  });
  for (const listing of [
    { total_count: 2, repositories: [] },
    { total_count: 1, repositories: [{ id: 12, full_name: "Other/one", owner: { login: "Other" } }] },
    { total_count: 1, repositories: [{ id: 12, full_name: "Owner/one", owner: { login: "Other" } }] },
  ]) {
    await t.test(JSON.stringify(listing), async () => {
      await assert.rejects(verifyUserAccessibleInstallation("98765", "Owner", token,
        async () => response(listing)), { message: "GITHUB_USER_INSTALLATION_ACCESS_INVALID" });
    });
  }
});
