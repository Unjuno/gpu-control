import assert from "node:assert/strict";
import test from "node:test";
import {
  createOwnedRepositoryReadToken,
  listOwnedGithubRepositories,
} from "./github_app_repository_access.js";
import {
  disconnectGithubApp,
  githubConnectionStatus,
} from "./github_app_connection.js";
import {
  githubAppTestEnvironment as env,
  githubAppTestTokens as testTokens,
  githubAppTestDatabase as database,
  githubAppMockResponse as mockResponse,
  seedGithubAppTestConnection as seedConnection,
} from "./test-support/github_app_test_support.js";

test("owner repository token minting proves the exact repository is in the live authorized set first", async () => {
  const db = database();
  await seedConnection(db);
  let scopedTokenRequests = 0;
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    const path = parsed.pathname;
    if (path === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (path === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (path === "/repos/Unjuno/model-as-a-paper") return mockResponse({ id: 7,
      full_name: "Unjuno/model-as-a-paper", owner: { login: "Unjuno" } });
    if (path === "/repos/Unjuno/other-private") return mockResponse({ id: 8,
      full_name: "Unjuno/other-private", owner: { login: "Unjuno" } });
    if (path === "/app/installations/98765/access_tokens") {
      const body = JSON.parse(init.body);
      if (body.repositories?.[0] === "other-private") {
        return mockResponse({ token: "ghs-wrong-scope", expires_at: new Date(Date.now() + 60_000).toISOString(),
          permissions: { contents: "read", metadata: "read" }, repositories: [] });
      }
      scopedTokenRequests += 1;
      assert.deepEqual(body, { repositories: ["model-as-a-paper"],
        permissions: { contents: "read", metadata: "read" } });
      return mockResponse({ token: "ghs-owner-scoped", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        repositories: [{ id: 7, full_name: "Unjuno/model-as-a-paper" }] });
    }
    throw new Error(`unexpected GitHub request: ${path}`);
  };
  try {
    const token = await createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/model-as-a-paper", { fetchImpl });
    assert.equal(token.token, "ghs-owner-scoped");
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "site-owner", "other/private-repo", { fetchImpl }),
      { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/other-private", { fetchImpl }),
      { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
    assert.equal(scopedTokenRequests, 1);
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "another-owner", "Unjuno/model-as-a-paper", { fetchImpl }),
      { message: "GITHUB_CONNECTION_REQUIRED" });
  } finally { db.close(); }
});

