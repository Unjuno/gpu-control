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
  githubAppTestDatabase as database,
  githubAppMockResponse as mockResponse,
  seedGithubAppTestConnection as seedConnection,
} from "./test-support/github_app_test_support.js";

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
