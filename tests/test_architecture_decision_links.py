import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARCHITECTURE_DOCS = ROOT / "docs" / "architecture"
DECISIONS = ARCHITECTURE_DOCS / "decisions"
DECISION_FILENAME = re.compile(r"^(\d{4})-[a-z0-9-]+\.md$")
DECISION_REFERENCE = re.compile(r"\bADR\s+(\d{4})\b")


def test_architecture_decision_records_have_unique_numbers_and_matching_titles() -> None:
    paths = sorted(DECISIONS.glob("*.md"))
    assert paths, "Architecture decision records must exist"

    number_to_path: dict[str, Path] = {}
    for path in paths:
        match = DECISION_FILENAME.fullmatch(path.name)
        assert match, f"Decision record filename must start with its four-digit number: {path}"
        number = match.group(1)
        assert number not in number_to_path, (
            f"Decision number {number} is duplicated by {number_to_path[number]} and {path}"
        )
        number_to_path[number] = path
        first_line = path.read_text(encoding="utf-8").splitlines()[0]
        recognized_title = (
            first_line.startswith(f"# ADR {number}:")
            or first_line.startswith(f"# {number}. ")
        )
        assert recognized_title, (
            f"Decision title must match its filename number: {path}"
        )


def test_architecture_decision_references_resolve_to_existing_records() -> None:
    decision_numbers = {
        match.group(1)
        for path in DECISIONS.glob("*.md")
        if (match := DECISION_FILENAME.fullmatch(path.name))
    }
    unresolved: list[str] = []
    for path in sorted(ARCHITECTURE_DOCS.rglob("*.md")):
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in DECISION_REFERENCE.finditer(line):
                if match.group(1) not in decision_numbers:
                    unresolved.append(
                        f"{path.relative_to(ROOT)}:{line_number}: ADR {match.group(1)}"
                    )

    assert not unresolved, "Unresolved architecture decision references:\n" + "\n".join(unresolved)
