"""Test support for modeling the artifact root on a dedicated filesystem."""

from pathlib import Path
from types import SimpleNamespace


def stat_with_separate_artifact_device(root, original_stat):
    artifact_root = Path(root)
    probe_directory = artifact_root / ".gpu-control-probes"

    def stat(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path in {artifact_root, probe_directory}:
            return SimpleNamespace(st_dev=2, st_mode=result.st_mode)
        return result

    return stat


def fake_dedicated_artifact_filesystem(monkeypatch, root):
    monkeypatch.setattr(
        Path,
        "stat",
        stat_with_separate_artifact_device(root, Path.stat),
    )


def create_artifact_probe_directory(root):
    probe = Path(root) / ".gpu-control-probes"
    probe.mkdir(mode=0o3770)
    probe.chmod(0o3770)
    return probe
