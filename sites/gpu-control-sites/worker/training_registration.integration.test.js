import assert from "node:assert/strict";
import test from "node:test";
import worker from "./index.js";
import { createTrainingRegistrationFixture } from "../test-support/training_registration_fixture.js";
import { callMcpTool } from "../test-support/mcp_tools_call.js";

test("training registration is authenticated, owner-scoped, and repeatable", async () => {
  const { db, env, call, close, sourceSha } = createTrainingRegistrationFixture();
  try {
    const args = { repository: "Unjuno/model-as-a-paper", commit: sourceSha };
    assert.equal((await callMcpTool(worker, env, "", "training_register", args)).status, 401);
    assert.equal((await callMcpTool(worker, env, "unauthorized", "training_register", args)).status, 403);
    assert.equal((await call("test-owner", "training_register", { ...args, repository: "https://example.com/a/b" })).error, "TRAINING_SOURCE_INVALID");
    const first = await call("test-owner", "training_register", args);
    assert.equal(first.machine_state.state, "registered");
    assert.equal(first.machine_state.executable, undefined);
    const configured = { ...args, dataset: "papers", run_name: "map44m-first", steps: 100 };
    const spec = await call("test-owner", "training_register", configured);
    const specRetry = await call("test-owner", "training_register", configured);
    const anotherSpec = await call("test-owner", "training_register", { ...args, steps: 50 });
    assert.equal(spec.machine_state.execution_spec_id, specRetry.machine_state.execution_spec_id);
    assert.notEqual(spec.machine_state.execution_spec_id, anotherSpec.machine_state.execution_spec_id);
    const ownSpecs = (await call("test-owner", "training_list", {})).machine_state.execution_specs;
    assert.deepEqual({
      dataset: ownSpecs.find(item => item.execution_spec_id === spec.machine_state.execution_spec_id).dataset,
      run_name: ownSpecs.find(item => item.execution_spec_id === spec.machine_state.execution_spec_id).run_name,
      steps: ownSpecs.find(item => item.execution_spec_id === spec.machine_state.execution_spec_id).steps,
    }, { dataset: "papers", run_name: "map44m-first", steps: 100 });
    assert.equal((await call("other-owner", "training_list", {})).error, "SITE_USER_NOT_AUTHORIZED");
    assert.equal((await call("test-owner", "training_register", { ...args, dataset: "../papers" })).error, "INVALID_ARGUMENTS");
    assert.equal((await call("test-owner", "training_register", { ...args, command: ["python", "train.py"] })).error, "INVALID_ARGUMENTS");
    const unsupportedConfig = await call("test-owner", "training_register", {
      repository: "some-owner/some-repo", commit: "e".repeat(40), steps: 10,
    });
    assert.equal(unsupportedConfig.blocking_reason, "TRAINING_PROFILE_UNAVAILABLE");
    const retry = await call("test-owner", "training_register", { ...args, repository: "https://github.com/unjuno/model-as-a-paper" });
    assert.equal(retry.machine_state.registration_id, first.machine_state.registration_id);
  } finally { close(); }
});
