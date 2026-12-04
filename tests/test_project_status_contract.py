import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "docs" / "STATUS.md"


def test_project_status_keeps_mutable_pull_request_state_on_github() -> None:
    raw = STATUS.read_text(encoding="utf-8")
    document = re.sub(r"\s+", " ", raw)
    raw_section = raw.split("## Current source candidate", 1)[1].split("\n## ", 1)[0]
    section = re.sub(r"\s+", " ", raw_section)
    lines = [line for line in raw_section.splitlines() if line.startswith("- **")]
    pr_line = next(line for line in lines if line.startswith("- **PR stack:**"))
    product_source_line = next(line for line in lines if line.startswith("- **Product source:**"))

    assert "GitHub is authoritative for mutable PR, review, and check state" in document
    assert "Follow GitHub for the live head, PR relationship, review, and checks." in section
    assert "The candidate is source-only and has not been deployed." in section
    assert "https://github.com/Unjuno/gpu-control/pull/74" in section
    assert "https://github.com/Unjuno/gpu-control/pull/84" in section
    assert "https://github.com/Unjuno/gpu-control/pull/87" in section

    # The stable product-code revision belongs here; PR heads and base SHAs
    # change independently and belong on GitHub.
    assert len(re.findall(r"\b[0-9a-f]{40}\b", product_source_line)) == 1
    assert not re.search(r"\b[0-9a-f]{40}\b", pr_line)
    candidate_shas = re.findall(r"\b[0-9a-f]{40}\b", raw_section)
    assert candidate_shas == re.findall(r"\b[0-9a-f]{40}\b", product_source_line), (
        "Mutable PR head revisions belong on GitHub; only the stable product-code SHA belongs in Project Status"
    )
    assert not re.search(r"\b(?:\d+) applicable checks pass(?:ed)?\b", section)


def test_project_status_verification_links_live_pr_checks_without_snapshotting_them() -> None:
    document = STATUS.read_text(encoding="utf-8")
    section = document.split("## Verification", 1)[1].split("\n## ", 1)[0]

    assert "Current consolidated PR checks and review state" in section
    assert "GitHub is authoritative" in section
    assert "https://github.com/Unjuno/gpu-control/pull/74" in section
    assert "https://github.com/Unjuno/gpu-control/pull/84" in section
    assert "https://github.com/Unjuno/gpu-control/pull/87" in section
    assert not re.search(r"\b(?:[0-9a-f]{40}|\d{10,})\b", section)


def test_user_docs_delegate_mutable_pull_request_state_to_github() -> None:
    raw_section = STATUS.read_text(encoding="utf-8").split("## Current source candidate", 1)[1].split("\n## ", 1)[0]
    assert "stacked on" not in raw_section
    assert "Draft" not in raw_section
    assert "open/draft/merge state" not in raw_section

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    setup = (ROOT / "docs" / "CHATGPT_SETUP.md").read_text(encoding="utf-8")
    assert "It is a Draft" not in readme
    assert "is a Draft" not in setup
    assert "GitHub is authoritative for the live PR relationship, review, and CI." in readme
    assert "GitHub merge state" in setup


def test_readme_points_to_the_consolidated_candidate_from_project_status() -> None:
    status_section = STATUS.read_text(encoding="utf-8").split(
        "## Current source candidate", 1
    )[1].split("\n## ", 1)[0]
    pr_line = next(
        line for line in status_section.splitlines()
        if line.startswith("- **PR stack:**")
    )
    candidate = re.search(
        r"consolidates the latest stack into \[(#\d+)\]"
        r"\((https://github\.com/Unjuno/gpu-control/pull/\d+)\)",
        pr_line,
    )
    assert candidate is not None, "Project Status must identify the consolidated main-based PR"

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert f"the main-based PR [{candidate.group(1)}]({candidate.group(2)})" in readme


def test_worker_graph_snapshot_points_at_current_product_source() -> None:
    status = STATUS.read_text(encoding="utf-8")
    product_source_line = next(line for line in status.splitlines() if line.startswith("- **Product source:**"))
    source_sha = re.search(r"\b[0-9a-f]{40}\b", product_source_line).group(0)
    repository_map = (ROOT / "docs" / "architecture" / "repository-map.md").read_text(encoding="utf-8")
    assert f"product-code source `{source_sha[:8]}`" in repository_map
