import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "docs" / "STATUS.md"
PRODUCT_SOURCE_SHA = "355ea5b60ea1715f63663683883ca8c9a0c1a326"


def test_project_status_keeps_mutable_pull_request_state_on_github() -> None:
    raw = STATUS.read_text(encoding="utf-8")
    document = re.sub(r"\s+", " ", raw)
    section = raw.split("## Current source candidate", 1)[1].split("\n## ", 1)[0]
    section = re.sub(r"\s+", " ", section)

    assert "GitHub is authoritative for mutable PR, review, and check state" in document
    assert "authoritative for current head/base, open/draft/merge state, reviews, and checks" in section
    assert "The PR candidate is source-only and has not been deployed." in section
    assert "https://github.com/Unjuno/gpu-control/pull/81" in section
    assert "https://github.com/Unjuno/gpu-control/pull/72" in section

    # Only the stable product-code revision belongs here. PR heads, base SHAs,
    # and exact-head CI results change independently and belong on GitHub.
    assert re.findall(r"\b[0-9a-f]{40}\b", section) == [PRODUCT_SOURCE_SHA]
    assert not re.search(r"\b(?:\d+) applicable checks pass(?:ed)?\b", section)


def test_project_status_verification_links_live_pr_checks_without_snapshotting_them() -> None:
    document = STATUS.read_text(encoding="utf-8")
    section = document.split("## Verification", 1)[1].split("\n## ", 1)[0]

    assert "Current PR checks and review state" in section
    assert "does not copy their mutable results" in section
    assert "https://github.com/Unjuno/gpu-control/pull/81" in section
    assert "https://github.com/Unjuno/gpu-control/pull/72" in section
    assert not re.search(r"\b(?:[0-9a-f]{40}|\d{10,})\b", section)
