"""Guard ownership of statically named Modal runtime environment reads."""
import ast
import re
from pathlib import Path

from custom_training_plan import owner_training_adapter_environment
from map_training_configuration import map_training_adapter_environment
from test_configuration_support import (
    CONFIGURATION_OWNERSHIP, PROCESS_ENVIRONMENT_HANDOFF_OWNERS, SETTING_OWNERS,
    dotted_name, environment_reads, process_environment_handoffs,
    scan_environment_accesses,
)


MODAL_ROOT = Path(__file__).parent
REPOSITORY_ROOT = MODAL_ROOT.parents[2]


def test_modal_configuration_ownership_manifest_is_well_formed():
    assert set(CONFIGURATION_OWNERSHIP) == {
        "schema_version", "process_environment_handoffs", "settings",
    }
    assert type(CONFIGURATION_OWNERSHIP["schema_version"]) is int
    assert CONFIGURATION_OWNERSHIP["schema_version"] == 1
    settings = CONFIGURATION_OWNERSHIP["settings"]
    handoffs = CONFIGURATION_OWNERSHIP["process_environment_handoffs"]
    assert settings and handoffs
    assert all(
        isinstance(name, str) and name and
        (isinstance(owner, str) and owner or
         isinstance(owner, list) and owner and
         all(isinstance(path, str) and path for path in owner) and
         len(set(owner)) == len(owner))
        for name, owner in settings.items()
    )
    assert all(
        isinstance(name, str) and name and isinstance(paths, list) and paths and
        all(isinstance(path, str) and path for path in paths) and
        len(set(paths)) == len(paths)
        for name, paths in handoffs.items()
    )


def test_ownership_manifest_is_not_included_in_the_modal_runtime_directory():
    manifest = MODAL_ROOT.parents[0] / "contracts" / "modal-environment-ownership.json"
    assert manifest.is_file()
    assert MODAL_ROOT not in manifest.parents


def test_all_modal_environment_names_are_listed_in_architecture_inventory():
    inventory = (REPOSITORY_ROOT / "docs" / "architecture" / "configuration-ownership.md").read_text(
        encoding="utf-8"
    )
    documented = set(re.findall(r"`([A-Za-z][A-Za-z0-9_]*)`", inventory))
    assert set(SETTING_OWNERS) <= documented, (
        "Modal runtime environment names missing from the architecture inventory: "
        + ", ".join(sorted(set(SETTING_OWNERS) - documented))
    )


def test_all_statically_named_environment_reads_have_declared_owners():
    runtime_modules = sorted(
        path for path in MODAL_ROOT.rglob("*.py")
        if not path.name.startswith("test_")
    )
    observed = {setting: [] for setting in SETTING_OWNERS}
    for path in runtime_modules:
        for setting in environment_reads(path):
            observed[setting].append(path.relative_to(MODAL_ROOT).as_posix())
    for readers in observed.values():
        readers.sort()
    expected = {
        setting: readers if isinstance(readers, list) else [readers]
        for setting, readers in SETTING_OWNERS.items()
    }
    assert observed == expected


def test_process_environment_is_handed_only_to_declared_domain_parsers():
    observed = {name: set() for name in PROCESS_ENVIRONMENT_HANDOFF_OWNERS}
    unexpected = []
    for path in MODAL_ROOT.rglob("*.py"):
        if path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        relative = path.relative_to(MODAL_ROOT).as_posix()
        for function in process_environment_handoffs(tree):
            if function not in observed:
                unexpected.append((relative, function))
            else:
                observed[function].add(relative)
    assert observed == PROCESS_ENVIRONMENT_HANDOFF_OWNERS
    assert unexpected == []


def test_environment_handoff_guard_tracks_process_environment_aliases():
    samples = (
        "import os\nenv = os.environ\nconsume(env)",
        "import os as operating_system\nenv = operating_system.environ\nconsume(env)",
        "from os import environ as env\nconsume(env)",
    )
    for source in samples:
        assert process_environment_handoffs(ast.parse(source)) == ["consume"]


def test_adapter_environment_projection_uses_domain_profile_owners():
    map_settings = {
        name for name, owner in SETTING_OWNERS.items()
        if owner == "map_training_configuration.py" and name != "MAP_IMAGE_SOURCE_SHA"
    }
    owner_settings = {
        name for name, owner in SETTING_OWNERS.items()
        if owner == "custom_training_plan.py"
    }
    sample = {name: "configured" for name in map_settings | owner_settings}
    assert set(map_training_adapter_environment(sample)) == map_settings
    assert set(owner_training_adapter_environment(sample)) == owner_settings

    tree = ast.parse((MODAL_ROOT / "provider_adapter.py").read_text(encoding="utf-8"))
    projection = next(
        node.value for node in tree.body
        if isinstance(node, ast.Assign) and
        any(isinstance(target, ast.Name) and target.id == "ADAPTER_ENVIRONMENT"
            for target in node.targets)
    )
    assert isinstance(projection, ast.Dict)
    assert {
        value.func.id for value in projection.values
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
    } == {"map_training_adapter_environment", "owner_training_adapter_environment"}
    assert any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
        node.func.attr == "function" and any(
            keyword.arg == "env" and isinstance(keyword.value, ast.Name) and
            keyword.value.id == "ADAPTER_ENVIRONMENT"
            for keyword in node.keywords
        )
        for node in ast.walk(tree)
    )


def test_environment_read_scanner_covers_direct_and_aliased_access_forms(tmp_path):
    source = tmp_path / "environment_readers.py"
    source.write_text(
        "import os\n"
        "import os as operating_system\n"
        "from os import environ as process_environment\n"
        "from os import getenv as read_env\n"
        "unknown = os.environ.get('UNREGISTERED_RUNTIME_SETTING')\n"
        "allowed = frozenset({'TMPDIR', 'PATH'})\n"
        "child = {key: value for key, value in process_environment.items() if key in allowed}\n"
        "removed = process_environment.pop('HF_READ_TOKEN')\n"
        "present = 'UNREGISTERED_MEMBERSHIP_SETTING' in operating_system.environ\n"
        "direct = operating_system.getenv('MAP_IMAGE_SOURCE_SHA')\n"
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

    assert environment_reads(source) == {
        "UNREGISTERED_RUNTIME_SETTING", "UNREGISTERED_MEMBERSHIP_SETTING", "MAP_IMAGE_SOURCE_SHA",
        "TMPDIR", "PATH",
        "KAGGLE_API_TOKEN", "HF_READ_TOKEN", "HF_SPACE_READ_TOKEN", "RUNPOD_API_KEY",
        "PROVIDER_ADAPTER_KEY_ID",
    }


def test_environment_access_scan_shares_alias_resolution_for_reads_and_handoffs():
    tree = ast.parse(
        "import os as operating_system\n"
        "environment = operating_system.environ\n"
        "environment_alias = environment\n"
        "setting = environment_alias.get('OWNER_TRAINING_ADMISSION_ENABLED')\n"
        "project(environment_alias)\n"
    )
    accesses = scan_environment_accesses(tree)
    assert accesses.reads == {"OWNER_TRAINING_ADMISSION_ENABLED"}
    assert accesses.handoffs == ("project",)
