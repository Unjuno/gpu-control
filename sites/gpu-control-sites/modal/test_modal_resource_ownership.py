"""Guard ownership of Modal apps, persistent resources, and secret attachments."""
import ast
from pathlib import Path

from test_configuration_support import dotted_name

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


def test_modal_app_and_persistent_resource_declarations_stay_in_owned_modules():
    observed = {constructor: set() for constructor in RESOURCE_DECLARATION_OWNERS}
    for path in MODAL_ROOT.rglob("*.py"):
        if path.name.startswith("test_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            constructor = dotted_name(node.func)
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
            observed[target.id] = (dotted_name(value.func), dotted_name(value.args[0]))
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
                if not isinstance(decorator, ast.Call) or dotted_name(decorator.func) != "app.function":
                    continue
                secrets_argument = next(
                    (keyword.value for keyword in decorator.keywords if keyword.arg == "secrets"),
                    None,
                )
                if secrets_argument is None:
                    continue
                assert isinstance(secrets_argument, (ast.List, ast.Tuple))
                key = (source.relative_to(MODAL_ROOT).as_posix(), node.name)
                observed[key] = tuple(dotted_name(item) for item in secrets_argument.elts)
    assert observed == expected


