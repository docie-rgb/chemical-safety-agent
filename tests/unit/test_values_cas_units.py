"""Tri-state comparison, CAS checksum, unit conversion."""
from decimal import Decimal

import pytest

from app.rules_engine.cas import check_cas, is_valid_cas, normalize_cas
from app.rules_engine.units import UnitError, convert, convert_with_density, norm_unit, to_base
from app.rules_engine.values import D, NumRange, compare, evaluate, tri_all, tri_any
from tests.conftest import R


# ---------------------------------------------------------------- operators (이상/이하/미만/초과)
@pytest.mark.parametrize("v,op,t,exp", [
    (21, "gte", 21, True),     # 이상: 경계 포함
    (20.9, "gte", 21, False),
    (21, "gt", 21, False),     # 초과: 경계 제외
    (21.01, "gt", 21, True),
    (21, "lt", 21, False),     # 미만: 경계 제외
    (20.99, "lt", 21, True),
    (21, "lte", 21, True),     # 이하: 경계 포함
    (21.01, "lte", 21, False),
    (-20, "lte", -20, True),
])
def test_point_boundaries(v, op, t, exp):
    assert compare(R(v), op, t) is exp


def test_range_straddling_threshold_is_unknown():
    assert compare(R(30, 40), "gte", 36) is None
    assert compare(R(36, 40), "gte", 36) is True
    assert compare(R(30, 35.9), "gte", 36) is False
    assert compare(R(10, 30), "lt", 21) is None


def test_missing_value_is_unknown():
    assert compare(None, "lt", 21) is None


def test_unknown_operator_rejected():
    with pytest.raises(ValueError):
        compare(R(1), "approx", 1)


def test_decimal_no_float_drift():
    assert D(0.1) + D(0.2) == Decimal("0.3")
    assert D("1,000") == Decimal(1000)
    with pytest.raises(ValueError):
        D("abc")
    with pytest.raises(ValueError):
        D(True)


def test_range_order_validated():
    with pytest.raises(ValueError):
        NumRange(lo=5, hi=1)


def test_tri_logic():
    assert tri_all([True, True]) is True
    assert tri_all([True, None]) is None
    assert tri_all([None, False]) is False
    assert tri_any([False, None]) is None
    assert tri_any([None, True]) is True
    assert tri_any([False, False]) is False


def test_evaluate_nested():
    cond = {"any": [{"field": "a", "op": "lte", "value": 100},
                    {"all": [{"field": "b", "op": "lte", "value": -20}, {"field": "c", "op": "lte", "value": 40}]}]}
    assert evaluate(cond, {"a": R(150), "b": R(-30), "c": R(35)}) is True
    assert evaluate(cond, {"a": R(150), "b": R(-30), "c": R(41)}) is False
    assert evaluate(cond, {"a": None, "b": R(-30), "c": R(41)}) is None


# ---------------------------------------------------------------- CAS
@pytest.mark.parametrize("cas", ["7732-18-5", "64-17-5", "67-64-1", "7664-93-9", "7722-84-1", "1310-73-2", "50-00-0"])
def test_valid_cas(cas):
    assert is_valid_cas(cas)


def test_invalid_checksum():
    c = check_cas("64-17-6")
    assert c.valid_format and not c.valid_checksum and c.expected_check_digit == 5


@pytest.mark.parametrize("bad", ["", "abc", "64175", "1-17-5", "12345678-12-1", "64-1-5", None])
def test_invalid_format(bad):
    assert not check_cas(bad).valid


def test_cas_normalization():
    assert normalize_cas(" 64‑17‑5 ") == "64-17-5"   # non-breaking hyphen
    assert normalize_cas("0064-17-5") == "64-17-5"


# ---------------------------------------------------------------- units
def test_unit_aliases():
    assert norm_unit("ml") == "mL" and norm_unit("ℓ") == "L" and norm_unit("㎏") == "kg"
    with pytest.raises(UnitError):
        norm_unit("gal")
    with pytest.raises(UnitError):
        norm_unit(None)


def test_same_dimension_conversion():
    assert to_base(500, "mL").lo == Decimal("0.5")
    assert convert(2500, "g", "kg").lo == Decimal("2.5")
    assert convert(1, "m3", "L").lo == Decimal(1000)


def test_mass_volume_needs_density():
    with pytest.raises(UnitError):
        convert(1, "kg", "L")
    with pytest.raises(UnitError):
        convert_with_density(1, "kg", "L", None)
    with pytest.raises(UnitError):
        convert_with_density(1, "kg", "L", R(0))


def test_density_conversion_point_and_range():
    # 1.84 g/mL sulfuric acid: 10 L -> 18.4 kg
    assert convert_with_density(10, "L", "kg", R(1.84)).lo == Decimal("18.40")
    # 25 kg / 1.84 -> L
    v = convert_with_density(25, "kg", "L", R(1.84))
    assert abs(v.lo - Decimal("13.5869565")) < Decimal("0.0001")
    # density range -> result range, min/max preserved
    r = convert_with_density(10, "L", "kg", R(0.78, 0.80))
    assert r.lo == Decimal("7.80") and r.hi == Decimal("8.00")
    r2 = convert_with_density(8, "kg", "L", R(0.78, 0.80))
    assert r2.lo == Decimal(10) and r2.hi > Decimal("10.25")
