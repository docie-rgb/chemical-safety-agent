"""별표 9 minimum dimensions. Expected values computed by hand from the official formulas
(d ≥ 0.025L, a ≥ 0.034L triangle base, a ≥ 0.025L diamond diagonal, b ≥ 0.0224L,
ℓ×h ≥ 0.0005L²) — source L2 별표 9, visually confirmed 2026-12-14."""
from decimal import Decimal

import pytest

from app.rules_engine.sign_dimensions import (
    DimensionError, check_chosen_size, distance_to_mm, minimum_dimensions, model_for_sign, pictogram_check,
)


def dim(res, var):
    return next(d for d in res.minimum + res.internal if d.var == var)


# ---------------------------------------------------------------- distance unit conversion
@pytest.mark.parametrize("L,unit,mm", [(10, "m", 10000), (250, "cm", 2500), (3000, "mm", 3000), ("1.5", "m", 1500)])
def test_distance_to_mm(L, unit, mm):
    assert distance_to_mm(L, unit) == Decimal(mm)


@pytest.mark.parametrize("L,unit", [(0, "m"), (-1, "m"), ("abc", "m"), (10, "km"), (None, "m"), ("inf", "m"), ("nan", "m")])
def test_invalid_distance(L, unit):
    with pytest.raises(DimensionError):
        distance_to_mm(L, unit)


# ---------------------------------------------------------------- minimum outer dims (L = 10 m)
def test_model1_prohibition_circle():
    r = minimum_dimensions("1", 10)
    assert dim(r, "d").value_mm == Decimal(250)
    assert dim(r, "d1").value_mm == Decimal(200)          # 0.8d
    assert dim(r, "d2").range_mm == (Decimal("175.0"), Decimal("200.0"))   # 0.7d < d2 < 0.8d
    assert dim(r, "d3").value_mm == Decimal("25.0")         # 0.1d bar width


def test_model2_triangle_uses_base_side():
    r = minimum_dimensions("2T", 10)
    assert dim(r, "a").value_mm == Decimal(340)             # 0.034L
    assert dim(r, "a1").value_mm == Decimal(272)
    assert dim(r, "a2").range_mm == (Decimal("238.0"), Decimal("272.0"))
    assert abs(dim(r, "height").value_mm - Decimal("294.449")) < Decimal("0.01")


def test_model2_diamond_uses_diagonal_not_side():
    r = minimum_dimensions("2D", 10)
    a = dim(r, "a").value_mm
    assert a == Decimal(250)                                # 0.025L = diagonal
    side = dim(r, "side").value_mm
    assert abs(side - Decimal("176.7767")) < Decimal("0.001")   # a/√2
    assert side < a                                         # side ≠ diagonal
    assert dim(r, "side").source == "derived_geometry"


def test_model3_mandatory_circle():
    r = minimum_dimensions("3", 10)
    assert dim(r, "d").value_mm == Decimal(250) and dim(r, "d1").value_mm == Decimal(200)


def test_model4_square():
    r = minimum_dimensions("4", 10)
    assert dim(r, "b").value_mm == Decimal(224) and dim(r, "b2").value_mm == Decimal("179.20")


@pytest.mark.parametrize("ratio,h,l", [(2, "158.1139", "316.2278"), (4, "111.8034", "447.2136"), (8, "79.0569", "632.4555")])
def test_model5_rectangle(ratio, h, l):
    r = minimum_dimensions("5", 10, ratio=ratio)
    assert dim(r, "area").value_mm == Decimal(50000)        # 0.0005 × 10000²
    assert abs(dim(r, "h").value_mm - Decimal(h)) < Decimal("0.001")
    assert abs(dim(r, "l").value_mm - Decimal(l)) < Decimal("0.001")
    assert dim(r, "h2").value_mm == Decimal("0.8") * dim(r, "h").value_mm
    e2 = dim(r, "e2").value_mm
    assert abs((dim(r, "l").value_mm - dim(r, "l2").value_mm) - 2 * e2) < Decimal("1e-12")
    assert r.status == "calculated"


