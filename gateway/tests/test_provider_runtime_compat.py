"""Keep legacy Gateway imports as aliases to the Sites-owned runtime."""
from __future__ import annotations

import ast
from importlib import import_module
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.mark.parametrize("module_name", [
    "kaggle_backend",
    "huggingface_space_backend",
    "huggingface_artifacts",
    "kaggle_bridge",
    "orbitune_workload",
])
def test_gateway_compatibility_import_is_the_sites_runtime_module(module_name: str) -> None:
    compatibility = import_module(f"gpu_gateway.{module_name}")
    canonical = import_module(f"gpu_gateway._provider_runtime.{module_name}")

    assert compatibility is canonical
    assert canonical.__name__ == f"gpu_gateway._provider_runtime.{module_name}"


def test_gateway_production_code_uses_the_canonical_provider_runtime_namespace() -> None:
    package = Path(__file__).parents[1] / "gpu_gateway"
    compatibility_names = {
        "kaggle_backend", "huggingface_space_backend", "huggingface_artifacts",
        "kaggle_bridge", "orbitune_workload",
    }
    compatibility_modules = {f"gpu_gateway.{name}" for name in compatibility_names}
    compatibility_shims = {f"{name}.py" for name in compatibility_names}
    offenders = []

    for path in sorted(package.glob("*.py")):
        if path.name in compatibility_shims:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                imported = {alias.name for alias in node.names}
                if node.level == 1 and node.module in compatibility_names:
                    offenders.append(f"{path.name}:{node.lineno}: .{node.module}")
                elif node.level == 0 and node.module in compatibility_modules:
                    offenders.append(f"{path.name}:{node.lineno}: {node.module}")
                elif node.level == 0 and any(
                    f"{node.module}.{name}" in compatibility_modules for name in imported
                ):
                    offenders.append(f"{path.name}:{node.lineno}: {node.module}")
            elif isinstance(node, ast.Import):
                offenders.extend(
                    f"{path.name}:{node.lineno}: {alias.name}"
                    for alias in node.names if alias.name in compatibility_modules
                )

    assert offenders == [], (
        "Gateway production code must import Sites-owned provider modules via "
        "gpu_gateway._provider_runtime; legacy module paths are compatibility "
        "shims for external callers:\n" + "\n".join(offenders)
    )


def test_gateway_image_packages_registry_required_by_sites_runtime(tmp_path: Path) -> None:
    repository = Path(__file__).resolve().parents[2]
    registry_copy = (
        "COPY sites/gpu-control-sites/modal/workload_registry.py ./workload_registry.py"
    )
    for dockerfile in (repository / "gateway/Dockerfile",
                       repository / "gateway/Dockerfile.worker"):
        assert registry_copy in dockerfile.read_text(encoding="utf-8")

    image = tmp_path / "app" / "gateway"
    image.mkdir(parents=True)
    shutil.copytree(repository / "gateway/gpu_gateway", image / "gpu_gateway")
    shutil.copytree(
        repository / "sites/gpu-control-sites/modal/provider_runtime",
        image / "provider_runtime",
    )
    shutil.copyfile(
        repository / "sites/gpu-control-sites/modal/workload_registry.py",
        image / "workload_registry.py",
    )
    environment = {"PATH": os.environ["PATH"], "PYTHONPATH": str(image)}
    imports = "; ".join(
        f"import gpu_gateway.{module_name}"
        for module_name in (
            "kaggle_backend", "huggingface_space_backend", "huggingface_artifacts",
            "kaggle_bridge", "orbitune_workload",
        )
    )
    result = subprocess.run(
        [sys.executable, "-c", imports],
        cwd=image,
        env=environment,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
