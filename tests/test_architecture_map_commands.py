from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARCHITECTURE_MAP = ROOT / "docs" / "architecture" / "repository-map.md"


def test_repository_map_structural_reproduction_targets_exist() -> None:
    text = ARCHITECTURE_MAP.read_text(encoding="utf-8")
    assert "`tests/_architecture_support.py`'s shared AST graph builder" in text
    assert (ROOT / "tests" / "_architecture_support.py").is_file()
    section = re.search(
        r"## Reproduction commands for structural inventory\n\n```sh\n(.*?)\n```",
        text,
        re.DOTALL,
    )
    assert section is not None, "Repository map must document structural reproduction commands"
    commands = re.sub(r"\\\s*\n", " ", section.group(1))
    pytest_command = re.search(r"(?m)^uv run --extra dev pytest -q (.+)$", commands)
    assert pytest_command is not None, "Repository map must include architecture test targets"
    targets = pytest_command.group(1).split()
    assert targets, "Architecture reproduction command must name test targets"

    missing = [target for target in targets if not (ROOT / target).is_file()]
    assert not missing, "Repository map names missing architecture tests: " + ", ".join(missing)