def test_model5_ratio1_unresolved_contradiction():
    r = minimum_dimensions("5", 10, ratio=1)
    assert r.status == "review_required" and any("M5-RATIO1" in u for u in r.unresolved)


def test_model5_without_ratio_requires_choice():
    r = minimum_dimensions("5", 10)
    assert r.status == "review_required"


def test_model5_invalid_ratio():
    with pytest.raises(DimensionError):
        minimum_dimensions("5", 10, ratio=3)


@pytest.mark.parametrize("model,w,h", [("6", 400, 250), ("7", 700, 500)])
def test_models_6_7_fixed_and_unresolved(model, w, h):
    r = minimum_dimensions(model, 10)
    assert r.minimum_rounded_up_mm == {"width": w, "height": h}
    assert r.status == "review_required" and any("M67" in u for u in r.unresolved)


def test_unknown_model():
    with pytest.raises(DimensionError):
        minimum_dimensions("9", 10)


def test_rounding_up_is_separate_from_exact():
    r = minimum_dimensions("2T", 3)            # 0.034 × 3000 = 102.0
    assert dim(r, "a").value_mm == Decimal("102.000") and r.minimum_rounded_up_mm["a"] == 102
    r2 = minimum_dimensions("4", 3.33)         # 0.0224 × 3330 = 74.592
    assert r2.minimum_rounded_up_mm["b"] == 75


# ---------------------------------------------------------------- sign → model mapping
@pytest.mark.parametrize("no,model", [(101, "1"), (107, "1"), (201, "2D"), (205, "2D"), (214, "2D"), (206, "2T"),
                                      (215, "2T"), (301, "3"), (309, "3"), (401, "1"), (402, "4"), (501, "5")])
def test_model_for_sign(no, model):
    assert model_for_sign(no) == model


def test_sign_model_mismatch_flagged():
    r = minimum_dimensions("2T", 10, sign_no=201)   # 201은 마름모
    assert r.status == "review_required"


def test_unknown_sign():
    with pytest.raises(DimensionError):
        model_for_sign(999)


# ---------------------------------------------------------------- chosen size check (boundary = gte)
def test_chosen_size_boundary():
    assert check_chosen_size("1", 10, chosen_mm={"d": 250}).compliant           # 정확히 최소값: 이상 → 적합
    assert not check_chosen_size("1", 10, chosen_mm={"d": 249.9}).compliant
    assert not check_chosen_size("2D", 10, chosen_mm={}).compliant


def test_chosen_size_diamond_side_entered_as_diagonal_fails():
    # 변 176.8 mm를 대각선 a로 잘못 넣으면 최소 250 mm 미달로 경고
    assert not check_chosen_size("2D", 10, chosen_mm={"a": 176.8}).compliant


def test_chosen_size_model5():
    assert check_chosen_size("5", 10, ratio=2, chosen_mm={"l": 320, "h": 160}).compliant
    assert not check_chosen_size("5", 10, ratio=2, chosen_mm={"l": 300, "h": 160}).compliant   # 48000 < 50000
    assert not check_chosen_size("5", 10, ratio=2, chosen_mm={"l": 300, "h": 300}).compliant   # h < ℓ 위반


# ---------------------------------------------------------------- 제40조③ pictogram ≥ 30%
def test_pictogram_meets_both():
    r = pictogram_check("1", 250, 187.5)        # 0.75d
    assert r.status == "meets_both"


def test_pictogram_length_vs_area_ambiguity():
    r = pictogram_check("3", 250, 125)          # length 0.5, area 0.25
    assert r.meets_length_basis and not r.meets_area_basis and r.status == "review_required"


def test_pictogram_boundary_30_percent():
    r = pictogram_check("4", 1000, 300)
    assert r.meets_length_basis is True and r.length_ratio == Decimal("0.3")


def test_pictogram_invalid():
    with pytest.raises(DimensionError):
        pictogram_check("1", 100, 120)
    with pytest.raises(DimensionError):
        pictogram_check("1", 0, 10)
    with pytest.raises(DimensionError):
        pictogram_check("5", 100, 50)
