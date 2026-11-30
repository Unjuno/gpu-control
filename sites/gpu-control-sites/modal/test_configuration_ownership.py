"""Guard selected security-sensitive Modal settings against duplicate reads."""
import ast
from pathlib import Path


MODAL_ROOT = Path(__file__).parent
OWNED_SETTINGS = {
    "MAP_TRAINING_ADMISSION_ENABLED",
    "MAP_TRAINING_CONTROL_PLANE_SHA",
    "OWNER_TRAINING_RUNTIME_IMAGE_ID",
}
SETTING_OWNERS = {
    "MAP_TRAINING_ADMISSION_ENABLED": "map_training_configuration.py",
    "MAP_TRAINING_CONTROL_PLANE_SHA": "map_training_configuration.py",
    "OWNER_TRAINING_RUNTIME_IMAGE_ID": "custom_training_plan.py",
}


def _environment_reads(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value in OWNED_SETTINGS:
                reads.add(node.args[0].value)
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and node.slice.value in OWNED_SETTINGS:
                value = node.value
                if isinstance(value, ast.Name) and value.id == "environ":
                    reads.add(node.slice.value)
                elif (isinstance(value, ast.Attribute) and value.attr == "environ"
                      and isinstance(value.value, ast.Name) and value.value.id == "os"):
                    reads.add(node.slice.value)
    return reads


def test_security_sensitive_settings_have_one_declared_environment_reader():
    runtime_modules = [
        path for path in MODAL_ROOT.rglob("*.py")
        if not path.name.startswith("test_")
    ]
    observed = {setting: [] for setting in SETTING_OWNERS}
    for path in runtime_modules:
        for setting in _environment_reads(path):
            observed[setting].append(path.name)
    assert observed == {setting: [owner] for setting, owner in SETTING_OWNERS.items()}
