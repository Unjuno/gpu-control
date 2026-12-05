"""Keep the Sites provider runtime behind one private Gateway namespace."""

import ast
from pathlib import Path


LEGACY_MODULES = {
    "kaggle_backend", "huggingface_space_backend", "huggingface_artifacts",
    "kaggle_bridge", "orbitune_workload",
}


def _imports_legacy_provider_module(tree: ast.Module) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level == 1 and (
                node.module in LEGACY_MODULES
                or (node.module is None and any(alias.name in LEGACY_MODULES for alias in node.names))
            ):
                return True
            if node.module in {f"gpu_gateway.{name}" for name in LEGACY_MODULES}:
                return True
            if node.module == "gpu_gateway" and any(alias.name in LEGACY_MODULES for alias in node.names):
                return True
        elif isinstance(node, ast.Import) and any(
            alias.name in {f"gpu_gateway.{name}" for name in LEGACY_MODULES}
            for alias in node.names
        ):
            return True
    return False


def test_provider_runtime_has_no_legacy_gateway_alias_modules_or_imports():
    repository_root = Path(__file__).resolve().parents[2]
    gateway_package = repository_root / "gateway" / "gpu_gateway"
    gateway_tests = repository_root / "gateway" / "tests"

    assert not any((gateway_package / f"{name}.py").exists() for name in LEGACY_MODULES)
    sources = [*gateway_package.glob("*.py"), *gateway_tests.glob("*.py")]
    offenders = [
        f"{path.relative_to(repository_root)} imports a retired provider alias"
        for path in sources
        if _imports_legacy_provider_module(ast.parse(path.read_text(encoding="utf-8"), filename=str(path)))
        and path.name not in {"test_provider_runtime_namespace.py", "test_provider_runtime_compat.py"}
    ]
    assert offenders == []
