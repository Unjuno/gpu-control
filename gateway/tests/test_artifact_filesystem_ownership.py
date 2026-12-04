"""Guard the shared filesystem-capacity measurement boundary."""
import ast
from pathlib import Path


GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"
GATEWAY_DEPLOY_ROOT = GATEWAY_ROOT.parent / "deploy"


def test_artifact_capacity_consumers_share_filesystem_measurement_owner():
    consumers = (
        GATEWAY_ROOT / "artifacts.py",
        GATEWAY_DEPLOY_ROOT / "check_artifact_capacity.py",
    )
    for path in consumers:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        calls = {
            node.func.id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert {"dedicated_filesystem_issue", "available_bytes"} <= calls, path
        assert not any(
            isinstance(node, ast.Attribute) and node.attr == "statvfs"
            for node in ast.walk(tree)
        ), path

    owner = ast.parse((GATEWAY_ROOT / "artifact_filesystem.py").read_text(encoding="utf-8"))
    assert sum(
        isinstance(node, ast.Attribute) and node.attr == "statvfs"
        for node in ast.walk(owner)
    ) == 1
