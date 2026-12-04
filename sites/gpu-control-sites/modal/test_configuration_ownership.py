"""Guard ownership of statically named Modal runtime environment reads."""
import ast
from pathlib import Path

from custom_training_plan import owner_training_adapter_environment
from map_training_configuration import map_training_adapter_environment


MODAL_ROOT = Path(__file__).parent
RESOURCE_DECLARATION_OWNERS = {
    "modal.App": {
        "app.py", "gpu_canary.py", "map_training_app.py", "provider_adapter.py",
    },
    "modal.Volume.from_name": {
        "map_training_app.py", "provider_adapter.py",
    },
    "modal.Dict.from_name": {"provider_adapter.py"},
    "modal.Secret.from_name": {"provider_adapter.py"},
}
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


def _environment_reads(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    environ_names = {"environ"}
    getenv_names = set()
    os_names = {"os"}
    assignments = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
    ]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            os_names.update(
                alias.asname or alias.name for alias in node.names if alias.name == "os"
            )
        if isinstance(node, ast.ImportFrom) and node.module == "os":
            for alias in node.names:
                local_name = alias.asname or alias.name
                if alias.name == "getenv":
                    getenv_names.add(local_name)
                elif alias.name == "environ":
                    environ_names.add(local_name)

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

    def string_collection(value):
        if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and
                value.func.id in {"set", "frozenset"} and len(value.args) == 1):
            value = value.args[0]
        if isinstance(value, (ast.Set, ast.Tuple, ast.List)):
            return {
                item.value for item in value.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            }
        return set()

    constant_collections = {}
    for assignment in assignments:
        values = string_collection(assignment.value)
        if values:
            for target in targets(assignment):
                for name in names(target):
                    constant_collections[name] = values

    changed = True
    while changed:
        changed = False
        for node in assignments:
            value = node.value
            new_environ_names = set()
            if (isinstance(value, ast.Attribute) and value.attr == "environ" and
                    isinstance(value.value, ast.Name) and value.value.id in os_names):
                new_environ_names = set().union(*(names(target) for target in targets(node)))
            elif isinstance(value, ast.Name) and value.id in environ_names:
                new_environ_names = set().union(*(names(target) for target in targets(node)))
            new_getenv_names = set()
            if (isinstance(value, ast.Attribute) and value.attr == "getenv" and
                    isinstance(value.value, ast.Name) and value.value.id in os_names):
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
                isinstance(node.func.value, ast.Name) and node.func.value.id in os_names
            ) or (
                isinstance(node.func, ast.Attribute) and node.func.attr in {"get", "pop", "setdefault"} and
                ((isinstance(target, ast.Name) and target.id in environ_names) or
                 (isinstance(target, ast.Attribute) and target.attr == "environ" and
                  isinstance(target.value, ast.Name) and target.value.id in os_names))
            )
            if reads_environment and isinstance(node.args[0].value, str):
                reads.add(node.args[0].value)
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == "integer" and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and node.args[0].value.startswith("OWNER_TRAINING_")):
            reads.add(node.args[0].value)
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                value = node.value
                if isinstance(value, ast.Name) and value.id in environ_names:
                    reads.add(node.slice.value)
                elif (isinstance(value, ast.Attribute) and value.attr == "environ"
                      and isinstance(value.value, ast.Name) and value.value.id in os_names):
                    reads.add(node.slice.value)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.In):
            left = node.left
            right = node.comparators[0]
            right_is_environment = (
                isinstance(right, ast.Name) and right.id in environ_names
            ) or (
                isinstance(right, ast.Attribute) and right.attr == "environ" and
                isinstance(right.value, ast.Name) and right.value.id in os_names
            )
            if isinstance(left, ast.Constant) and isinstance(left.value, str) and right_is_environment:
                reads.add(left.value)
        if isinstance(node, ast.DictComp) and len(node.generators) == 1:
            generator = node.generators[0]
            if not (isinstance(generator.target, (ast.Tuple, ast.List)) and
                    len(generator.target.elts) == 2 and
                    isinstance(generator.target.elts[0], ast.Name)):
                continue
            key_name = generator.target.elts[0].id
            source = generator.iter
            reads_environment_items = (
                isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and
                source.func.attr == "items" and not source.args and
                isinstance(source.func.value, ast.Attribute) and
                source.func.value.attr == "environ" and
                isinstance(source.func.value.value, ast.Name) and
                source.func.value.value.id in os_names
            ) or (
                isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and
                source.func.attr == "items" and not source.args and
                isinstance(source.func.value, ast.Name) and source.func.value.id in environ_names
            )
            if not reads_environment_items:
                continue
            for condition in generator.ifs:
                if (isinstance(condition, ast.Compare) and len(condition.ops) == 1 and
                        isinstance(condition.ops[0], ast.In) and
                        isinstance(condition.left, ast.Name) and condition.left.id == key_name and
                        len(condition.comparators) == 1 and
                        isinstance(condition.comparators[0], ast.Name)):
                    reads.update(constant_collections.get(condition.comparators[0].id, ()))
    return reads


