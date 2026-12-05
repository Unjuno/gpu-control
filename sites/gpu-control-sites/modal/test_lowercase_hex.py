import pytest

from provider_runtime.lowercase_hex import is_lowercase_hex, is_sha256_hex


@pytest.mark.parametrize("length", [1, 8, 32, 40, 64])
def test_exact_lowercase_hex_lengths(length):
    assert is_lowercase_hex("a" * length, length)
    assert is_lowercase_hex("0123456789abcdef" * (length // 16) + "a" * (length % 16), length)


def test_lowercase_hex_rejects_noncanonical_or_wrong_length_values():
    for value, length in (("", 0), ("a", 0), ("A" * 64, 64), ("f" * 63, 64), ("f" * 64 + "\n", 64),
                          ("ｆ" * 64, 64), (None, 64), ("f" * 32, True)):
        assert not is_lowercase_hex(value, length)
    assert is_sha256_hex("a" * 64)
    assert not is_sha256_hex("A" * 64)


def test_modal_runtime_does_not_redeclare_standalone_lowercase_hex_patterns():
    import ast
    import re
    from pathlib import Path

    root = Path(__file__).parent
    standalone = re.compile(r"\^?\[(?:0-9a-f|a-f0-9)\]\{\d+\}\$?")
    for path in root.rglob("*.py"):
        if path.name.startswith("test_") or path.name == "lowercase_hex.py":
            continue
        if "provider_runtime/workloads/" in path.as_posix():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert standalone.fullmatch(node.value) is None, (
                    f"{path}:{node.lineno} duplicates lowercase hex syntax"
                )
