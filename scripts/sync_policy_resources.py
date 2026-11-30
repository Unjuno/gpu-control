"""Generate the installable policy resources from normative repository policies."""
from __future__ import annotations

import argparse
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POLICY_RESOURCES = (
    ("policies/gpu-policy.yaml", "src/gpu_control/default_policy.yaml"),
    ("policies/result-policy.yaml", "src/gpu_control/default_result_policy.yaml"),
    (
        "policies/paid-execution-policy.yaml",
        "src/gpu_control/default_paid_execution_policy.yaml",
    ),
)


def stale_resources(root: Path = ROOT) -> tuple[str, ...]:
    """Return generated package resources that differ from their authority."""
    stale = []
    for source, destination in POLICY_RESOURCES:
        source_path = root / source
        destination_path = root / destination
        if not source_path.is_file():
            raise FileNotFoundError(f"Normative policy is missing: {source}")
        if (
            not destination_path.is_file()
            or source_path.read_bytes() != destination_path.read_bytes()
        ):
            stale.append(destination)
    return tuple(stale)


def sync_resources(root: Path = ROOT) -> None:
    """Copy each normative policy to its installable package resource."""
    for source, destination in POLICY_RESOURCES:
        (root / destination).write_bytes((root / source).read_bytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="fail if a packaged policy copy is stale; do not write files",
    )
    args = parser.parse_args(argv)

    if args.check:
        stale = stale_resources()
        if stale:
            print("Stale packaged policy resources:")
            for path in stale:
                print(f"  {path}")
            print("Run: python scripts/sync_policy_resources.py")
            return 1
        print("Packaged policy resources match their normative sources.")
        return 0

    sync_resources()
    print("Synchronized packaged policy resources from policies/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