def test_all_statically_named_environment_reads_have_declared_owners():
    runtime_modules = sorted(
        path for path in MODAL_ROOT.rglob("*.py")
        if not path.name.startswith("test_")
    )
    observed = {setting: [] for setting in SETTING_OWNERS}
    for path in runtime_modules:
        for setting in _environment_reads(path):
            observed[setting].append(path.relative_to(MODAL_ROOT).as_posix())
    for readers in observed.values():
        readers.sort()
    expected = {
        setting: sorted(readers) if isinstance(readers, tuple) else [readers]
        for setting, readers in SETTING_OWNERS.items()
    }
    assert observed == expected


def _process_environment_aliases(tree):
    os_names = {"os"}
    environment_names = set()
    assignments = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.Assign, ast.AnnAssign))
    ]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            os_names.update(
                alias.asname or alias.name
                for alias in node.names if alias.name == "os"
            )
        elif isinstance(node, ast.ImportFrom) and node.module == "os":
            environment_names.update(
                alias.asname or alias.name
                for alias in node.names if alias.name == "environ"
            )

    def targets(node):
        if isinstance(node, ast.Assign):
            return node.targets
        return [node.target] if isinstance(node, ast.AnnAssign) else []

    def target_names(target):
        if isinstance(target, ast.Name):
            return {target.id}
        if isinstance(target, (ast.Tuple, ast.List)):
            return set().union(*(target_names(item) for item in target.elts))
        return set()

    changed = True
    while changed:
        changed = False
        for node in assignments:
            value = node.value
            is_process_environment = (
                isinstance(value, ast.Attribute) and value.attr == "environ" and
                isinstance(value.value, ast.Name) and value.value.id in os_names
            ) or (
                isinstance(value, ast.Name) and value.id in environment_names
            )
            if not is_process_environment:
                continue
            new_names = set().union(*(target_names(target) for target in targets(node)))
            if not new_names <= environment_names:
                environment_names.update(new_names)
                changed = True
    return os_names, environment_names


def _process_environment_handoffs(tree):
    os_names, environment_names = _process_environment_aliases(tree)
    handoffs = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for argument in [*node.args, *(keyword.value for keyword in node.keywords)]:
            is_process_environment = (
                isinstance(argument, ast.Attribute) and argument.attr == "environ" and
                isinstance(argument.value, ast.Name) and argument.value.id in os_names
            ) or (
                isinstance(argument, ast.Name) and argument.id in environment_names
            )
            if is_process_environment:
                handoffs.append(_dotted_name(node.func))
                break
    return handoffs


def test_process_environment_is_handed_only_to_declared_domain_parsers():
    observed = {name: set() for name in PROCESS_ENVIRONMENT_HANDOFF_OWNERS}
    unexpected = []
    for path in MODAL_ROOT.rglob("*.py"):
        if path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        relative = path.relative_to(MODAL_ROOT).as_posix()
        for function in _process_environment_handoffs(tree):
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
        assert _process_environment_handoffs(ast.parse(source)) == ["consume"]


def _dotted_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else None
    return None


def test_modal_app_and_persistent_resource_declarations_stay_in_owned_modules():
    observed = {constructor: set() for constructor in RESOURCE_DECLARATION_OWNERS}
    for path in MODAL_ROOT.rglob("*.py"):
        if path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            constructor = _dotted_name(node.func)
            if constructor == "modal.Volume.from_name" and not any(
                keyword.arg == "create_if_missing" for keyword in node.keywords
            ):
                continue
            if constructor in observed:
                observed[constructor].add(path.relative_to(MODAL_ROOT).as_posix())
    assert observed == RESOURCE_DECLARATION_OWNERS


