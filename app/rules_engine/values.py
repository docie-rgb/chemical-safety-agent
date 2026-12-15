"""Value types and tri-state comparison used by every deterministic rule.

Design rules (CLAUDE.md):
- Numbers are Decimal. Floats from JSON are converted through str() to avoid binary drift.
- A value may be a point or a closed range [min, max] (e.g. 함유량 30~60 %). Ranges are preserved,
  never collapsed to one number.
- Comparisons are tri-state: True (condition met for the whole range), False (not met for the whole
  range), None (unknown: value missing, or the range straddles the threshold).
- 이상 = gte, 이하 = lte, 미만 = lt, 초과 = gt.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Optional

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

OPS = {"gte": "이상", "lte": "이하", "lt": "미만", "gt": "초과", "eq": "같음", "ne": "다름", "in": "포함"}

Tri = Optional[bool]


def D(x: Any) -> Decimal:
    """Convert to Decimal without float artefacts. Raises ValueError on bad input."""
    if isinstance(x, Decimal):
        return x
    if isinstance(x, bool):
        raise ValueError("boolean is not a number")
    try:
        return Decimal(str(x).strip().replace(",", ""))
    except (InvalidOperation, AttributeError) as e:
        raise ValueError(f"not a number: {x!r}") from e


class NumRange(BaseModel):
    """Closed numeric interval. A point value has lo == hi."""

    model_config = ConfigDict(frozen=True)
    lo: Decimal
    hi: Decimal
    unit: Optional[str] = None

    @field_validator("lo", "hi", mode="before")
    @classmethod
    def _dec(cls, v: Any) -> Decimal:
        return D(v)

    @model_validator(mode="after")
    def _order(self) -> "NumRange":
        if self.lo > self.hi:
            raise ValueError(f"range lower bound {self.lo} > upper bound {self.hi}")
        return self

    @classmethod
    def point(cls, v: Any, unit: Optional[str] = None) -> "NumRange":
        return cls(lo=v, hi=v, unit=unit)

    @property
    def is_point(self) -> bool:
        return self.lo == self.hi

    def scale(self, k: Decimal) -> "NumRange":
        a, b = self.lo * k, self.hi * k
        return NumRange(lo=min(a, b), hi=max(a, b), unit=self.unit)

    def __str__(self) -> str:
        u = f" {self.unit}" if self.unit else ""
        return f"{self.lo}{u}" if self.is_point else f"{self.lo}~{self.hi}{u}"


def as_range(v: Any) -> Optional[NumRange]:
    if v is None:
        return None
    if isinstance(v, NumRange):
        return v
    return NumRange.point(v)


def compare(value: Any, op: str, threshold: Any) -> Tri:
    """Tri-state comparison of a point/range value with a threshold."""
    if op not in OPS:
        raise ValueError(f"unknown operator {op!r}")
    if value is None:
        return None
    if op in ("eq", "ne"):
        if isinstance(value, NumRange) or isinstance(threshold, (int, float, Decimal)):
            r = as_range(value)
            t = D(threshold)
            if r.lo == r.hi:
                res = r.lo == t
            elif t < r.lo or t > r.hi:
                res = False
            else:
                return None
        else:
            res = value == threshold
        return res if op == "eq" else (not res)
    if op == "in":
        return value in threshold
    r = as_range(value)
    t = D(threshold)
    if op == "lt":
        return True if r.hi < t else (False if r.lo >= t else None)
    if op == "lte":
        return True if r.hi <= t else (False if r.lo > t else None)
    if op == "gt":
        return True if r.lo > t else (False if r.hi <= t else None)
    if op == "gte":
        return True if r.lo >= t else (False if r.hi < t else None)
    raise AssertionError(op)


def tri_all(values: Iterable[Tri]) -> Tri:
    vals = list(values)
    if any(v is False for v in vals):
        return False
    if all(v is True for v in vals):
        return True
    return None


def tri_any(values: Iterable[Tri]) -> Tri:
    vals = list(values)
    if any(v is True for v in vals):
        return True
    if all(v is False for v in vals):
        return False
    return None


def evaluate(cond: dict, facts: dict) -> Tri:
    """Evaluate a rule condition tree {all:[...]}, {any:[...]}, or a leaf {field, op, value}."""
    if "all" in cond:
        return tri_all(evaluate(c, facts) for c in cond["all"])
    if "any" in cond:
        return tri_any(evaluate(c, facts) for c in cond["any"])
    field = cond["field"]
    return compare(facts.get(field), cond["op"], cond["value"])
