"""Guard the Gateway test-module structure against silent test shadowing."""

import ast
import re
from collections import defaultdict
from pathlib import Path


_CI_EXCLUDED_TEST_MODULES = {
    "test_caddy_proxy_integration.py": "opt-in disposable Docker/Caddy acceptance",
    "test_local_backend_integration.py": "requires a disposable local container runtime",
    "test_local_lifecycle_integration.py": "requires a disposable local container runtime",
    "test_local_mcp_integration.py": "requires a disposable local container runtime",
    "test_postgres_lifecycle_integration.py": "requires operator-provided Docker and CPU image fixtures",
}


def test_gateway_test_modules_define_each_top_level_test_once():
    test_directory = Path(__file__).parent
    duplicates = []

    for path in sorted(test_directory.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        locations = defaultdict(list)
        for node in tree.body:
            is_function = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            if is_function and node.name.startswith("test_"):
                locations[node.name].append(node.lineno)

        duplicates.extend(
            f"{path.name}:{name} at lines {lines}"
            for name, lines in locations.items()
            if len(lines) > 1
        )

    assert duplicates == [], (
        "Gateway test functions with the same top-level name overwrite earlier "
        "definitions during Python module loading:\n" + "\n".join(duplicates)
    )


def test_gateway_test_modules_have_a_ci_owner_or_documented_environment_exemption():
    repository_root = Path(__file__).resolve().parents[2]
    test_directory = Path(__file__).parent
    workflow = (repository_root / ".github/workflows/gateway-ci.yml").read_text(
        encoding="utf-8"
    )
    ci_owned = set(re.findall(r"gateway/tests/(test_[A-Za-z0-9_]+\.py)", workflow))
    repository_modules = {path.name for path in test_directory.glob("test_*.py")}
    exempt = set(_CI_EXCLUDED_TEST_MODULES)

    assert all(reason.strip() for reason in _CI_EXCLUDED_TEST_MODULES.values()), (
        "Each environment exemption needs a reason"
    )
    assert ci_owned <= repository_modules, (
        "Gateway CI selects missing test modules: "
        + ", ".join(sorted(ci_owned - repository_modules))
    )
    assert ci_owned.isdisjoint(exempt), (
        "Gateway modules cannot be both CI-owned and environment-exempt: "
        + ", ".join(sorted(ci_owned & exempt))
    )
    assert repository_modules == ci_owned | exempt, (
        "Every Gateway test module needs a CI job or a documented environment "
        "exemption. Missing ownership: "
        + ", ".join(sorted(repository_modules - ci_owned - exempt))
        + "; stale exemptions: "
        + ", ".join(sorted(exempt - repository_modules))
    )
