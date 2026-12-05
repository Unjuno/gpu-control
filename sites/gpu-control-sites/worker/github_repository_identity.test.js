import assert from "node:assert/strict";
import test from "node:test";

import {
  isValidGithubOwnerLogin,
  isValidGithubRepositoryFullName,
  isValidGithubRepositoryName,
  parseGithubRepositoryApiPath,
  parseGithubRepositoryIdentity,
} from "./github_repository_identity.js";

test("GitHub repository identity has one bounded owner/name grammar", () => {
  assert.deepEqual(parseGithubRepositoryIdentity("A/private_model.v2"), {
    owner: "A", name: "private_model.v2", fullName: "A/private_model.v2",
  });
  assert.equal(isValidGithubOwnerLogin(`a${"b".repeat(37)}9`), true);
  assert.equal(isValidGithubRepositoryName(`r${"x".repeat(99)}`), true);
  assert.equal(isValidGithubRepositoryFullName("Owner/repo..archive"), true);

  for (const owner of ["", "-owner", "owner-", `${"a".repeat(40)}`, "two/parts"]) {
    assert.equal(isValidGithubOwnerLogin(owner), false, owner);
  }
  for (const name of ["", ".", "..", `${"r".repeat(101)}`, "nested/name"]) {
    assert.equal(isValidGithubRepositoryName(name), false, name);
  }
  for (const value of ["owner", "owner/", "owner/repo/extra", "owner/.", "owner/..", "https://github.com/owner/repo"]) {
    assert.equal(isValidGithubRepositoryFullName(value), false, value);
  }
});

test("GitHub repository API paths accept only one validated metadata route", () => {
  assert.deepEqual(parseGithubRepositoryApiPath("/repos/Owner/private..model"), {
    owner: "Owner", name: "private..model", fullName: "Owner/private..model",
    path: "/repos/Owner/private..model",
  });
  for (const path of ["/repos/-owner/repo", "/repos/owner/..", "/repos/owner/repo/commits",
    "/repos/owner%2Fother/repo", "/repos/owner/repo?per_page=1"]) {
    assert.equal(parseGithubRepositoryApiPath(path), null, path);
  }
});