test("unavailable installations are skipped while transient GitHub failures still fail closed", async () => {
  async function connectedDatabase() {
    const db = database();
    await seedConnection(db, "site-owner", [{ id: "11", repository: "unjuno/removed" }],
      2_000_000_000, "all", "98765", "Unjuno");
    await seedConnection(db, "site-owner", [{ id: "22", repository: "researchlab/available" }],
      2_000_000_100, "all", "22222", "ResearchLab");
    return db;
  }

  const availableFetch = async (url, init) => {
    const parsed = new URL(url);
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      return mockResponse({ message: "Not Found" }, 404);
    }
    if (parsed.pathname === "/app/installations/22222/access_tokens") {
      return mockResponse({ token: "ghs-list-22222", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" } });
    }
    if (parsed.pathname === "/installation/repositories") {
      assert.equal(init.headers.authorization, "Bearer ghs-list-22222");
      return mockResponse({ total_count: 1, repositories: [{ id: 22, full_name: "ResearchLab/available",
        private: true, default_branch: "main" }] });
    }
    if (parsed.pathname === "/user/installations/22222/repositories") {
      return mockResponse({ total_count: 1, repositories: [{ id: 22, full_name: "ResearchLab/available" }] });
    }
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };

  const db = await connectedDatabase();
  try {
    const repositories = await listOwnedGithubRepositories(env, db, "site-owner", { fetchImpl: availableFetch });
    assert.deepEqual(repositories.map((item) => item.repository), ["researchlab/available"]);
  } finally { db.close(); }

  const transientDb = await connectedDatabase();
  try {
    const transientFetch = async (url) => {
      const parsed = new URL(url);
      if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
      if (parsed.pathname === "/app/installations/98765/access_tokens") {
        return mockResponse({ message: "temporarily unavailable" }, 503);
      }
      throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
    };
    await assert.rejects(listOwnedGithubRepositories(env, transientDb, "site-owner", { fetchImpl: transientFetch }),
      { message: "GITHUB_APP_API_FAILED" });
  } finally { transientDb.close(); }
});


test("repository listing revalidates the GitHub user's current repository access", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [{ id: "11", repository: "unjuno/allowed" }], 2_000_000_000, "selected");
  let userStillHasAccess = true;
  let scopedTokenRequests = 0;
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/user/installations/98765/repositories") return mockResponse(userStillHasAccess
      ? { total_count: 2, repositories: [{ id: 11, full_name: "Unjuno/allowed" },
        { id: 12, full_name: "Unjuno/added-later" }] }
      : { total_count: 0, repositories: [] });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      const body = JSON.parse(init.body || "{}");
      if (body.repositories) scopedTokenRequests += 1;
      return mockResponse({ token: body.repositories ? "ghs-scoped" : "ghs-list-only",
        expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        ...(body.repositories ? { repositories: [{ id: 11, full_name: "Unjuno/allowed" }] } : {}),
      });
    }
    if (parsed.pathname === "/installation/repositories") return mockResponse({ total_count: 2, repositories: [
      { id: 11, full_name: "Unjuno/allowed", private: true, default_branch: "main" },
      { id: 12, full_name: "Unjuno/added-later", private: true, default_branch: "main" },
    ] });
    if (parsed.pathname === "/repos/Unjuno/allowed") return userStillHasAccess
      ? mockResponse({ id: 11, full_name: "Unjuno/allowed", owner: { login: "Unjuno" } })
      : mockResponse({ message: "Not Found" }, 404);
    if (parsed.pathname === "/repos/Unjuno/added-later") return mockResponse({ id: 12,
      full_name: "Unjuno/added-later", owner: { login: "Unjuno" } });
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const repositories = await listOwnedGithubRepositories(env, db, "site-owner", { fetchImpl });
    assert.deepEqual(repositories.map((repo) => repo.repository), ["unjuno/allowed"]);
    const token = await createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/allowed", { fetchImpl });
    assert.equal(token.token, "ghs-scoped");
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/added-later", { fetchImpl }),
      { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
    assert.equal(scopedTokenRequests, 1);
    userStillHasAccess = false;
    assert.deepEqual(await listOwnedGithubRepositories(env, db, "site-owner", { fetchImpl }), []);
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/allowed", { fetchImpl }),
      { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
    assert.equal(scopedTokenRequests, 1);
  } finally { db.close(); }
});


test("all-repository installation discovers newly added repositories but mints a one-repository token", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [{ id: "11", repository: "unjuno/connected-at-install" }]);
  const requests = [];
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    requests.push({ path: parsed.pathname, body: init.body ? JSON.parse(init.body) : null });
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/user/installations/98765/repositories") return mockResponse({ total_count: 2,
      repositories: [{ id: 11, full_name: "Unjuno/connected-at-install" },
        { id: 12, full_name: "Unjuno/added-later" }] });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      const body = JSON.parse(init.body || "{}");
      return mockResponse({ token: body.repositories ? "ghs-single-repo" : "ghs-list-only",
        expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        ...(body.repositories ? { repositories: [{ id: 12, full_name: "Unjuno/added-later" }] } : {}) });
    }
    if (parsed.pathname === "/installation/repositories") return mockResponse({ total_count: 2, repositories: [
      { id: 11, full_name: "Unjuno/connected-at-install", private: true, default_branch: "main" },
      { id: 12, full_name: "Unjuno/added-later", private: true, default_branch: "main" },
    ] });
    if (parsed.pathname === "/repos/Unjuno/added-later") return mockResponse({ id: 12,
      full_name: "Unjuno/added-later", owner: { login: "Unjuno" } });
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const listed = await listOwnedGithubRepositories(env, db, "site-owner", { fetchImpl });
    assert.deepEqual(listed.map((repository) => repository.repository),
      ["unjuno/added-later", "unjuno/connected-at-install"]);
    const token = await createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/added-later", { fetchImpl });
    assert.equal(token.token, "ghs-single-repo");
    assert.ok(requests.some(({ body }) => JSON.stringify(body) === JSON.stringify({
      repositories: ["added-later"], permissions: { contents: "read", metadata: "read" },
    })));
  } finally { db.close(); }
});


