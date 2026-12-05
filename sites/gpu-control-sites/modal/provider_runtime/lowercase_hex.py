"""Exact lowercase hexadecimal syntax shared by the Modal runtime."""


def is_lowercase_hex(value: object, length: int) -> bool:
    """Return whether value is exactly ``length`` ASCII lowercase hex digits."""
    return (
        isinstance(value, str) and type(length) is int and length >= 0
        and len(value) == length and value.isascii()
        and all(character in "0123456789abcdef" for character in value)
    )


def is_sha256_hex(value: object) -> bool:
    """Check the canonical lowercase hexadecimal SHA-256 representation."""
    return is_lowercase_hex(value, 64)
