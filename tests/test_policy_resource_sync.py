import ast
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "sync_policy_resources.py"
SPEC = importlib.util.spec_from_file_location("sync_policy_resources", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
POLICY_SYNC = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(POLICY_SYNC)


def test_packaged_policy_resources_are_generated_and_current() -> None:
    assert POLICY_SYNC.stale_resources(ROOT) == ()


def test_policy_sync_copies_from_the_declared_authority(tmp_path: Path) -> None:
    for source, destination in POLICY_SYNC.POLICY_RESOURCES:
        source_path = tmp_path / source
        destination_path = tmp_path / destination
        source_path.parent.mkdir(parents=True, exist_ok=True)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        source_path.write_bytes(f"canonical:{source}\n".encode())
        destination_path.write_bytes(b"stale\n")

    assert POLICY_SYNC.stale_resources(tmp_path) == tuple(
        destination for _, destination in POLICY_SYNC.POLICY_RESOURCES
    )
    POLICY_SYNC.sync_resources(tmp_path)
    assert POLICY_SYNC.stale_resources(tmp_path) == ()


def test_packaged_policy_domains_use_one_bounded_yaml_parser() -> None:
    owners = ("policy.py", "results.py", "paid_authorization.py")
    for filename in owners:
        path = ROOT / "src" / "gpu_control" / filename
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports_shared_parser = any(
            isinstance(node, ast.ImportFrom)
            and node.module == "yaml_policy"
            and any(alias.name == "load_yaml_policy_mapping" for alias in node.names)
            for node in ast.walk(tree)
        )
        local_yaml_parsers = [
            node for node in ast.walk(tree)
            if (
                isinstance(node, ast.Import)
                and any(alias.name == "yaml" for alias in node.names)
            ) or (
                isinstance(node, ast.ImportFrom)
                and node.module == "yaml"
            )
        ]
        assert imports_shared_parser, f"{filename} must use the shared bounded YAML policy parser"
        assert not local_yaml_parsers, f"{filename} must not create a parallel YAML parser"
