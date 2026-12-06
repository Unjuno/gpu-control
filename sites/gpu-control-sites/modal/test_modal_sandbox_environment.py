"""Keep the fixed CPU Sandbox environment aligned with its workload reader."""
import ast
from pathlib import Path


MODAL_ROOT = Path(__file__).parent
INFERENCE = MODAL_ROOT.parent / "workloads" / "tiny_stories_inference" / "inference.py"


def _environment_keys(source: str) -> set[str]:
    tree = ast.parse(source)
    keys = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            target = node.value
            if (isinstance(target, ast.Attribute) and target.attr == "environ" and
                    isinstance(target.value, ast.Name) and target.value.id == "os" and
                    isinstance(node.slice.value, str) and node.slice.value.startswith("GPU_CONTROL_")):
                keys.add(node.slice.value)
    return keys


def _projected_keys(source: str) -> set[str]:
    tree = ast.parse(source)
    return {
        node.value for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and
        node.value.startswith("GPU_CONTROL_")
    }


def test_fixed_cpu_sandbox_projects_exactly_the_environment_read_by_workload():
    app_source = (MODAL_ROOT / "app.py").read_text(encoding="utf-8")
    inference_source = INFERENCE.read_text(encoding="utf-8")
    assert _projected_keys(app_source) == _environment_keys(inference_source)
    assert "GPU_CONTROL_MODAL_IMAGE_FINGERPRINT" not in _projected_keys(app_source)
    # Image identity remains validated at the authenticated adapter boundary.
    assert 'payload["image_fingerprint"] != WORKLOAD_IMAGE_FINGERPRINT' in app_source
