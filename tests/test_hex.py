import json
import re
from pathlib import Path

import pytest

from gpu_control.hex import (
    LOWERCASE_HEX_32_PATTERN,
    LOWERCASE_HEX_32_64_PATTERN,
    LOWERCASE_HEX_40_PATTERN,
    LOWERCASE_HEX_64_PATTERN,
    LOWERCASE_SHA256_PATTERN,
    lowercase_hex_fragment,
    lowercase_hex_pattern,
    lowercase_hex_range_fragment,
    lowercase_hex_range_pattern,
)

HEX_VECTORS_PATH = (
    Path(__file__).resolve().parents[1]
    / "sites"
    / "gpu-control-sites"
    / "contracts"
    / "lowercase-hex-vectors.json"
)


@pytest.mark.parametrize(
    ("pattern", "valid", "invalid"),
    [
        (LOWERCASE_HEX_32_PATTERN, "a" * 32, ["a" * 31, "A" * 32, "a" * 32 + "\n"]),
        (LOWERCASE_HEX_40_PATTERN, "b" * 40, ["b" * 39, "B" * 40, "b" * 40 + "\r\n"]),
        (LOWERCASE_HEX_64_PATTERN, "c" * 64, ["c" * 63, "C" * 64, "c" * 64 + "\n"]),
        (LOWERCASE_SHA256_PATTERN, "sha256:" + "d" * 64, ["sha256:" + "D" * 64, "sha256:" + "d" * 64 + "\n"]),
        (LOWERCASE_HEX_32_64_PATTERN, "e" * 32, ["e" * 31, "E" * 32, "e" * 65]),
    ],
)
def test_canonical_lowercase_hex_patterns_preserve_exact_boundaries(pattern, valid, invalid):
    assert re.fullmatch(pattern, valid)
    assert all(re.fullmatch(pattern, value) is None for value in invalid)


def test_hex_fragments_are_composable_and_ranges_are_inclusive():
    assert lowercase_hex_fragment(12) == r"[0-9a-f]{12}"
    assert lowercase_hex_range_fragment(12, 64) == r"[0-9a-f]{12,64}"
    assert re.fullmatch(rf"^prefix-{lowercase_hex_fragment(12)}$", "prefix-" + "f" * 12)
    assert re.fullmatch(lowercase_hex_range_pattern(12, 64), "a" * 12)
    assert re.fullmatch(lowercase_hex_range_pattern(12, 64), "a" * 64)
    assert re.fullmatch(lowercase_hex_range_pattern(12, 64), "a" * 65) is None
    assert lowercase_hex_pattern(64, prefix="sha256:") == LOWERCASE_SHA256_PATTERN


@pytest.mark.parametrize(
    ("function", "args"),
    [
        (lowercase_hex_fragment, (0,)),
        (lowercase_hex_fragment, (True,)),
        (lowercase_hex_range_fragment, (0, 64)),
        (lowercase_hex_range_fragment, (32, 12)),
        (lowercase_hex_range_pattern, (12, False)),
    ],
)
def test_hex_pattern_builders_reject_invalid_widths(function, args):
    with pytest.raises(ValueError):
        function(*args)


def test_hex_pattern_builder_rejects_non_text_prefix():
    with pytest.raises(TypeError):
        lowercase_hex_pattern(64, prefix=64)


def test_python_control_plane_matches_shared_worker_hex_vectors():
    vectors = json.loads(HEX_VECTORS_PATH.read_text(encoding="utf-8"))
    for vector in vectors:
        pattern = lowercase_hex_pattern(vector["byte_length"] * 2)
        for value in vector["valid"]:
            assert re.fullmatch(pattern, value), f"{vector['name']}: expected valid"
        for value in vector["invalid"]:
            assert re.fullmatch(pattern, value) is None, f"{vector['name']}: expected invalid"
