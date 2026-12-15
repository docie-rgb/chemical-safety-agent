"""Total quantity and 지정수량 배수 (designated-quantity multiple) calculation.

- total = per-container amount × container count (Decimal, exact)
- unit conversion to the designated quantity's unit only with confirmed density (liquids/solids)
- gases: mass<->volume held
- only 위험물 with a verified 지정수량 are computed; 특수화학설비 기준량 / PSM 규정량 are never used here
- aggregation (위험물안전관리법 제5조제5항) only within one storage location
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .units import UnitError, convert_with_density, dim_of, norm_unit, to_base
from .values import D, NumRange, compare

HeldReason = Literal[
    "density_missing", "gas_conversion_conditions_missing", "dq_not_determined",
    "solubility_not_confirmed", "class5_type_unknown", "invalid_input",
]


class TotalQuantity(BaseModel):
    per_container: Decimal
    unit: str
    count: int
    total: NumRange
    total_base: NumRange  # kg or L


def total_quantity(per_container, unit: str, count: int) -> TotalQuantity:
    q = D(per_container)
    if q <= 0:
        raise ValueError("용기당 양은 0보다 커야 합니다")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise ValueError("용기 수량은 1 이상의 정수여야 합니다")
    u = norm_unit(unit)
    tot = NumRange.point(q * count, unit=u)
    return TotalQuantity(per_container=q, unit=u, count=count, total=tot, total_base=to_base(tot, u))


class DqMultiple(BaseModel):
    status: Literal["calculated", "held"]
    item_id: Optional[str] = None
    dq_value: Optional[Decimal] = None
    dq_unit: Optional[str] = None
    dq_variant: Optional[str] = None
    quantity_in_dq_unit: Optional[NumRange] = None
    multiple: Optional[NumRange] = None
    held_reason: Optional[HeldReason] = None
    notes: list[str] = Field(default_factory=list)


def dq_multiple(
    total: TotalQuantity,
    dq_value,
    dq_unit: str,
    *,
    physical_state: Optional[str],
    density_g_per_ml: Optional[NumRange],
    item_id: Optional[str] = None,
    dq_variant: Optional[str] = None,
) -> DqMultiple:
    dq = D(dq_value)
    if dq <= 0:
        raise ValueError("지정수량은 0보다 커야 합니다")
    du = norm_unit(dq_unit)
    base = DqMultiple(status="held", item_id=item_id, dq_value=dq, dq_unit=du, dq_variant=dq_variant)
    same_dim = dim_of(total.unit) == dim_of(du)
    if not same_dim:
        if physical_state == "gas":
            base.held_reason = "gas_conversion_conditions_missing"
            base.notes.append("기체의 질량·부피 환산에는 온도·압력 조건이 필요하여 계산 보류")
            return base
        if density_g_per_ml is None:
            base.held_reason = "density_missing"
            base.notes.append("지정수량 단위와 보유량 단위가 달라 밀도가 필요하나 확인된 밀도 없음")
            return base
    try:
        q = convert_with_density(total.total, total.unit, du, density_g_per_ml if not same_dim else None)
    except UnitError as e:
        base.held_reason = "invalid_input"
        base.notes.append(str(e))
        return base
    mult = NumRange(lo=q.lo / dq, hi=q.hi / dq)
    if not same_dim:
        base.notes.append("확인된 밀도로 단위 환산" + (" (밀도 범위 → 결과 범위)" if not density_g_per_ml.is_point else ""))
    return DqMultiple(status="calculated", item_id=item_id, dq_value=dq, dq_unit=du, dq_variant=dq_variant,
                      quantity_in_dq_unit=q, multiple=mult, notes=base.notes)


class Aggregate(BaseModel):
    status: Literal["calculated", "partial"]
    sum_multiple: Optional[NumRange] = None
    at_or_above_dq: Optional[bool] = None  # tri-state; None = straddles / partial
    held_items: list[str] = Field(default_factory=list)
    rule_id: str = "DG-AGG-01"
    basis: str = "위험물안전관리법 제5조제5항 (같은 장소에 한함)"


def aggregate_same_location(multiples: list[DqMultiple]) -> Aggregate:
    """Sum of multiples for dangerous goods stored in ONE location. Held items make it partial."""
    lo = hi = Decimal(0)
    held = []
    for m in multiples:
        if m.status != "calculated":
            held.append(m.item_id or "?")
            continue
        lo += m.multiple.lo
        hi += m.multiple.hi
    s = NumRange(lo=lo, hi=hi)
    if held:
        # with unknown items the sum can only be a lower bound: if lower bound already >= 1 it's met
        met = True if compare(NumRange.point(lo), "gte", 1) else None
        return Aggregate(status="partial", sum_multiple=s, at_or_above_dq=met, held_items=held)
    return Aggregate(status="calculated", sum_multiple=s, at_or_above_dq=compare(s, "gte", 1))
