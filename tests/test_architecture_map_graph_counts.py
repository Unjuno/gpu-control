"""Keep repository-map graph counts tied to the guarded source graphs."""

from __future__ import annotations

import re
import sys

from _architecture_support import (
    CORE_PACKAGE,
    GATEWAY_PACKAGE,
    REPOSITORY_ROOT,
    _python_module_graph,
)

MODAL_ROOT = REPOSITORY_ROOT / "sites" / "gpu-control-sites" / "modal"
PROJECT_CONTROL_ROOT = REPOSITORY_ROOT / "project_control"
sys.path.insert(0, str(MODAL_ROOT))
from test_architecture_graph import _modal_import_graph


def _assert_graph_count(snapshot: str, pattern: str, graph: dict[str, set[str]]) -> None:
    match = re.search(pattern, snapshot, flags=re.MULTILINE)
    assert match is not None, f"Repository map is missing graph-count section: {pattern}"
    actual = (int(match.group(1)), int(match.group(2)))
    expected = (len(graph), sum(len(edges) for edges in graph.values()))
    assert actual == expected, f"Repository map graph count is stale: {actual} != {expected}"


def test_repository_map_graph_counts_match_source_architecture_guards() -> None:
    snapshot = (REPOSITORY_ROOT / "docs" / "architecture" / "repository-map.md").read_text(
        encoding="utf-8"
    )
    _assert_graph_count(
        snapshot,
        r"\| Python core \| (\d+) \| (\d+) \|",
        _python_module_graph(CORE_PACKAGE, "gpu_control"),
    )
    _assert_graph_count(
        snapshot,
        r"\| Gateway \| (\d+) \| (\d+) \|",
        _python_module_graph(GATEWAY_PACKAGE, "gpu_gateway"),
    )
    _assert_graph_count(
        snapshot,
        r"\| Modal provider runtime \| (\d+) \| (\d+) \|",
        _modal_import_graph(MODAL_ROOT),
    )
    _assert_graph_count(
        snapshot,
        r"\| Project Checks runtime \| (\d+) \| (\d+) \|",
        _python_module_graph(
            PROJECT_CONTROL_ROOT,
            "project_control",
            excluded_roots=(PROJECT_CONTROL_ROOT / "tests",),
        ),
    )


def test_repository_map_tables_have_no_duplicate_data_rows() -> None:
    snapshot = (REPOSITORY_ROOT / "docs" / "architecture" / "repository-map.md").read_text(
        encoding="utf-8"
    )
    seen: set[str] = set()
    for line in snapshot.splitlines():
        if line.startswith("|") and line.endswith("|"):
            if all(character in "|-: " for character in line):
                continue
            assert line not in seen, f"Repository map repeats a table row: {line}"
            seen.add(line)
        else:
            seen.clear()
