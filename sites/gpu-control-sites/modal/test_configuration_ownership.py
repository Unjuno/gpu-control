"""Guard selected security-sensitive Modal settings against duplicate reads."""
import ast
from pathlib import Path


MODAL_ROOT = Path(__file__).parent
SETTING_OWNERS = {
    "MAP_IMAGE_SOURCE_SHA": "map_training_configuration.py",
    "MAP_TRAINING_SOURCE_SHA": "map_training_configuration.py",
    "MAP_TRAINING_MODAL_IMAGE_ID": "map_training_configuration.py",
    "MAP_TRAINING_IMAGE_DIGEST": "map_training_configuration.py",
    "MAP_TRAINING_RUNTIME_SECONDS": "map_training_configuration.py",
    "MAP_TRAINING_HOURLY_MICROUSD": "map_training_configuration.py",
    "MAP_TRAINING_QUOTE_EXPIRES_AT": "map_training_configuration.py",
    "MAP_TRAINING_ADMISSION_ENABLED": "map_training_configuration.py",
    "MAP_TRAINING_CONTROL_PLANE_SHA": "map_training_configuration.py",
    "OWNER_TRAINING_ADMISSION_ENABLED": "custom_training_plan.py",
    "OWNER_TRAINING_RUNTIME_IMAGE_ID": "custom_training_plan.py",
    "OWNER_TRAINING_HOURLY_MICROUSD": "custom_training_plan.py",
    "OWNER_TRAINING_STAGING_HOURLY_MICROUSD": "custom_training_plan.py",
    "OWNER_TRAINING_QUOTE_EXPIRES_AT": "custom_training_plan.py",
    "OWNER_TRAINING_MAX_RUNTIME_SECONDS": "custom_training_plan.py",
    "OWNER_TRAINING_MAX_COST_MICROUSD": "custom_training_plan.py",
    "OWNER_TRAINING_MONTHLY_MICROUSD": "custom_training_plan.py",
    "PROVIDER_ADAPTER_KEY_ID": "provider_adapter.py",
    "PROVIDER_ADAPTER_HMAC_KEY_B64": "provider_adapter.py",
    # One read decides route availability; the second projects only the token
    # into the isolated Kaggle submission subprocess.
    "KAGGLE_API_TOKEN": ("provider_adapter.py", "provider_runtime/kaggle_backend.py"),
    "HF_ARTIFACT_WRITE_TOKEN": "provider_adapter.py",
    "HF_SPACE_READ_TOKEN": "provider_adapter.py",
    "RUNPOD_API_KEY": "provider_adapter.py",
}
OWNED_SETTINGS = frozenset(SETTING_OWNERS)


def _environment_reads(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    environ_names = {"environ"}
    getenv_names = set()
    assignments = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
    ]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "os":
            getenv_names.update(alias.asname or alias.name for alias in node.names if alias.name == "getenv")

    def targets(node):
        if isinstance(node, ast.Assign):
            return node.targets
        if isinstance(node, ast.AnnAssign):
            return [node.target]
        return []

    def names(target):
        if isinstance(target, ast.Name):
            return {target.id}
        if isinstance(target, (ast.Tuple, ast.List)):
            return set().union(*(names(item) for item in target.elts))
        return set()

    changed = True
    while changed:
        changed = False
        for node in assignments:
            value = node.value
            new_environ_names = set()
            if (isinstance(value, ast.Attribute) and value.attr == "environ" and
                    isinstance(value.value, ast.Name) and value.value.id == "os"):
                new_environ_names = set().union(*(names(target) for target in targets(node)))
            elif isinstance(value, ast.Name) and value.id in environ_names:
                new_environ_names = set().union(*(names(target) for target in targets(node)))
            new_getenv_names = set()
            if (isinstance(value, ast.Attribute) and value.attr == "getenv" and
                    isinstance(value.value, ast.Name) and value.value.id == "os"):
                new_getenv_names = set().union(*(names(target) for target in targets(node)))
            elif isinstance(value, ast.Name) and value.id in getenv_names:
                new_getenv_names = set().union(*(names(target) for target in targets(node)))
            if not new_environ_names <= environ_names or not new_getenv_names <= getenv_names:
                environ_names.update(new_environ_names)
                getenv_names.update(new_getenv_names)
                changed = True

    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            target = node.func.value if isinstance(node.func, ast.Attribute) else None
            reads_environment = (
                isinstance(node.func, ast.Name) and node.func.id in getenv_names
            ) or (
                isinstance(node.func, ast.Attribute) and node.func.attr == "getenv" and
                isinstance(node.func.value, ast.Name) and node.func.value.id == "os"
            ) or (
                isinstance(node.func, ast.Attribute) and node.func.attr == "get" and
                ((isinstance(target, ast.Name) and target.id in environ_names) or
                 (isinstance(target, ast.Attribute) and target.attr == "environ" and
                  isinstance(target.value, ast.Name) and target.value.id == "os"))
            )
            if reads_environment and node.args[0].value in OWNED_SETTINGS:
                reads.add(node.args[0].value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "integer" and node.args
                and isinstance(node.args[0], ast.Constant) and node.args[0].value in OWNED_SETTINGS):
            reads.add(node.args[0].value)
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and node.slice.value in OWNED_SETTINGS:
                value = node.value
                if isinstance(value, ast.Name) and value.id in environ_names:
                    reads.add(node.slice.value)
                elif (isinstance(value, ast.Attribute) and value.attr == "environ"
                      and isinstance(value.value, ast.Name) and value.value.id == "os"):
                    reads.add(node.slice.value)
    return reads


def test_selected_security_sensitive_settings_have_declared_environment_readers():
    runtime_modules = [
        path for path in MODAL_ROOT.rglob("*.py")
        if not path.name.startswith("test_")
    ]
    observed = {setting: [] for setting in SETTING_OWNERS}
    for path in runtime_modules:
        for setting in _environment_reads(path):
            observed[setting].append(path.relative_to(MODAL_ROOT).as_posix())
    expected = {
        setting: list(readers) if isinstance(readers, tuple) else [readers]
        for setting, readers in SETTING_OWNERS.items()
    }
    assert observed == expected


def test_environment_read_scanner_covers_direct_and_aliased_access_forms(tmp_path):
    source = tmp_path / "environment_readers.py"
    source.write_text(
        "import os\n"
        "from os import getenv as read_env\n"
        "direct = os.getenv('MAP_IMAGE_SOURCE_SHA')\n"
        "imported = read_env('KAGGLE_API_TOKEN')\n"
        "getenv_alias = os.getenv\n"
        "aliased = getenv_alias('HF_SPACE_READ_TOKEN')\n"
        "settings = os.environ\n"
        "settings_alias = settings\n"
        "bracket = settings_alias['RUNPOD_API_KEY']\n"
        "def read(environ):\n"
        "    return environ.get('PROVIDER_ADAPTER_KEY_ID')\n",
        encoding="utf-8",
    )

    assert _environment_reads(source) == {
        "MAP_IMAGE_SOURCE_SHA", "KAGGLE_API_TOKEN", "HF_SPACE_READ_TOKEN",
        "RUNPOD_API_KEY", "PROVIDER_ADAPTER_KEY_ID",
    }
