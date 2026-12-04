import ast
from pathlib import Path

import pytest

from gpu_gateway.protocol import normalize_jsonrpc_identifier


@pytest.mark.parametrize("identifier", ["request-1", 0, 17])
def test_jsonrpc_identifier_owner_preserves_valid_string_and_integer_ids(identifier):
    assert normalize_jsonrpc_identifier(identifier) == identifier


@pytest.mark.parametrize("identifier", [True, False, None, 1.0, [], {}])
def test_jsonrpc_identifier_owner_rejects_non_string_non_integer_ids(identifier):
    assert normalize_jsonrpc_identifier(identifier) is None


def test_jsonrpc_identifier_validation_has_one_owner():
    package = Path(__file__).resolve().parents[1] / "gpu_gateway"
    protocol = (package / "protocol.py").read_text(encoding="utf-8")
    transport = (package / "mcp_transport.py").read_text(encoding="utf-8")

    assert protocol.count("def normalize_jsonrpc_identifier(") == 1
    assert "normalize_jsonrpc_identifier" in transport
    assert "isinstance(identifier, bool)" not in transport
    assert "not isinstance(identifier, (str, int))" not in transport
    tree = ast.parse(transport)
    oauth_errors = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_oauth_tool_auth_error"
    ]
    assert len(oauth_errors) == 2
    assert all(
        isinstance(node.args[0], ast.Name)
        and node.args[0].id == "identifier"
        for node in oauth_errors
    )
    normalized_ids = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "identifier" for target in node.targets)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "normalize_jsonrpc_identifier"
    ]
    assert len(normalized_ids) == 2


@pytest.mark.parametrize("name", [[], {}, 1, True, None])
def test_mcp_non_string_tool_name_rejected(web, name):
    response = web.client.post("/mcp", headers=web.headers, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": {}},
    })
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32602