def test_owner_training_modal_resource_names_have_one_runtime_owner():
    identity_file = MODAL_ROOT / "modal_resource_identity.py"
    expected_names = {
        "gpu-control-provider-adapter/owner_training",
        "gpu-control-provider-adapter-data",
        "gpu-control-owner-training-source",
        "gpu-control-owner-training-checkpoints",
        "gpu-control-provider-adapter-nonces",
        "gpu-control-provider-adapter-submissions",
        "gpu-control-worker",
        "gpu-control-provider-adapter-auth",
    }
    identity_tree = ast.parse(identity_file.read_text(encoding="utf-8"))
    owned_names = {
        node.value for node in ast.walk(identity_tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    assert expected_names <= owned_names

    duplicated_names = {}
    for path in MODAL_ROOT.rglob("*.py"):
        if path == identity_file or path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        duplicates = {
            node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and node.value in expected_names
        }
        if duplicates:
            duplicated_names[path.relative_to(MODAL_ROOT).as_posix()] = duplicates
    assert duplicated_names == {}


def test_provider_adapter_resources_use_their_canonical_identity_constants():
    expected = {
        "app": ("modal.App", "APP_NAME"),
        "data_volume": ("modal.Volume.from_name", "PROVIDER_ADAPTER_DATA_VOLUME_NAME"),
        "custom_source_volume": ("modal.Volume.from_name", "OWNER_TRAINING_SOURCE_VOLUME_NAME"),
        "custom_checkpoint_volume": ("modal.Volume.from_name", "OWNER_TRAINING_CHECKPOINT_VOLUME_NAME"),
        "nonce_store": ("modal.Dict.from_name", "PROVIDER_ADAPTER_NONCE_STORE_NAME"),
        "submission_store": ("modal.Dict.from_name", "PROVIDER_ADAPTER_SUBMISSION_STORE_NAME"),
        "provider_secret": ("modal.Secret.from_name", "PROVIDER_WORKER_SECRET_NAME"),
        "adapter_auth_secret": ("modal.Secret.from_name", "PROVIDER_ADAPTER_AUTH_SECRET_NAME"),
    }
    source = MODAL_ROOT / "provider_adapter.py"
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    observed = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        value = node.value
        if not isinstance(target, ast.Name) or not isinstance(value, ast.Call):
            continue
        if value.args:
            observed[target.id] = (_dotted_name(value.func), _dotted_name(value.args[0]))
    assert {name: observed.get(name) for name in expected} == expected


def test_modal_secrets_are_attached_only_to_the_two_adapter_functions():
    expected = {
        ("provider_adapter.py", "provider_submit_worker"): ("provider_secret", "adapter_auth_secret"),
        ("provider_adapter.py", "provider_adapter_api"): ("provider_secret", "adapter_auth_secret"),
    }
    observed = {}
    for source in MODAL_ROOT.rglob("*.py"):
        if source.name.startswith("test_"):
            continue
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or _dotted_name(decorator.func) != "app.function":
                    continue
                secrets_argument = next(
                    (keyword.value for keyword in decorator.keywords if keyword.arg == "secrets"),
                    None,
                )
                if secrets_argument is None:
                    continue
                assert isinstance(secrets_argument, (ast.List, ast.Tuple))
                key = (source.relative_to(MODAL_ROOT).as_posix(), node.name)
                observed[key] = tuple(_dotted_name(item) for item in secrets_argument.elts)
    assert observed == expected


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

    assert _environment_reads(source) == {
        "UNREGISTERED_RUNTIME_SETTING", "UNREGISTERED_MEMBERSHIP_SETTING", "MAP_IMAGE_SOURCE_SHA",
        "TMPDIR", "PATH",
        "KAGGLE_API_TOKEN", "HF_READ_TOKEN", "HF_SPACE_READ_TOKEN", "RUNPOD_API_KEY",
        "PROVIDER_ADAPTER_KEY_ID",
    }
