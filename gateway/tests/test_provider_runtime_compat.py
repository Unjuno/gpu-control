"""Verify the packaged Gateway image loads the Sites-owned provider runtime."""
from __future__ import annotations

import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys


LEGACY_MODULES = {
    "kaggle_backend", "huggingface_space_backend", "huggingface_artifacts",
    "kaggle_bridge", "orbitune_workload",
}


def test_gateway_production_code_uses_the_canonical_provider_runtime_namespace() -> None:
    package = Path(__file__).parents[1] / "gpu_gateway"
    offenders = []

    for path in sorted(package.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module in LEGACY_MODULES or (node.module is None and any(
                    alias.name in LEGACY_MODULES for alias in node.names
                )):
                    offenders.append(f"{path.name}:{node.lineno}: {node.module}")
            elif isinstance(node, ast.Import) and any(
                alias.name in {f"gpu_gateway.{name}" for name in LEGACY_MODULES}
                for alias in node.names
            ):
                offenders.append(f"{path.name}:{node.lineno}: legacy provider import")

    assert offenders == [], "Gateway must use its single private provider namespace:\n" + "\n".join(offenders)


def test_gateway_image_packages_and_loads_the_canonical_provider_runtime(tmp_path: Path) -> None:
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
    shutil.copytree(repository / "sites/gpu-control-sites/modal/provider_runtime",
                    image / "provider_runtime")
    shutil.copyfile(repository / "sites/gpu-control-sites/modal/workload_registry.py",
                    image / "workload_registry.py")
    environment = {"PATH": os.environ["PATH"], "PYTHONPATH": str(image)}
    modules = ", ".join(repr(name) for name in sorted(LEGACY_MODULES))
    imports = (
        "import gpu_gateway._sites_provider_runtime; "
        f"import importlib; [importlib.import_module('gpu_gateway._provider_runtime.' + name) "
        f"for name in ({modules},)]"
    )
    result = subprocess.run(
        [sys.executable, "-c", imports], cwd=image, env=environment,
        capture_output=True, text=True, timeout=10, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_worker_image_contains_source_verifier_and_provider_clients() -> None:
    gateway = Path(__file__).parents[1]
    dockerfile = (gateway / "Dockerfile.worker").read_text(encoding="utf-8")
    requirements = (gateway / "requirements-worker.txt").read_text(encoding="utf-8")
    assert "apt-get install -y --no-install-recommends git" in dockerfile
    assert "rm -rf /var/lib/apt/lists/*" in dockerfile
    assert "COPY sites/gpu-control-sites/modal/provider_runtime ./provider_runtime" in dockerfile
    assert "COPY gateway/workloads ./workloads" not in dockerfile
    assert "kaggle==" in requirements
    assert "six==" in requirements
    assert "huggingface_hub==" in requirements
    assert "gradio_client==" in requirements
