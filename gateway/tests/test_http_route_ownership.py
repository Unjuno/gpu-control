"""Guard ownership and composition of Gateway HTTP routes."""
import ast
from pathlib import Path


GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"


def _route_paths(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        decorator.args[0].value
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for decorator in node.decorator_list
        if isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr in {"get", "post", "put", "patch", "delete", "api_route"}
        and decorator.args
        and isinstance(decorator.args[0], ast.Constant)
        and isinstance(decorator.args[0].value, str)
    }


def test_readiness_http_route_delegates_to_one_policy_owner():
    app_path = GATEWAY_ROOT / "app.py"
    app_tree = ast.parse(app_path.read_text(encoding="utf-8"), filename=str(app_path))
    create_app = next(node for node in app_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    readiness = next(node for node in ast.walk(create_app)
                     if isinstance(node, ast.FunctionDef) and node.name == "readiness")
    calls = [node for node in ast.walk(readiness)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
             and node.func.id == "gateway_readiness_response"]
    assert len(calls) == 1
    assert len(readiness.body) == 1
    assert isinstance(readiness.body[0], ast.Return)

    policy_path = GATEWAY_ROOT / "readiness.py"
    policy_tree = ast.parse(policy_path.read_text(encoding="utf-8"), filename=str(policy_path))
    owners = [node for node in policy_tree.body
              if isinstance(node, ast.FunctionDef) and node.name == "gateway_readiness_response"]
    assert len(owners) == 1


def test_mcp_http_route_delegates_transport_policy_to_one_owner():
    app_path = GATEWAY_ROOT / "app.py"
    app_tree = ast.parse(app_path.read_text(encoding="utf-8"), filename=str(app_path))
    create_app = next(node for node in app_tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    mcp_route = next(node for node in ast.walk(create_app)
                     if isinstance(node, ast.AsyncFunctionDef) and node.name == "mcp")
    route_calls = [node for node in ast.walk(mcp_route)
                   if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                   and node.func.id == "handle_mcp_request"]
    assert len(route_calls) == 1
    assert len(mcp_route.body) == 2
    assert isinstance(mcp_route.body[0], ast.Expr)
    assert isinstance(mcp_route.body[1], ast.Return)

    transport_path = GATEWAY_ROOT / "mcp_transport.py"
    transport_tree = ast.parse(transport_path.read_text(encoding="utf-8"), filename=str(transport_path))
    owners = [node for node in transport_tree.body
              if isinstance(node, ast.AsyncFunctionDef) and node.name == "handle_mcp_request"]
    assert len(owners) == 1
    owner_calls = {node.func.id for node in ast.walk(owners[0])
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    owner_references = {node.id for node in ast.walk(owners[0]) if isinstance(node, ast.Name)}
    assert {"validate_headers", "required_chatgpt_scope", "_oauth_tool_auth_error"} <= owner_calls
    assert "dispatch" in owner_references
    assert not any(isinstance(node, ast.FunctionDef) and node.name == "_oauth_tool_auth_error"
                   for node in app_tree.body)

    app_imports = {alias.name for node in app_tree.body if isinstance(node, ast.ImportFrom)
                   for alias in node.names}
    app_module_imports = {alias.name for node in app_tree.body if isinstance(node, ast.Import)
                          for alias in node.names}
    assert "json" not in app_imports | app_module_imports

    inputs_path = GATEWAY_ROOT / "http_inputs.py"
    inputs_tree = ast.parse(inputs_path.read_text(encoding="utf-8"), filename=str(inputs_path))
    reader = next(node for node in inputs_tree.body
                  if isinstance(node, ast.ClassDef) and node.name == "RequestBodyReader")
    reader_methods = {node.name for node in reader.body
                      if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert reader_methods >= {
        "raw_body", "parse_json_body", "raw_json_body", "json_body", "form_body",
    }


def test_auth_http_routes_have_one_router_owner():
    auth_paths = {
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
        "/auth/login",
        "/auth/setup",
        "/auth/callback",
        "/auth/logout",
        "/api/session",
        "/.well-known/oauth-authorization-server",
        "/oauth/register",
        "/oauth/authorize",
        "/oauth/token",
        "/oauth/revoke",
    }

    app_paths = _route_paths(GATEWAY_ROOT / "app.py")
    auth_owner_paths = _route_paths(GATEWAY_ROOT / "auth_http.py")
    assert not (app_paths & auth_paths)
    assert auth_owner_paths == auth_paths


def test_sites_delegation_http_route_has_one_router_owner():
    app_paths = _route_paths(GATEWAY_ROOT / "app.py")
    sites_path = "/internal/sites/v1/tools/{name}"
    sites_tree = ast.parse((GATEWAY_ROOT / "sites_http.py").read_text(encoding="utf-8"))
    route_owners = [
        node for node in ast.walk(sites_tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "invoke_from_sites"
    ]
    assert sites_path not in app_paths
    assert len(route_owners) == 1
    assert any(
        isinstance(decorator, ast.Call)
        and isinstance(decorator.func, ast.Attribute)
        and decorator.func.attr == "post"
        and decorator.args
        and isinstance(decorator.args[0], ast.Constant)
        and decorator.args[0].value == sites_path
        for decorator in route_owners[0].decorator_list
    )


def test_browser_tool_and_approval_http_routes_have_one_owner():
    browser_paths = {"/api/tools", "/api/tools/{name}", "/api/approvals/{run_id}"}
    app_paths = _route_paths(GATEWAY_ROOT / "app.py")
    owner_paths = _route_paths(GATEWAY_ROOT / "tools_http.py")
    assert not (app_paths & browser_paths)
    assert browser_paths <= owner_paths


def test_application_installs_shared_http_policies_once():
    app_tree = ast.parse((GATEWAY_ROOT / "app.py").read_text(encoding="utf-8"))
    factory = next(node for node in app_tree.body
                   if isinstance(node, ast.FunctionDef) and node.name == "create_app")
    policy_calls = [node for node in ast.walk(factory)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "install_http_policies"]
    assert len(policy_calls) == 1
    assert not any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and node.name in {"headers", "gateway_error"}
                   for node in factory.body)

    policy_tree = ast.parse((GATEWAY_ROOT / "http_policy.py").read_text(encoding="utf-8"))
    policy_factory = next(node for node in policy_tree.body
                          if isinstance(node, ast.FunctionDef)
                          and node.name == "install_http_policies")
    assert len([node for node in policy_factory.body
                if isinstance(node, ast.AsyncFunctionDef)
                and node.name in {"headers", "gateway_error"}]) == 2
