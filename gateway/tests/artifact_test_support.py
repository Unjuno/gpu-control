"""Shared fixtures for artifact filesystem ownership and write probes."""
from pathlib import Path
from types import SimpleNamespace


def create_artifact_probe_directory(root: Path, *, mode: int = 0o3770) -> Path:
    """Create the probe directory expected on artifact storage."""
    probe = root / ".gpu-control-probes"
    probe.mkdir(mode=mode)
    probe.chmod(mode)
    return probe


def fake_dedicated_filesystem(monkeypatch, root: Path) -> None:
    """Model an artifact mount separate from its parent for readiness tests."""
    original_stat = Path.stat

    def stat_with_separate_device(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path in {root, root / ".gpu-control-probes"}:
            return SimpleNamespace(st_dev=2, st_mode=result.st_mode)
        return result

    monkeypatch.setattr("gpu_gateway.artifacts.Path.stat", stat_with_separate_device)
