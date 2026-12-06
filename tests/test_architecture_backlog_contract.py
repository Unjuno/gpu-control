import re
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKLOG = ROOT / "docs" / "architecture" / "refactoring-backlog.md"
TASK_ARCHIVE = (
    ROOT
    / "docs"
    / "architecture"
    / "archive"
    / "refactoring-task-briefs.md"
)
TASK_HEADING = re.compile(r"^(?:- \*\*|### )(A\d+)(?: —|\.)")


def test_architecture_backlog_task_ids_are_unique() -> None:
    task_lines: dict[str, list[int]] = defaultdict(list)
    for line_number, line in enumerate(
        BACKLOG.read_text(encoding="utf-8").splitlines(), start=1
    ):
        match = TASK_HEADING.match(line)
        if match:
            task_lines[match.group(1)].append(line_number)

    duplicates = {
        task_id: lines for task_id, lines in task_lines.items() if len(lines) > 1
    }
    assert not duplicates, (
        "Architecture backlog task IDs must identify one task each: "
        + "; ".join(
            f"{task_id} at lines {', '.join(map(str, lines))}"
            for task_id, lines in sorted(duplicates.items())
        )
    )


def test_completed_task_briefs_live_outside_the_active_backlog() -> None:
    backlog = BACKLOG.read_text(encoding="utf-8")
    archive = TASK_ARCHIVE.read_text(encoding="utf-8")
    architecture_index = (ROOT / "docs" / "architecture" / "README.md").read_text(
        encoding="utf-8"
    )

    assert "## Active architecture cleanup" not in backlog
    assert "## Active follow-ups" in backlog
    assert "**A324 —" in backlog and "**A326 —" in backlog
    assert "Historical task briefs" in architecture_index
    normalized_archive = " ".join(archive.split())
    assert "not as current work or current runtime state" in normalized_archive

    archive_ids = [
        match.group(1)
        for line in archive.splitlines()
        if (match := TASK_HEADING.match(line))
    ]
    assert len(archive_ids) == len(set(archive_ids)), (
        "Historical task briefs must keep one archived definition per task ID"
    )


def test_early_specs_and_plans_defer_to_current_architecture_authorities() -> None:
    architecture_index = (ROOT / "docs" / "architecture" / "README.md").read_text(
        encoding="utf-8"
    )
    assert "## Authority order" in architecture_index
    assert "policies/repository-state.yaml" in architecture_index
    assert "Project status" in architecture_index
    assert "Architecture backlog" in architecture_index

    historical_inputs = (
        ROOT / "docs" / "specs" / "chatgpt-native-experiment-control-plane.md",
        ROOT / "docs" / "superpowers" / "plans" / "2026-10-28-gpu-control-first-vertical.md",
        ROOT / "docs" / "superpowers" / "plans" / "2026-10-28-gpu-control-roadmap.md",
        ROOT / "docs" / "superpowers" / "plans" / "2026-10-28-gpu-control-luna-handoff.md",
        ROOT / "docs" / "superpowers" / "plans" / "2026-10-28-gpu-control-worktree-slices.md",
    )
    for path in historical_inputs:
        content = path.read_text(encoding="utf-8")
        assert "architecture/refactoring-backlog.md" in content, path.name
        assert "Project status" in content, path.name
