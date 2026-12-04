import assert from "node:assert/strict";
import test from "node:test";
import { mcpToolErrorCode } from "./mcp_tool_errors.js";

test("MCP tool errors expose only registered stable domain codes", () => {
  assert.equal(mcpToolErrorCode(new Error("PROVIDER_RETIRED")), "PROVIDER_RETIRED");
  assert.equal(mcpToolErrorCode(new Error("arbitrary provider response text")), "INTERNAL_ERROR");
});

test("RunPod details are exposed only for its typed bounded error contract", () => {
  assert.equal(mcpToolErrorCode({ name: "RunpodProviderError", code: "RUNPOD_NETWORK_ERROR" }), "RUNPOD_NETWORK_ERROR");
  assert.equal(mcpToolErrorCode({ name: "Error", code: "RUNPOD_NETWORK_ERROR" }), "INTERNAL_ERROR");
  assert.equal(mcpToolErrorCode({ name: "RunpodProviderError", code: "provider returned a secret" }), "INTERNAL_ERROR");
  assert.equal(mcpToolErrorCode(new Error("RUNPOD_ACCOUNT_LEASE_MISSING")), "RUNPOD_ACCOUNT_LEASE_MISSING");
  assert.equal(mcpToolErrorCode(new Error("RUNPOD_PROVIDER_JOB_RECOVERY_FAILED")), "RUNPOD_PROVIDER_JOB_RECOVERY_FAILED");
});

test("adapter errors expose only fixed safe failure categories", () => {
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_TIMEOUT")), "PROVIDER_ADAPTER_TIMEOUT");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_FAILED")), "PROVIDER_ADAPTER_UNAVAILABLE");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_INVALID_DELEGATION")), "PROVIDER_ADAPTER_AUTH_FAILED");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_CLEANUP_NOT_CONFIRMED")), "CLEANUP_UNCONFIRMED");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_ARTIFACT_REFERENCE_MISMATCH")), "ARTIFACT_RETRIEVAL_FAILED");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_ARTIFACT_RETRIEVAL_FAILED")), "ARTIFACT_RETRIEVAL_FAILED");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_INVALID_RESPONSE")), "PROVIDER_ADAPTER_RESPONSE_INVALID");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_RESPONSE_TOO_LARGE")), "PROVIDER_ADAPTER_RESPONSE_INVALID");
  assert.equal(mcpToolErrorCode(new Error("GATEWAY_DELEGATION_PROVIDER_STATE_UNAVAILABLE")), "PROVIDER_STATE_UNAVAILABLE");
});
