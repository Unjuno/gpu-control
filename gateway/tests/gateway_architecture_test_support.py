"""Shared source loading for Gateway architecture boundary tests."""

import ast
from pathlib import Path


GATEWAY_PACKAGE = Path(__file__).resolve().parents[1] / "gpu_gateway"


def gateway_module_tree(name: str) -> ast.Module:
    path = GATEWAY_PACKAGE / name
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
