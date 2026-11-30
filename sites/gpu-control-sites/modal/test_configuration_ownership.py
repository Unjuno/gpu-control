"""Guard the MAP security-sensitive settings against duplicate interpretation."""
import ast
from pathlib import Path


MODAL_ROOT = Path(__file__).parent
MAP_SETTINGS = {
    "MAP_TRAINING_ADMISSION_ENABLED",
    "MAP_TRAINING_CONTROL_PLANE_SHA",
}
OWNER_MODULE = "map_training_configuration.py"


def _environment_reads(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
            if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value in MAP_SETTINGS:
                reads.add(node.args[0].value)
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and node.slice.value in MAP_SETTINGS:
                value = node.value
                if isinstance(value, ast.Name) and value.id == "environ":
                    reads.add(node.slice.value)
                elif (isinstance(value, ast.Attribute) and value.attr == "environ"
                      and isinstance(value.value, ast.Name) and value.value.id == "os"):
                    reads.add(node.slice.value)
    return reads


def test_map_admission_and_control_plane_settings_have_one_environment_reader():
    runtime_modules = [
        path for path in MODAL_ROOT.rglob("*.py")
        if not path.name.startswith("test_") and path.name != OWNER_MODULE
    ]
    duplicates = {path.name: sorted(_environment_reads(path))
                  for path in runtime_modules if _environment_reads(path)}
    assert duplicates == {}
    assert _environment_reads(MODAL_ROOT / OWNER_MODULE) == MAP_SETTINGS
