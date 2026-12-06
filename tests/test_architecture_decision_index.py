"""Keep recent architecture decisions discoverable from the architecture index."""

from pathlib import Path
import re


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DECISIONS = REPOSITORY_ROOT / "docs" / "architecture" / "decisions"
INDEX = REPOSITORY_ROOT / "docs" / "architecture" / "README.md"


def test_architecture_index_links_the_twelve_most_recent_decisions() -> None:
    recent = sorted(DECISIONS.glob("[0-9][0-9][0-9][0-9]-*.md"), reverse=True)[:12]
    indexed = set(re.findall(r"\]\((decisions/[0-9][0-9][0-9][0-9]-[^)]+\.md)\)",
                             INDEX.read_text(encoding="utf-8")))
    missing = [path.name for path in recent if f"decisions/{path.name}" not in indexed]
    assert missing == [], (
        "The architecture index must link its twelve latest decisions:\n"
        + "\n".join(missing)
    )
