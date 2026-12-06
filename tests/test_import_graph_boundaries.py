from __future__ import annotations

import ast
from pathlib import Path

from _architecture_support import (
    CORE_PACKAGE, GATEWAY_PACKAGE, REPOSITORY_ROOT, WORKLOAD_PAYLOAD_ROOTS,
    _control_plane_imports, _find_import_cycle, _import_roots,
    _python_module_graph, _python_private_api_violations,
)

PROJECT_CONTROL_PACKAGE = REPOSITORY_ROOT / "project_control"


def test_reusable_core_does_not_depend_on_gateway_or_site_hosts() -> None:
    forbidden_prefixes = {"gpu_gateway", "gpu_control_sites", "provider_runtime", "project_control"}
    violations = []
    for path in sorted(CORE_PACKAGE.rglob("*.py")):
        for module in sorted(_import_roots(path, forbidden_prefixes)):
            violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports {module}")

    assert violations == [], "Reusable gpu_control package must not depend on host apps:\n" + "\n".join(violations)


def test_import_root_scanner_detects_host_imports_and_literal_dynamic_loaders(tmp_path: Path) -> None:
    source = tmp_path / "core_module.py"
    source.write_text(
        "from gpu_control_sites.worker import dispatch\n"
        "import importlib as loader\n"
        "loader.import_module('gpu_gateway.service')\n"
        "__import__('provider_runtime.kaggle_backend')\n",
        encoding="utf-8",
    )

    assert _import_roots(
        source, {"gpu_gateway", "gpu_control_sites", "provider_runtime"}
    ) == {"gpu_control_sites", "gpu_gateway", "provider_runtime"}


def test_import_root_scanner_matches_nested_prefixes(tmp_path: Path) -> None:
    source = tmp_path / "project_check.py"
    source.write_text(
        "from gpu_control.providers.runpod_adapter import RunPodAdapter\n"
        "from gpu_control import providers\n"
        "import importlib as loader\n"
        "loader.import_module('gpu_control.providers.modal')\n",
        encoding="utf-8",
    )
    assert _import_roots(source, {"gpu_control.providers"}) == {"gpu_control.providers"}

def test_reusable_core_implementation_imports_are_acyclic() -> None:
    graph = _python_module_graph(CORE_PACKAGE, "gpu_control")
    assert _find_import_cycle(graph) is None


def test_project_checks_is_acyclic_and_does_not_depend_on_host_applications() -> None:
    graph = _python_module_graph(PROJECT_CONTROL_PACKAGE, "project_control",
                                 excluded_roots=(PROJECT_CONTROL_PACKAGE / "tests",))
    cycle = _find_import_cycle(graph)
    assert cycle is None, "Project Checks runtime imports must remain acyclic: " + " -> ".join(cycle or [])

    forbidden_prefixes = {
        "gpu_gateway", "gpu_control_sites", "provider_runtime", "gpu_control.providers",
    }
    test_root = PROJECT_CONTROL_PACKAGE / "tests"
    violations = []
    for path in sorted(PROJECT_CONTROL_PACKAGE.rglob("*.py")):
        if path.is_relative_to(test_root):
            continue
        for module in sorted(_import_roots(path, forbidden_prefixes)):
            violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports {module}")
        violations.extend(_python_private_api_violations(
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path)),
            str(path.relative_to(REPOSITORY_ROOT)),
            "project_control",
        ))
    assert violations == [], (
        "Project Checks must not depend on host applications, provider adapters, "
        "or cross module-private APIs:\n"
        + "\n".join(violations)
    )


