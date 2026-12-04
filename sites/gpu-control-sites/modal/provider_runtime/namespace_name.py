# Generated from contracts/namespace-name.json.
NAMESPACE_NAME_PATTERN = "[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+"
NAMESPACE_NAME_FIELD_PATTERN = "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)$"
NAMESPACE_NAME_SCHEMA_PATTERN = "^(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)(?![\\s\\S])"
import re

_NAMESPACE_NAME_RE = re.compile(NAMESPACE_NAME_PATTERN)

def is_namespace_name(value: object) -> bool:
    return isinstance(value, str) and _NAMESPACE_NAME_RE.fullmatch(value) is not None
