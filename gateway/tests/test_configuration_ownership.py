"""Guard the legacy Gateway configuration owner and workload source snapshot."""
import ast
import json
from pathlib import Path

from gpu_gateway.workload_registry import load_workloads, workload_registry_source


GATEWAY_ROOT = Path(__file__).parents[1] / "gpu_gateway"
REGISTRY_SETTINGS = {"GATEWAY_WORKLOADS_JSON", "GATEWAY_WORKLOADS_FILE"}
LOCAL_CPU_POLICY_PATH = "GATEWAY_LOCAL_CPU_POLICY_FILE"


def _settings_environment_names():
    path = GATEWAY_ROOT / "config.py"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    settings = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Settings")
    factory = next(node for node in settings.body if isinstance(node, ast.FunctionDef) and node.name == "from_env")
    return {
        node.args[0].value for node in ast.walk(factory)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
        node.func.attr == "get" and isinstance(node.func.value, ast.Name) and
        node.func.value.id == "e" and node.args and isinstance(node.args[0], ast.Constant) and
        isinstance(node.args[0].value, str)
    }


def _is_os_environ(node):
    return (isinstance(node, ast.Attribute) and node.attr == "environ" and
            isinstance(node.value, ast.Name) and node.value.id == "os")


def _is_environment_binding(node):
    if _is_os_environ(node):
        return True
    return (isinstance(node, ast.IfExp) and
            (_is_environment_binding(node.body) or _is_environment_binding(node.orelse)))


def _environment_aliases(tree):
    aliases = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_environment_binding(node.value):
            aliases.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif (isinstance(node, ast.AnnAssign) and isinstance(node.value, ast.AST) and
              _is_environment_binding(node.value) and
              isinstance(node.target, ast.Name)):
            aliases.add(node.target.id)
    return aliases


def _environment_reads(path, names):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    aliases = _environment_aliases(tree)
    reads = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
            setting = node.args[0].value
            if setting in names and (
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "get" and
                     ((isinstance(node.func.value, ast.Name) and node.func.value.id in aliases) or
                      _is_os_environ(node.func.value))) or
                    (isinstance(node.func, ast.Attribute) and node.func.attr == "getenv" and
                     isinstance(node.func.value, ast.Name) and node.func.value.id == "os")):
                reads.add(setting)
        if (isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and
                node.slice.value in names and
                ((isinstance(node.value, ast.Name) and node.value.id in aliases) or
                 _is_os_environ(node.value))):
            reads.add(node.slice.value)
    return reads


def test_settings_environment_is_owned_by_the_settings_factory():
    names = _settings_environment_names()
    assert names
    observed = {setting: [] for setting in names}
    for path in GATEWAY_ROOT.rglob("*.py"):
        for setting in _environment_reads(path, names):
            observed[setting].append(path.name)
    assert observed == {setting: ["config.py"] for setting in names}


def test_environment_read_scanner_covers_common_python_access_forms(tmp_path):
    module = tmp_path / "settings_reader.py"
    module.write_text(
        "import os\n"
        "env = os.environ\n"
        "os.getenv('DIRECT_GETENV')\n"
        "env.get('ALIASED_GET')\n"
        "os.environ.get('DIRECT_GET')\n"
        "os.environ['DIRECT_SUBSCRIPT']\n",
        encoding="utf-8",
    )
    expected = {"DIRECT_GETENV", "ALIASED_GET", "DIRECT_GET", "DIRECT_SUBSCRIPT"}
    assert _environment_reads(module, expected) == expected


def test_workload_registry_environment_is_read_only_by_registry_owner():
    observed = {setting: [] for setting in REGISTRY_SETTINGS}
    for path in GATEWAY_ROOT.rglob("*.py"):
        for setting in _environment_reads(path, REGISTRY_SETTINGS):
            observed[setting].append(path.name)
    assert observed == {setting: ["workload_registry.py"] for setting in REGISTRY_SETTINGS}


def test_provider_observation_persistence_has_one_repository_owner():
    store_path = GATEWAY_ROOT / "store.py"
    observation_path = GATEWAY_ROOT / "provider_observation_store.py"
    store_tree = ast.parse(store_path.read_text(encoding="utf-8"))
    observation_tree = ast.parse(observation_path.read_text(encoding="utf-8"))
    store = next(node for node in store_tree.body
                 if isinstance(node, ast.ClassDef) and node.name == "Store")
    observation_store = next(node for node in observation_tree.body
                              if isinstance(node, ast.ClassDef) and
                              node.name == "ProviderObservationStore")
    assert not {node.name for node in store.body if isinstance(node, ast.FunctionDef)} & {
        "write_provider_observation", "read_provider_observation",
        "read_verified_provider_observation",
    }
    assert {node.name for node in observation_store.body
            if isinstance(node, ast.FunctionDef)} >= {"write", "read", "read_verified"}
    assert "provider_observations" in store_path.read_text(encoding="utf-8")


