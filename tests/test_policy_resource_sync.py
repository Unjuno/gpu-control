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
