"""Test support for modeling the artifact root on a dedicated filesystem."""

from pathlib import Path
from types import SimpleNamespace

from artifact_test_support import create_artifact_probe_directory


def stat_with_distinct_artifact_device(paths, original_stat):
    distinct_paths = {Path(path) for path in paths}

    def stat(path, *args, **kwargs):
        result = original_stat(path, *args, **kwargs)
        if path in distinct_paths:
            return SimpleNamespace(st_dev=2, st_mode=result.st_mode)
        return result

    return stat


def fake_dedicated_artifact_filesystem(monkeypatch, root):
    monkeypatch.setattr(
        Path,
        "stat",
        stat_with_distinct_artifact_device(
            (root, Path(root) / ".gpu-control-probes"),
            Path.stat,
        ),
    )