test("all-repository access can mint an exact token without enumerating a large account", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [], 2_000_000_000, "all");
  const seen = [];
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    seen.push(parsed.pathname);
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/repos/Unjuno/private-repository-501") return mockResponse({ id: 501,
      full_name: "Unjuno/private-repository-501", owner: { login: "Unjuno" } });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      assert.deepEqual(JSON.parse(init.body), { repositories: ["private-repository-501"],
        permissions: { contents: "read", metadata: "read" } });
      return mockResponse({ token: "ghs-repository-501", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        repositories: [{ id: 501, full_name: "Unjuno/private-repository-501" }] });
    }
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const token = await createOwnedRepositoryReadToken(env, db, "site-owner",
      "Unjuno/private-repository-501", { fetchImpl });
    assert.equal(token.token, "ghs-repository-501");
    assert.deepEqual(seen, ["/user", "/app/installations/98765", "/repos/Unjuno/private-repository-501",
      "/app/installations/98765/access_tokens"]);
  } finally { db.close(); }
});

test("repository access resolves a renamed owner from the live installation ID", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [], 2_000_000_000, "all", "98765", "OldUnjuno");
  const seen = [];
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    seen.push(parsed.pathname);
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "NewUnjuno" });
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "NewUnjuno" }, repository_selection: "selected", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/repos/NewUnjuno/model-as-a-paper") return mockResponse({ id: 7,
      full_name: "NewUnjuno/model-as-a-paper", owner: { login: "NewUnjuno" } });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      assert.deepEqual(JSON.parse(init.body), { repositories: ["model-as-a-paper"],
        permissions: { contents: "read", metadata: "read" } });
      return mockResponse({ token: "ghs-renamed-owner", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        repositories: [{ id: 7, full_name: "NewUnjuno/model-as-a-paper" }] });
    }
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const token = await createOwnedRepositoryReadToken(env, db, "site-owner",
      "NewUnjuno/model-as-a-paper", { fetchImpl });
    assert.equal(token.token, "ghs-renamed-owner");
    assert.ok(seen.includes("/app/installations/98765"));
    assert.ok(!seen.includes("/user/installations/98765/repositories"));
  } finally { db.close(); }
});

test("a live all-repository installation cannot widen a saved selected-repository authorization", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [{ id: "11", repository: "unjuno/approved" }],
    2_000_000_000, "selected");
  let tokenMinted = false;
  const fetchImpl = async (url) => {
    const parsed = new URL(url);
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/repos/Unjuno/added-later") return mockResponse({ id: 12,
      full_name: "Unjuno/added-later", owner: { login: "Unjuno" } });
    if (parsed.pathname === "/app/installations/98765/access_tokens") tokenMinted = true;
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "site-owner", "Unjuno/added-later", { fetchImpl }),
      { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
    assert.equal(tokenMinted, false);
  } finally { db.close(); }
});

test("a removed unrelated installation does not block a healthy installation", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [], 2_000_000_000, "all", "98765", "OldUnjuno");
  await seedConnection(db, "site-owner", [], 2_000_000_100, "all", "22222", "ResearchLab");
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "NewUnjuno" });
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "NewUnjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/app/installations/22222") return mockResponse({ message: "Not Found" }, 404);
    if (parsed.pathname === "/repos/NewUnjuno/model-as-a-paper") return mockResponse({ id: 7,
      full_name: "NewUnjuno/model-as-a-paper", owner: { login: "NewUnjuno" } });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      assert.deepEqual(JSON.parse(init.body), { repositories: ["model-as-a-paper"],
        permissions: { contents: "read", metadata: "read" } });
      return mockResponse({ token: "ghs-healthy-installation", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        repositories: [{ id: 7, full_name: "NewUnjuno/model-as-a-paper" }] });
    }
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const token = await createOwnedRepositoryReadToken(env, db, "site-owner",
      "NewUnjuno/model-as-a-paper", { fetchImpl });
    assert.equal(token.token, "ghs-healthy-installation");
  } finally { db.close(); }
});


