"""Shared fixtures for artifact filesystem ownership and write probes."""
from pathlib import Path


def create_artifact_probe_directory(root: Path, *, mode: int = 0o3770) -> Path:
    """Create the probe directory expected on artifact storage."""
    probe = root / ".gpu-control-probes"
    probe.mkdir(mode=mode)
    probe.chmod(mode)
    return probe
