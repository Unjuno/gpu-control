"""Public MCP tool discovery, scope filtering, and protocol-version contracts."""

import pytest

from gpu_gateway.protocol import CHATGPT_NAMES, dispatch, tools
from gpu_gateway.mcp_result_contract import MCP_RESULT_OUTPUT_SCHEMA
from gpu_gateway.service import Principal


def test_canonical_tool_surface_is_eight_tools_and_legacy_remains(system):
    listed = tools(system.owner)
    assert {tool["name"] for tool in listed} == CHATGPT_NAMES
    assert len(CHATGPT_NAMES) == 8
    for tool in listed:
        assert tool["inputSchema"]["type"] == "object"
        assert tool["outputSchema"]["required"] == [
            "schema_version", "status", "human_summary", "machine_state",
            "next_allowed_actions", "blocking_reason"]
        assert tool["outputSchema"] == MCP_RESULT_OUTPUT_SCHEMA
        assert tool["description"]
    descriptions = {tool["name"]: tool["description"] for tool in listed}
    assert "untrusted data" in descriptions["experiment_status"]
    assert "untrusted data" in descriptions["experiment_result"]
    assert "next_cursor" in descriptions["experiment_list"]
    assert "same filters" in descriptions["experiment_list"]
    # Existing clients can still call legacy names, but tools/list is canonical.
    response, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "integrations_list", "arguments": {}},
    })
    assert status == 200
    assert "structuredContent" in response["result"]


def test_tool_visibility_follows_scopes(system):
    reader = Principal(system.owner.owner, frozenset({"experiments:read"}))
    names = {tool["name"] for tool in tools(reader)}
    assert {"experiment_capabilities", "experiment_status", "experiment_result",
            "experiment_artifact", "experiment_list"} <= names
    assert "experiment_prepare" not in names
    assert "experiment_cancel" not in names


@pytest.mark.parametrize(
    ("version", "supports_structured_output"),
    [("2025-03-26", False), ("2025-06-18", True), ("2025-11-25", True),
     ("2026-07-28", True)],
)
def test_protocol_version_gates_output_schema_and_structured_content(
    system, version, supports_structured_output,
):
    listed, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {},
    }, version=version)
    assert status == 200
    advertised = listed["result"]["tools"]
    assert len(advertised) == 8
    assert all(("outputSchema" in tool) is supports_structured_output for tool in advertised)

    called, status = dispatch(system.service, system.owner, {
        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
        "params": {"name": "experiment_capabilities", "arguments": {}},
    }, version=version)
    assert status == 200
    result = called["result"]
    assert ("structuredContent" in result) is supports_structured_output
    assert result["content"][0]["text"].startswith("{")
