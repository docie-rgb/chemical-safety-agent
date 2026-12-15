"""Every value written to an Excel cell goes through safe_cell (formula / DDE injection defence)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

_DANGEROUS_PREFIX = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")
_MAX = 32000


def safe_cell(v: Any) -> Any:
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float, Decimal)):
        return float(v) if isinstance(v, Decimal) else v
    if isinstance(v, (datetime, date)):
        return v
    s = str(v).replace("\x00", "")
    s = "".join(ch for ch in s if ch in "\t\n" or ord(ch) >= 32)
    if s.startswith(_DANGEROUS_PREFIX) or s.lstrip().startswith(_DANGEROUS_PREFIX[:4]):
        s = "'" + s
    return s[:_MAX]
