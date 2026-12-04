import re
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BACKLOG = ROOT / "docs" / "architecture" / "refactoring-backlog.md"
TASK_HEADING = re.compile(r"^(?:- \*\*|### )(A\d+) —")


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