test("one Sites owner can connect multiple account and organization installations without widening source tokens", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [{ id: "11", repository: "unjuno/personal-model" }],
    2_000_000_000, "all", "98765", "Unjuno");
  await seedConnection(db, "site-owner", [{ id: "22", repository: "researchlab/private-model" }],
    2_000_000_100, "all", "22222", "ResearchLab");
  const requests = [];
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    const body = init.body ? JSON.parse(init.body) : null;
    requests.push({ path: parsed.pathname, body });
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/app/installations/22222") return mockResponse({ id: 22222,
      account: { login: "ResearchLab" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/repos/ResearchLab/private-model") return mockResponse({ id: 22,
      full_name: "ResearchLab/private-model", owner: { login: "ResearchLab" } });
    if (parsed.pathname === "/user/installations/98765/repositories") return mockResponse({ total_count: 1,
      repositories: [{ id: 11, full_name: "Unjuno/personal-model" }] });
    if (parsed.pathname === "/user/installations/22222/repositories") return mockResponse({ total_count: 1,
      repositories: [{ id: 22, full_name: "ResearchLab/private-model" }] });
    if (parsed.pathname === "/app/installations/98765/access_tokens" ||
        parsed.pathname === "/app/installations/22222/access_tokens") {
      const installationId = parsed.pathname.includes("98765") ? "98765" : "22222";
      if (body.repositories) {
        const repository = installationId === "98765" ? "Unjuno/personal-model" : "ResearchLab/private-model";
        return mockResponse({ token: `ghs-scoped-${installationId}`,
          expires_at: new Date(Date.now() + 60_000).toISOString(),
          permissions: { contents: "read", metadata: "read" }, repositories: [{
            id: installationId === "98765" ? 11 : 22, full_name: repository,
          }] });
      }
      return mockResponse({ token: `ghs-list-${installationId}`,
        expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" } });
    }
    if (parsed.pathname === "/installation/repositories") {
      const installationId = init.headers.authorization.endsWith("ghs-list-98765") ? "98765" : "22222";
      const repository = installationId === "98765"
        ? { id: 11, full_name: "Unjuno/personal-model" }
        : { id: 22, full_name: "ResearchLab/private-model" };
      return mockResponse({ total_count: 1, repositories: [{ ...repository, private: true, default_branch: "main" }] });
    }
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const status = await githubConnectionStatus(db, "site-owner");
    assert.equal(status.connected, true);
    assert.equal(status.installation_count, 2);
    assert.deepEqual(status.installations.map((item) => item.account_login), ["Unjuno", "ResearchLab"]);
    assert.equal("installation_id" in status.installations[0], false);
    assert.equal(await db.prepare("SELECT COUNT(*) AS count FROM github_owner_identities WHERE owner_id=?")
      .bind("site-owner").first().then((row) => row.count), 1);

    const repositories = await listOwnedGithubRepositories(env, db, "site-owner", { fetchImpl });
    assert.deepEqual(repositories.map((item) => item.repository), [
      "researchlab/private-model", "unjuno/personal-model",
    ]);
    assert.equal(repositories.some((item) => "installation_id" in item), false);

    const token = await createOwnedRepositoryReadToken(env, db, "site-owner", "ResearchLab/private-model", { fetchImpl });
    assert.equal(token.token, "ghs-scoped-22222");
    assert.ok(requests.some(({ path, body }) => path === "/app/installations/22222/access_tokens" &&
      JSON.stringify(body) === JSON.stringify({ repositories: ["private-model"],
        permissions: { contents: "read", metadata: "read" } })));

    await disconnectGithubApp(db, "site-owner");
    assert.deepEqual(await githubConnectionStatus(db, "site-owner"), {
      connected: false, installation_count: 0, installations: [],
    });
    const identity = await db.prepare(`SELECT access_token_ciphertext, refresh_token_ciphertext
      FROM github_owner_identities WHERE owner_id=?`).bind("site-owner").first();
    assert.deepEqual({ ...identity }, { access_token_ciphertext: "", refresh_token_ciphertext: "" });
  } finally { db.close(); }
});


