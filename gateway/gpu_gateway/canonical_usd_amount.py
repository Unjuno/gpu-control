"""Canonical decimal-string syntax shared by Gateway authorizations."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation


CANONICAL_USD_AMOUNT_PATTERN = r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?"
_CANONICAL_USD_AMOUNT = re.compile(CANONICAL_USD_AMOUNT_PATTERN)


def parse_canonical_usd_amount(value: object) -> Decimal | None:
    """Parse a canonical nonnegative USD string; return None for invalid input.

    Authorization-specific rules such as whether zero is allowed stay with
    the authorization verifier that owns those business semantics.
    """
    if not isinstance(value, str) or _CANONICAL_USD_AMOUNT.fullmatch(value) is None:
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None
