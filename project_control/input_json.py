"""Strict JSON decoding with stable Project Checks rejection codes."""

from gpu_control.json_object import JsonObjectError, load_json_value

from project_control.errors import Rejected


def load_json(raw):
    try:
        return load_json_value(raw, "Project Control JSON")
    except JsonObjectError as exc:
        if exc.reason == "duplicate_field":
            raise Rejected("duplicate_json_key") from None
        if exc.reason in {"non_standard_constant", "non_finite_number"}:
            raise Rejected("nonfinite_json") from None
        raise Rejected("invalid_json") from None
    except (ValueError, TypeError, RecursionError, UnicodeError):
        raise Rejected("invalid_json") from None