def test_provider_challenge_validation_has_one_domain_owner():
    store_path = GATEWAY_ROOT / "store.py"
    challenge_path = GATEWAY_ROOT / "provider_account_challenge.py"
    store_tree = ast.parse(store_path.read_text(encoding="utf-8"))
    challenge_tree = ast.parse(challenge_path.read_text(encoding="utf-8"))
    store = next(node for node in store_tree.body
                 if isinstance(node, ast.ClassDef) and node.name == "Store")
    assert not {node.name for node in store.body if isinstance(node, ast.FunctionDef)} & {
        "_canonical_provider_challenge", "_provider_challenge_digest",
    }
    assert [node.name for node in challenge_tree.body
            if isinstance(node, ast.FunctionDef)] == ["canonical_provider_account_challenge"]


def test_local_cpu_policy_path_is_owned_by_admission():
    observed = []
    for path in GATEWAY_ROOT.rglob("*.py"):
        if LOCAL_CPU_POLICY_PATH in _environment_reads(path, {LOCAL_CPU_POLICY_PATH}):
            observed.append(path.name)
    assert observed == ["admission.py"]


def test_trusted_ed25519_keyrings_share_one_parser_without_moving_domain_grammars():
    config_path = GATEWAY_ROOT / "config.py"
    keyring_path = GATEWAY_ROOT / "trusted_ed25519_keyring.py"
    config_tree = ast.parse(config_path.read_text(encoding="utf-8"))
    settings = next(node for node in config_tree.body
                    if isinstance(node, ast.ClassDef) and node.name == "Settings")
    fields = {
        "provider_evidence_trusted_keys": ("provider_evidence_public_keys_json", "provider evidence"),
        "candidate_receipt_trusted_keys": ("candidate_receipt_public_keys_json", "candidate receipt"),
        "paid_authorization_trusted_keys": ("paid_authorization_public_keys_json", "paid authorization"),
        "credit_authorization_trusted_keys": ("credit_authorization_public_keys_json", "credit authorization"),
    }
    properties = {node.name: node for node in settings.body
                  if isinstance(node, ast.FunctionDef) and node.name in fields}
    assert set(properties) == set(fields)
    for name, (json_field, domain) in fields.items():
        calls = [node for node in ast.walk(properties[name])
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and
                 node.func.id == "load_trusted_ed25519_keyring"]
        assert len(calls) == 1
        call = calls[0]
        assert isinstance(call.args[0], ast.Attribute) and call.args[0].attr == json_field
        keywords = {node.arg: node.value for node in call.keywords}
        assert isinstance(keywords["domain"], ast.Constant) and keywords["domain"].value == domain
        assert "key_id_pattern" in keywords
        assert not any(isinstance(node, ast.Call) and (
            (isinstance(node.func, ast.Name) and node.func.id == "loads") or
            (isinstance(node.func, ast.Attribute) and node.func.attr == "load_pem_public_key")
        ) for node in ast.walk(properties[name]))

    keyring_tree = ast.parse(keyring_path.read_text(encoding="utf-8"))
    assert sum(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
               node.func.attr == "load_pem_public_key"
               for node in ast.walk(keyring_tree)) == 1


def test_ed25519_private_key_pem_loading_has_one_owner():
    owner_path = GATEWAY_ROOT / "ed25519_private_key.py"
    readers = []
    for path in GATEWAY_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        calls = [node for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and
                 node.func.attr == "load_pem_private_key"]
        if calls:
            readers.append((path, len(calls)))
    assert readers == [(owner_path, 1)]


def test_registry_source_snapshot_preserves_inline_precedence_and_legacy_default(tmp_path):
    inline = json.dumps({"inline": {"provider": "demo"}})
    source = workload_registry_source({
        "GATEWAY_WORKLOADS_JSON": inline,
        "GATEWAY_WORKLOADS_FILE": str(tmp_path / "missing.json"),
    })
    assert source.configured is True
    assert set(load_workloads(source)) == {"inline"}

    unconfigured = workload_registry_source({})
    assert unconfigured.configured is False
    assert set(load_workloads(unconfigured)) == {"demo"}


def test_registry_source_snapshot_loads_operator_file(tmp_path):
    registry_file = tmp_path / "workloads.json"
    registry_file.write_text(json.dumps({"from-file": {"provider": "demo"}}), encoding="utf-8")
    source = workload_registry_source({"GATEWAY_WORKLOADS_FILE": str(registry_file)})
    assert source.configured is True
    assert set(load_workloads(source)) == {"from-file"}