test("repository token mint rejects a matching name with a different stable repository ID", async () => {
  const db = database();
  await seedConnection(db, "site-owner", [], 2_000_000_000, "all");
  let tokenMinted = false;
  const fetchImpl = async (url) => {
    const parsed = new URL(url);
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "all", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.pathname === "/user") return mockResponse({ id: 7654321, login: "Unjuno" });
    if (parsed.pathname === "/repos/Unjuno/replaced-repository") return mockResponse({ id: 501,
      full_name: "Unjuno/replaced-repository", owner: { login: "Unjuno" } });
    if (parsed.pathname === "/app/installations/98765/access_tokens") {
      tokenMinted = true;
      return mockResponse({ token: "ghs-replaced-repository", expires_at: new Date(Date.now() + 60_000).toISOString(),
        permissions: { contents: "read", metadata: "read" },
        repositories: [{ id: 502, full_name: "Unjuno/replaced-repository" }] });
    }
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    await assert.rejects(createOwnedRepositoryReadToken(env, db, "site-owner",
      "Unjuno/replaced-repository", { fetchImpl }), { message: "GITHUB_REPOSITORY_NOT_SELECTED" });
    assert.equal(tokenMinted, true);
  } finally { db.close(); }
});


test("expired GitHub user tokens refresh in storage before current repository authorization", async () => {
  const db = database();
  const linkedAt = 2_000_000_000;
  await seedConnection(db, "site-owner", [{ id: "11", repository: "unjuno/allowed" }], linkedAt);
  const refreshedAccess = "ghu_cccccccccccccccccccc";
  const refreshedSecret = "ghr_dddddddddddddddddddd";
  const fetchImpl = async (url, init) => {
    const parsed = new URL(url);
    if (parsed.pathname === "/app/installations/98765") return mockResponse({ id: 98765,
      account: { login: "Unjuno" }, repository_selection: "selected", suspended_at: null,
      permissions: { contents: "read", metadata: "read" } });
    if (parsed.origin === "https://github.com" && parsed.pathname === "/login/oauth/access_token") {
      const body = new URLSearchParams(init.body);
      assert.equal(body.get("grant_type"), "refresh_token");
      assert.equal(body.get("refresh_token"), testTokens.refresh_token);
      return mockResponse({ access_token: refreshedAccess, refresh_token: refreshedSecret,
        expires_in: 28_800, refresh_token_expires_in: 15_897_600, token_type: "bearer", scope: "" });
    }
    if (parsed.pathname === "/user") {
      assert.equal(init.headers.authorization, `Bearer ${refreshedAccess}`);
      return mockResponse({ id: 7654321, login: "Unjuno" });
    }
    if (parsed.pathname === "/user/installations/98765/repositories") return mockResponse({ total_count: 1,
      repositories: [{ id: 11, full_name: "Unjuno/allowed" }] });
    if (parsed.pathname === "/app/installations/98765/access_tokens") return mockResponse({
      token: "ghs-list-only", expires_at: new Date(Date.now() + 60_000).toISOString(),
      permissions: { contents: "read", metadata: "read" },
    });
    if (parsed.pathname === "/installation/repositories") return mockResponse({ total_count: 1, repositories: [
      { id: 11, full_name: "Unjuno/allowed", private: true, default_branch: "main" },
    ] });
    throw new Error(`unexpected GitHub request: ${parsed.pathname}`);
  };
  try {
    const repositories = await listOwnedGithubRepositories(env, db, "site-owner", {
      fetchImpl, now: linkedAt + testTokens.access_expires_in + 1,
    });
    assert.equal(repositories.length, 1);
    const stored = await db.prepare(`SELECT access_token_ciphertext, refresh_token_ciphertext,
        access_token_expires_at, refresh_token_expires_at FROM github_owner_identities WHERE owner_id=?`)
      .bind("site-owner").first();
    assert.notEqual(stored.access_token_ciphertext, "");
    assert.notEqual(stored.refresh_token_ciphertext, "");
    assert.equal(stored.access_token_expires_at, linkedAt + testTokens.access_expires_in + 1 + 28_800);
  } finally { db.close(); }
});