def test_reusable_core_does_not_cross_module_private_apis() -> None:
    violations = []
    for path in sorted(CORE_PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        violations.extend(_python_private_api_violations(
            tree, str(path.relative_to(REPOSITORY_ROOT)), "gpu_control",
        ))
    assert violations == [], "Reusable core private APIs must remain module-local:\n" + "\n".join(violations)


def test_private_api_scanner_covers_import_forms_and_attribute_reads() -> None:
    tree = ast.parse(
        "from .module import _relative_private\n"
        "from gpu_control.module import _qualified_private\n"
        "from gpu_control import _package_private\n"
        "value = client._internal_value\n"
        "client._internal_call()\n"
        "self._same_object_helper()\n"
        "super()._base_helper()\n"
    )
    assert _python_private_api_violations(tree, "fixture.py", "gpu_control") == [
        "fixture.py:1 imports private names ['_relative_private']",
        "fixture.py:2 imports private names ['_qualified_private']",
        "fixture.py:3 imports private names ['_package_private']",
        "fixture.py:4 accesses private API client._internal_value",
        "fixture.py:5 accesses private API client._internal_call",
    ]

def test_workload_payloads_do_not_import_control_plane_packages() -> None:
    violations = []
    for root in WORKLOAD_PAYLOAD_ROOTS:
        for path in sorted(root.rglob("*.py")):
            for module in sorted(_control_plane_imports(path)):
                violations.append(f"{path.relative_to(REPOSITORY_ROOT)} imports {module}")

    assert violations == [], (
        "Workload payloads must remain separate from trusted control-plane code:\n"
        + "\n".join(violations)
    )

def test_workload_import_guard_detects_control_plane_imports(tmp_path: Path) -> None:
    payload = tmp_path / "payload.py"
    payload.write_text(
        "import torch\nfrom orbitune.model import OrbituneGPT\n"
        "from gpu_gateway.providers import run_experiment\n"
        "from .gpu_control import policy\n",
        encoding="utf-8",
    )

    assert _control_plane_imports(payload) == {"gpu_control", "gpu_gateway"}

def test_workload_import_guard_detects_literal_dynamic_control_plane_imports(tmp_path: Path) -> None:
    payload = tmp_path / "payload.py"
    payload.write_text(
        "import importlib as loader\n"
        "from importlib import import_module as load_module\n"
        "import builtins as runtime\n"
        "from builtins import __import__ as builtin_import\n"
        "loader_alias = loader\n"
        "function_alias = load_module\n"
        "builtin_alias = runtime.__import__\n"
        "loader.import_module('torch')\n"
        "loader.import_module('gpu_gateway.providers')\n"
        "loader.import_module(name='gpu_control.dynamic')\n"
        "loader_alias.import_module('gpu_control_sites.alias')\n"
        "load_module('gpu_control.policy')\n"
        "function_alias('gpu_gateway.function_alias')\n"
        "runtime.__import__('gpu_control_sites.worker')\n"
        "builtin_alias(name='gpu_gateway.builtin_alias')\n"
        "__import__('gpu_gateway.registry')\n"
        "__import__(name='gpu_gateway.backends')\n"
        "builtin_import('gpu_control.source')\n",
        encoding="utf-8",
    )

    assert _control_plane_imports(payload) == {
        "gpu_control", "gpu_control_sites", "gpu_gateway",
    }

def test_gateway_backend_contracts_and_factory_keep_dependency_direction() -> None:
    graph = _python_module_graph(GATEWAY_PACKAGE, "gpu_gateway")
    assert graph["gpu_gateway.backend_contracts"] == {
        "gpu_gateway.provider_lifecycle_contract",
    }
    assert "gpu_gateway.backends" not in graph["gpu_gateway.local_backend"]
    assert "gpu_gateway.registry" not in graph["gpu_gateway.backends"]
    assert "gpu_gateway.backends" not in graph["gpu_gateway.backend_factory"]

def test_gateway_implementation_imports_are_acyclic() -> None:
    graph = _python_module_graph(GATEWAY_PACKAGE, "gpu_gateway")
    assert _find_import_cycle(graph) is None

def test_import_cycle_detector_reports_a_concrete_path() -> None:
    graph = {"a": {"b"}, "b": {"c"}, "c": {"a"}}
    assert _find_import_cycle(graph) == ["a", "b", "c", "a"]
