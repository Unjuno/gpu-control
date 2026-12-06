"""Shared SQL expressions for persistence boundaries."""
from __future__ import annotations

from sqlalchemy import String, cast, or_


def is_sql_or_json_null(column):
    """Match SQL NULL and JSON null across SQLite and PostgreSQL."""
    return or_(column.is_(None), cast(column, String) == "null")
