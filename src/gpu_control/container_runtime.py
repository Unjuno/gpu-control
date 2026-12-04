"""Canonical Docker isolation options shared by repository-owned CPU lanes."""


def container_hardening_args() -> list[str]:
    """Return the immutable baseline flags for credential-free CPU containers."""
    return [
        "--network", "none",
        "--read-only",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", "10001:10001",
        "--pids-limit", "32",
        "--memory", "256m",
        "--cpus", "1",
    ]
