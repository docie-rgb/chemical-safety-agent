"""Unit handling for container quantities: mg, g, kg (mass) and mL, L, m3 (volume).

Mass <-> volume conversion is only performed with an explicitly supplied, confirmed density.
Gases: mass <-> volume conversion is always held (temperature/pressure conditions are required
and are not modelled), unless the caller explicitly supplies a density stated for the gas
together with its reference conditions.
"""
from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Optional

from .values import D, NumRange


class Dim(str, Enum):
    MASS = "mass"
    VOLUME = "volume"


# factor to base unit: mass -> kg, volume -> L
UNITS: dict[str, tuple[Dim, Decimal]] = {
    "mg": (Dim.MASS, Decimal("0.000001")),
    "g": (Dim.MASS, Decimal("0.001")),
    "kg": (Dim.MASS, Decimal("1")),
    "mL": (Dim.VOLUME, Decimal("0.001")),
    "L": (Dim.VOLUME, Decimal("1")),
    "m3": (Dim.VOLUME, Decimal("1000")),
}
_ALIASES = {
    "ml": "mL", "㎖": "mL", "l": "L", "ℓ": "L", "liter": "L", "litre": "L", "리터": "L",
    "m³": "m3", "㎥": "m3", "㎏": "kg", "킬로그램": "kg", "그램": "g", "㎎": "mg",
}


class UnitError(ValueError):
    pass


def norm_unit(u: str) -> str:
    if u is None:
        raise UnitError("단위 없음")
    s = str(u).strip()
    if s in UNITS:
        return s
    if s in _ALIASES:
        return _ALIASES[s]
    low = s.lower()
    if low in _ALIASES:
        return _ALIASES[low]
    for k in UNITS:
        if k.lower() == low:
            return k
    raise UnitError(f"지원하지 않는 단위: {u!r} (허용: mg, g, kg, mL, L, m3)")


def dim_of(u: str) -> Dim:
    return UNITS[norm_unit(u)][0]


def to_base(value, unit: str) -> NumRange:
    """Convert a value (point or range) to kg (mass) or L (volume)."""
    u = norm_unit(unit)
    dim, f = UNITS[u]
    r = value if isinstance(value, NumRange) else NumRange.point(value)
    base = "kg" if dim is Dim.MASS else "L"
    return NumRange(lo=r.lo * f, hi=r.hi * f, unit=base)


def convert(value, from_unit: str, to_unit: str) -> NumRange:
    """Same-dimension conversion only."""
    fu, tu = norm_unit(from_unit), norm_unit(to_unit)
    if UNITS[fu][0] is not UNITS[tu][0]:
        raise UnitError(f"{fu} → {tu}: 질량·부피 간 변환에는 밀도가 필요합니다 (convert_with_density 사용)")
    b = to_base(value, fu)
    f = UNITS[tu][1]
    return NumRange(lo=b.lo / f, hi=b.hi / f, unit=tu)


def convert_with_density(value, from_unit: str, to_unit: str, density_g_per_ml: Optional[NumRange]) -> NumRange:
    """Mass <-> volume conversion with a confirmed density in g/mL (= kg/L).

    density may be a range; the result is then a range (min/max preserved).
    """
    fu, tu = norm_unit(from_unit), norm_unit(to_unit)
    if UNITS[fu][0] is UNITS[tu][0]:
        return convert(value, fu, tu)
    if density_g_per_ml is None:
        raise UnitError("밀도 미확인: 질량·부피 변환 보류")
    dens = density_g_per_ml if isinstance(density_g_per_ml, NumRange) else NumRange.point(density_g_per_ml)
    if dens.lo <= 0:
        raise UnitError("밀도는 0보다 커야 합니다")
    b = to_base(value, fu)  # kg or L
    if UNITS[fu][0] is Dim.VOLUME:  # L -> kg : kg = L * (kg/L)
        lo, hi = b.lo * dens.lo, b.hi * dens.hi
        out = NumRange(lo=lo, hi=hi, unit="kg")
    else:  # kg -> L : L = kg / (kg/L)
        lo, hi = b.lo / dens.hi, b.hi / dens.lo
        out = NumRange(lo=lo, hi=hi, unit="L")
    return convert(out, out.unit, tu)
