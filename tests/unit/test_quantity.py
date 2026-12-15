"""Total quantity, 지정수량 배수 (시행령 별표 1 values), aggregation (법 제5조제5항)."""
from decimal import Decimal

import pytest

from app.rules_engine.classify import resolve_dq
from app.rules_engine.quantity import aggregate_same_location, dq_multiple, total_quantity
from tests.conftest import R, liquid


def test_total_quantity():
    t = total_quantity(4, "L", 5)
    assert t.total.lo == Decimal(20) and t.total_base.unit == "L"
    t2 = total_quantity("500", "mL", 3)
    assert t2.total_base.lo == Decimal("1.5")


@pytest.mark.parametrize("q,count", [(0, 1), (-1, 1), (1, 0), (1, -2), (1, 1.5), (1, True)])
def test_total_quantity_invalid(q, count):
    with pytest.raises(ValueError):
        total_quantity(q, "L", count)


def test_multiple_same_unit():
    # 제1석유류 비수용성 지정수량 200 L (시행령 별표 1): 20 L -> 0.1배
    m = dq_multiple(total_quantity(4, "L", 5), 200, "L", physical_state="liquid", density_g_per_ml=None)
    assert m.status == "calculated" and m.multiple.lo == Decimal("0.1")


def test_multiple_exactly_one():
    m = dq_multiple(total_quantity(20, "L", 10), 200, "L", physical_state="liquid", density_g_per_ml=None)
    assert m.multiple.lo == Decimal(1)


def test_multiple_needs_density_when_units_differ():
    # 질산 지정수량 300 kg (제6류) — 보유량이 L이면 밀도 필요
    m = dq_multiple(total_quantity(2.5, "L", 4), 300, "kg", physical_state="liquid", density_g_per_ml=None)
    assert m.status == "held" and m.held_reason == "density_missing"
    m2 = dq_multiple(total_quantity(2.5, "L", 4), 300, "kg", physical_state="liquid", density_g_per_ml=R(1.5))
    assert m2.status == "calculated" and m2.multiple.lo == Decimal("0.05")


def test_gas_conversion_held():
    m = dq_multiple(total_quantity(47, "L", 1), 300, "kg", physical_state="gas", density_g_per_ml=R(0.001))
    assert m.status == "held" and m.held_reason == "gas_conversion_conditions_missing"


def test_density_range_gives_multiple_range():
    m = dq_multiple(total_quantity(100, "kg", 1), 200, "L", physical_state="liquid", density_g_per_ml=R(0.8, 1.0))
    assert m.multiple.lo == Decimal("0.5") and m.multiple.hi == Decimal("0.625")


def test_aggregation_same_location():
    a = dq_multiple(total_quantity(100, "L", 1), 200, "L", physical_state="liquid", density_g_per_ml=None)  # 0.5
    b = dq_multiple(total_quantity(200, "L", 1), 400, "L", physical_state="liquid", density_g_per_ml=None)  # 0.5
    agg = aggregate_same_location([a, b])
    assert agg.sum_multiple.lo == Decimal(1) and agg.at_or_above_dq is True and agg.rule_id == "DG-AGG-01"
    c = dq_multiple(total_quantity(99, "L", 1), 200, "L", physical_state="liquid", density_g_per_ml=None)
    assert aggregate_same_location([c, b]).at_or_above_dq is False


def test_aggregation_with_held_item_is_partial():
    a = dq_multiple(total_quantity(100, "L", 1), 200, "L", physical_state="liquid", density_g_per_ml=None)
    held = dq_multiple(total_quantity(1, "L", 1), 300, "kg", physical_state="liquid", density_g_per_ml=None, item_id="X")
    agg = aggregate_same_location([a, held])
    assert agg.status == "partial" and agg.at_or_above_dq is None and agg.held_items == ["X"]


def test_resolve_dq_solubility_unconfirmed_gives_both(rules):
    opts, held = resolve_dq("DG-4-02", liquid(), rules)
    assert held == "solubility_not_confirmed"
    assert sorted(o.value for o in opts) == [Decimal(200), Decimal(400)]
    opts2, held2 = resolve_dq("DG-4-02", liquid(water_soluble_confirmed=True), rules)
    assert held2 is None and opts2[0].value == Decimal(400)


def test_resolve_dq_class5_by_type(rules):
    opts, held = resolve_dq("DG-5-ALL", liquid(), rules)
    assert held == "class5_type_unknown" and {o.value for o in opts} == {Decimal(10), Decimal(100)}
    p = liquid(hazmat_class5_type="type_2")
    assert resolve_dq("DG-5-ALL", p, rules)[0][0].value == Decimal(100)


def test_resolve_dq_fixed(rules):
    opts, held = resolve_dq("DG-4-03", liquid(), rules)  # 알코올류 400 L
    assert held is None and opts[0].value == Decimal(400) and opts[0].unit == "L"
