"""Bounded, unambiguous YAML mapping input for packaged policy files."""

from __future__ import annotations

from typing import Any, BinaryIO

import yaml


MAX_POLICY_BYTES = 262_144


class _PolicyInputError(ValueError):
    """Internal parse error translated to the caller's domain exception."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe YAML loader that rejects ambiguous or non-string mapping keys."""


def _unique_string_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.MappingNode,
) -> dict[str, Any]:
    loader.flatten_mapping(node)
    result: dict[str, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if not isinstance(key, str) or key in result:
            raise _PolicyInputError("policy mapping keys must be unique strings")
        result[key] = loader.construct_object(value_node, deep=True)
    return result


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _unique_string_mapping,
)


def load_yaml_policy_mapping(
    source: BinaryIO,
    label: str,
    *,
    error_type: type[ValueError],
) -> dict[str, Any]:
    """Read one bounded UTF-8 YAML mapping with unique string keys."""

    raw = source.read(MAX_POLICY_BYTES + 1)
    if len(raw) > MAX_POLICY_BYTES:
        raise error_type(f"{label} exceeds the 256 KiB limit")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise error_type(f"{label} must be valid UTF-8") from exc

    try:
        data = yaml.load(text, Loader=_UniqueKeySafeLoader)
    except _PolicyInputError as exc:
        raise error_type(str(exc)) from exc
    except (yaml.YAMLError, RecursionError, OverflowError, ValueError) as exc:
        raise error_type(f"{label} contains invalid YAML") from exc
    if not isinstance(data, dict):
        raise error_type(f"{label} must contain a mapping")
    return data
