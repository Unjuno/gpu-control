"""Canonical parser for monetary strings in signed authorization envelopes."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re


_MONEY = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?")


def parse_authorization_money(value: object) -> Decimal | None:
    """Return a canonical parsed value, or ``None`` when the input is invalid.

    Domain verifiers own their policy for whether zero is allowed and map an
    invalid input to their established error type and message.
    """
    if not isinstance(value, str) or _MONEY.fullmatch(value) is None:
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None
