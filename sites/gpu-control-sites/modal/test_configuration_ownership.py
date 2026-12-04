"""Guard ownership of statically named Modal runtime environment reads."""
import ast
import re
from pathlib import Path

from custom_training_plan import owner_training_adapter_environment
from map_training_configuration import map_training_adapter_environment
from test_configuration_support import (
    dotted_name, environment_reads, process_environment_handoffs,
    scan_environment_accesses,
)


MODAL_ROOT = Path(__file__).parent
REPOSITORY_ROOT = MODAL_ROOT.parents[2]
PROCESS_ENVIRONMENT_HANDOFF_OWNERS = {
    "map_training_adapter_environment": {"provider_adapter.py"},
    "owner_training_adapter_environment": {"provider_adapter.py"},
    "owner_training_profile_settings": {"provider_adapter.py"},
    "owner_training_admission_enabled": {"provider_adapter.py"},
    "map_training_control_plane_sha": {"provider_adapter.py"},
}
SETTING_OWNERS = {
    # Build-baked identity and deployment-owned MAP profile.
    "MAP_IMAGE_SOURCE_SHA": "map_training_configuration.py",
    "MAP_TRAINING_SOURCE_SHA": "map_training_configuration.py",
    "MAP_TRAINING_MODAL_IMAGE_ID": "map_training_configuration.py",
    "MAP_TRAINING_IMAGE_DIGEST": "map_training_configuration.py",
    "MAP_TRAINING_RUNTIME_SECONDS": "map_training_configuration.py",
    "MAP_TRAINING_HOURLY_MICROUSD": "map_training_configuration.py",
    "MAP_TRAINING_QUOTE_EXPIRES_AT": "map_training_configuration.py",
    "MAP_TRAINING_ADMISSION_ENABLED": "map_training_configuration.py",
    "MAP_TRAINING_CONTROL_PLANE_SHA": "map_training_configuration.py",
    # Deployment-owned owner-selected profile.
    "OWNER_TRAINING_ADMISSION_ENABLED": "custom_training_plan.py",
    "OWNER_TRAINING_RUNTIME_IMAGE_ID": "custom_training_plan.py",
    "OWNER_TRAINING_HOURLY_MICROUSD": "custom_training_plan.py",
    "OWNER_TRAINING_STAGING_HOURLY_MICROUSD": "custom_training_plan.py",
    "OWNER_TRAINING_QUOTE_EXPIRES_AT": "custom_training_plan.py",
    "OWNER_TRAINING_MAX_RUNTIME_SECONDS": "custom_training_plan.py",
    "OWNER_TRAINING_MAX_COST_MICROUSD": "custom_training_plan.py",
    "OWNER_TRAINING_MONTHLY_MICROUSD": "custom_training_plan.py",
    # Adapter credential boundary. Kaggle is also projected to its isolated CLI.
    "PROVIDER_ADAPTER_KEY_ID": "provider_adapter_auth.py",
    "PROVIDER_ADAPTER_HMAC_KEY_B64": "provider_adapter_auth.py",
    # One read decides route availability; the second projects only the token
    # into the isolated Kaggle submission subprocess.
    "KAGGLE_API_TOKEN": ("provider_adapter.py", "provider_runtime/kaggle_backend.py"),
    "HF_ARTIFACT_WRITE_TOKEN": "provider_adapter.py",
    "HF_SPACE_READ_TOKEN": "provider_adapter.py",
    "RUNPOD_API_KEY": "provider_adapter.py",
    # Trusted run-scoped staging and sandbox input contracts.
    "GPU_CONTROL_REPOSITORY": "custom_training_stage_entrypoint.py",
    "GPU_CONTROL_COMMIT": ("custom_training_stage_entrypoint.py", "custom_sandbox_entrypoint.py"),
    "GPU_CONTROL_RUN_ID": ("custom_training_stage_entrypoint.py", "custom_sandbox_entrypoint.py"),
    "GPU_CONTROL_SOURCE_TOKEN": "custom_training_stage_entrypoint.py",
    "GPU_CONTROL_RUNTIME_SECONDS": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_PYTHON_VERSION": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_ENTRYPOINT": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_MANIFEST_SHA256": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_DEPENDENCIES_LOCK": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_LOCK_SHA256": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_GPU_PROFILE": "custom_sandbox_entrypoint.py",
    "GPU_CONTROL_WHEELHOUSE": "custom_sandbox_entrypoint.py",
    # Provider workload runtime inputs, separate from adapter configuration.
    "GPU_CONTROL_HF_ARTIFACT_REPO": "provider_runtime/workloads/orbitune-zero-gpu-eval/app.py",
    "HF_READ_TOKEN": "provider_runtime/workloads/orbitune-zero-gpu-eval/app.py",
    "GPU_CONTROL_OUTPUT_DIR": "provider_runtime/workloads/orbitune-kaggle-100/train.py",
    # Explicit inherited environment for the Kaggle CLI child process.
    "PATH": "provider_runtime/kaggle_backend.py",
    "TMPDIR": "provider_runtime/kaggle_backend.py",
    "LANG": "provider_runtime/kaggle_backend.py",
    "LC_ALL": "provider_runtime/kaggle_backend.py",
    "TZ": "provider_runtime/kaggle_backend.py",
    "SSL_CERT_FILE": "provider_runtime/kaggle_backend.py",
    "SSL_CERT_DIR": "provider_runtime/kaggle_backend.py",
    "REQUESTS_CA_BUNDLE": "provider_runtime/kaggle_backend.py",
    "HTTP_PROXY": "provider_runtime/kaggle_backend.py",
    "HTTPS_PROXY": "provider_runtime/kaggle_backend.py",
    "NO_PROXY": "provider_runtime/kaggle_backend.py",
    "http_proxy": "provider_runtime/kaggle_backend.py",
    "https_proxy": "provider_runtime/kaggle_backend.py",
    "no_proxy": "provider_runtime/kaggle_backend.py",
}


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
        setting: sorted(readers) if isinstance(readers, tuple) else [readers]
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
