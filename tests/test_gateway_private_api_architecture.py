from __future__ import annotations

import ast

from _architecture_support import GATEWAY_PACKAGE, _python_private_api_violations


def test_gateway_modules_do_not_depend_on_other_modules_private_apis() -> None:
    violations: list[str] = []
    for path in sorted(GATEWAY_PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        violations.extend(
            _python_private_api_violations(
                tree,
                path.name,
                "gpu_gateway",
                allowed_private_imports=frozenset({(1, None, ("_sites_provider_runtime",))}),
            )
        )
    assert violations == [], (
        "Gateway private APIs must remain module-local, except for the explicit "
        "provider runtime loader import:\n" + "\n".join(violations)
    )

def test_gateway_private_api_import_guard_covers_absolute_imports() -> None:
    tree = ast.parse(
        "from gpu_gateway.worker import _submit\n"
        "from gpu_gateway import _internal\n"
        "from . import _sites_provider_runtime as loader\n"
    )
    assert _python_private_api_violations(
        tree,
        "fixture.py",
        "gpu_gateway",
        allowed_private_imports=frozenset({(1, None, ("_sites_provider_runtime",))}),
    ) == [
        "fixture.py:1 imports private names ['_submit']",
        "fixture.py:2 imports private names ['_internal']",
    ]

def test_gateway_private_attribute_guard_covers_reads_and_calls() -> None:
    tree = ast.parse(
        "value = plan._internal\n"
        "plan._execute()\n"
        "self._local_helper()\n"
        "super()._base_helper()\n"
    )
    assert _python_private_api_violations(tree, "fixture.py", "gpu_gateway") == [
        "fixture.py:1 accesses private API plan._internal",
        "fixture.py:2 accesses private API plan._execute",
    ]
