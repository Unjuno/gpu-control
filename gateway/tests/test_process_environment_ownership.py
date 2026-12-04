"""Gateway process-environment access ownership contracts."""
import ast
from pathlib import Path

from configuration_environment_test_support import (
    _environment_reads,
    _is_os_environ,
    _process_environment_accesses,
    _reads_process_environment,
)

GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"

def test_process_environment_reads_stay_in_explicit_gateway_owners():
    owners = {
        "admission.py",
        "config.py",
        "local_backend.py",
        "workload_config.py",
    }
    observed = {
        path.relative_to(GATEWAY_ROOT).as_posix()
        for path in GATEWAY_ROOT.rglob("*.py")
        if _reads_process_environment(path)
    }
    assert observed == owners


def test_process_environment_owner_scan_covers_import_aliases(tmp_path):
    module = tmp_path / "environment_reader.py"
    module.write_text(
        "import os as operating_system\n"
        "operating_system.environ.get('DIRECT')\n"
        "from os import environ as environment, getenv as read_env\n"
        "environment.get('IMPORTED')\n"
        "read_env('FUNCTION')\n",
        encoding="utf-8",
    )
    assert _reads_process_environment(module)


def test_process_environment_access_stays_at_settings_wrapper():
    tree = ast.parse((GATEWAY_ROOT / "config.py").read_text(encoding="utf-8"))
    settings = next(node for node in tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    methods = {
        node.name: node for node in settings.body
        if isinstance(node, ast.FunctionDef)
    }
    wrapper = methods["from_env"]
    parser = methods["from_environment"]
    assert sum(_is_os_environ(node) for node in ast.walk(wrapper)) == 1
    assert not any(_is_os_environ(node) for node in ast.walk(parser))
    accesses = _process_environment_accesses(tree)
    assert len(accesses) == 1
    assert accesses[0] in set(ast.walk(wrapper))
    delegates = [
        node for node in ast.walk(wrapper)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        and node.func.attr == "from_environment"
    ]
    assert len(delegates) == 1
    assert len(delegates[0].args) == 1 and _is_os_environ(delegates[0].args[0])


def test_environment_read_scanner_covers_common_python_access_forms(tmp_path):
    module = tmp_path / "settings_reader.py"
    module.write_text(
        "import os\n"
        "env = os.environ\n"
        "os.getenv('DIRECT_GETENV')\n"
        "env.get('ALIASED_GET')\n"
        "os.environ.get('DIRECT_GET')\n"
        "os.environ['DIRECT_SUBSCRIPT']\n"
        "from os import environ as imported_environment, getenv as read_environment\n"
        "imported_environment.get('IMPORTED')\n"
        "read_environment('FUNCTION')\n"
        "from os import *\n"
        "environ.get('WILDCARD_GET')\n"
        "getenv('WILDCARD_GETENV')\n"
        "def from_environment(environment):\n"
        "    explicit_snapshot = environment\n"
        "    explicit_snapshot.get('MAPPED')\n"
        "def other_reader():\n"
        "    import os as operating_system\n"
        "    from os import environ as local_environment\n"
        "    from os import getenv as read_environment\n"
        "    value = operating_system.environ.get('MODULE_ALIAS_GET')\n"
        "    value = operating_system.environ['MODULE_ALIAS_SUBSCRIPT']\n"
        "    value = operating_system.getenv('MODULE_ALIAS_GETENV')\n"
        "    value = local_environment.get('LOCAL_IMPORT')\n"
        "    return read_environment('LOCAL_GETENV')\n",
        encoding="utf-8",
    )
    expected = {"DIRECT_GETENV", "ALIASED_GET", "DIRECT_GET", "DIRECT_SUBSCRIPT",
                "IMPORTED", "FUNCTION", "MAPPED", "MODULE_ALIAS_GET",
                "MODULE_ALIAS_SUBSCRIPT", "MODULE_ALIAS_GETENV", "LOCAL_IMPORT", "LOCAL_GETENV",
                "WILDCARD_GET", "WILDCARD_GETENV"}
    assert _environment_reads(module, expected) == expected
    assert len(_process_environment_accesses(ast.parse(module.read_text(encoding="utf-8")))) == 13
