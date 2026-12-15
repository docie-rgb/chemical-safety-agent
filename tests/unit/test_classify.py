"""Classification candidates. Expected values come from 시행령 별표 1 (비고 12~16) and
안전보건규칙 별표 1 제4호·제6호·제7호 (sources L4/L3), not from an LLM."""
import pytest

from app.rules_engine.classify import classify
from app.rules_engine.facts import ProductFacts, ToxDatum
from tests.conftest import R, comp, ev, liquid


def hz(res, status=None):
    return [c for c in res.kr_hazmat if c.rule_id and (status is None or c.status == status)]


def labels(cands):
    return {c.rule_id: c.status for c in cands if c.rule_id}


# ---------------------------------------------------------------- 제4류 boundaries (비고 12~16)
@pytest.mark.parametrize("fp,expected_rule", [
    (20.9, "DG-R-4-P1"),   # 21 미만
    (21, "DG-R-4-P2"),     # 21 이상 70 미만
    (69.9, "DG-R-4-P2"),
    (70, "DG-R-4-P3"),     # 70 이상 200 미만
    (199.9, "DG-R-4-P3"),
    (200, "DG-R-4-P4"),    # 200 이상 250 미만
    (249.9, "DG-R-4-P4"),
])
def test_petroleum_boundaries(rules, fp, expected_rule):
    r = classify(liquid(fp=fp, bp=150, ait=400), rules)
    assert labels(r.kr_hazmat).get(expected_rule) == "met"
    assert len(hz(r)) == 1


def test_flash_point_250_not_class4(rules):
    r = classify(liquid(fp=250, bp=300, ait=400), rules)
    assert not any(c.status == "met" for c in r.kr_hazmat)


def test_special_flammable_by_autoignition(rules):
    r = classify(liquid(fp=-30, bp=46, ait=100), rules)   # 발화점 100℃ 이하
    assert labels(r.kr_hazmat) == {"DG-R-4-SPECIAL": "met"}


def test_special_flammable_by_fp_and_bp(rules):
    r = classify(liquid(fp=-20, bp=40, ait=400), rules)   # 인화점 -20 이하 & 비점 40 이하
    assert labels(r.kr_hazmat) == {"DG-R-4-SPECIAL": "met"}


def test_not_special_when_bp_above_40(rules):
    r = classify(liquid(fp=-20, bp=40.1, ait=400), rules)
    assert labels(r.kr_hazmat) == {"DG-R-4-P1": "met"}


def test_petroleum_review_when_special_undecidable(rules):
    # 발화점 미확인, 비점 미확인 → 특수인화물 배제 불가 → 제1석유류는 review_required
    r = classify(liquid(fp=-18), rules)
    c = [c for c in r.kr_hazmat if c.rule_id == "DG-R-4-P1"][0]
    assert c.status == "review_required" and "auto_ignition_c" in c.missing


def test_missing_flash_point_is_insufficient(rules):
    r = classify(liquid(bp=100, ait=400), rules)
    assert any(c.status == "insufficient_data" and "flash_point_c" in c.missing for c in r.kr_hazmat)
    assert not any(c.status == "met" for c in r.kr_hazmat)


def test_flash_point_range_straddling_boundary(rules):
    r = classify(liquid(fp=(18, 24), bp=150, ait=400), rules)
    assert not any(c.status == "met" for c in r.kr_hazmat)
    assert any(c.status == "insufficient_data" for c in r.kr_hazmat)


def test_physical_state_unknown(rules):
    p = ProductFacts(product_key="x", name="x", flash_point_c=R(10))
    r = classify(p, rules)
    assert any(c.status == "insufficient_data" and "physical_state" in c.missing for c in r.kr_hazmat)


# ---------------------------------------------------------------- 알코올류 (비고 14)
def test_alcohol_60wt_or_more(rules):
    p = liquid(fp=13, bp=78, ait=363, components=[comp("에탄올", "64-17-5", 70), comp("물", "7732-18-5", 30)])
    r = classify(p, rules)
    assert labels(r.kr_hazmat) == {"DG-R-4-ALCOHOL": "review_required"}


def test_alcohol_below_60wt_falls_to_petroleum(rules):
    p = liquid(fp=24, bp=80, ait=400, components=[comp("에탄올", "64-17-5", 50), comp("물", "7732-18-5", 50)])
    r = classify(p, rules)
    assert labels(r.kr_hazmat) == {"DG-R-4-P2": "met"}


def test_alcohol_range_straddling_60(rules):
    p = liquid(fp=15, bp=80, ait=400, components=[comp("에탄올", "64-17-5", 50, 70)])
    r = classify(p, rules)
    assert labels(r.kr_hazmat).get("DG-R-4-ALCOHOL") == "insufficient_data"


def test_alcohol_volume_percent_not_used_as_weight(rules):
    p = liquid(fp=13, bp=78, ait=400, components=[comp("에탄올", "64-17-5", 70, unit="vol%")])
    r = classify(p, rules)
    assert labels(r.kr_hazmat).get("DG-R-4-ALCOHOL") == "insufficient_data"


# ---------------------------------------------------------------- 제6류 (비고 22, 23)
@pytest.mark.parametrize("conc,expected", [(36, "met"), (35.9, None), ((30, 40), "insufficient_data"), (None, "insufficient_data")])
def test_hydrogen_peroxide_36wt(rules, conc, expected):
    c = comp("과산화수소", "7722-84-1", *(conc if isinstance(conc, tuple) else (conc,)))
    p = liquid(fp=None, components=[c])
    r = classify(p, rules)
    assert labels(r.kr_hazmat).get("DG-R-6-H2O2") == expected


@pytest.mark.parametrize("sg,expected", [(1.49, "met"), (1.48, None), (None, "insufficient_data")])
def test_nitric_acid_specific_gravity(rules, sg, expected):
    p = liquid(components=[comp("질산", "7697-37-2", 70)], specific_gravity=None if sg is None else R(sg))
    r = classify(p, rules)
    assert labels(r.kr_hazmat).get("DG-R-6-HNO3") == expected


# ---------------------------------------------------------------- 안전보건규칙 별표 1 제4호 (인화성 액체)
@pytest.mark.parametrize("fp,bp,expected", [
    (22.9, 35, "OSH-R-4A"),   # 인화점 23 미만 & 초기끓는점 35 이하
    (22.9, 35.1, "OSH-R-4B"),  # 35 초과
    (23, 100, "OSH-R-4C"),    # 23 이상 60 이하
    (60, 100, "OSH-R-4C"),
])
def test_osh_flammable_liquid(rules, fp, bp, expected):
    r = classify(liquid(fp=fp, bp=bp, ait=400), rules)
    assert labels(r.kr_osh).get(expected) == "met"


def test_osh_flash_point_above_60_not_flammable(rules):
    r = classify(liquid(fp=60.1, bp=100, ait=400), rules)
    assert not any(c.category_id == "OSH-4" for c in r.kr_osh)


def test_osh_missing_bp_insufficient(rules):
    r = classify(liquid(fp=10, ait=400), rules)
    c = [c for c in r.kr_osh if c.category_id == "OSH-4"][0]
    assert c.status == "insufficient_data" and "boiling_point_c" in c.missing


# ---------------------------------------------------------------- 제6호 부식성, 제7호 급성 독성
def test_corrosive_clearly_above_is_met_with_unit_note(rules):
    # S04 correction: 96~98 wt% vs 20% threshold → met; unit ambiguity recorded, not a legal interpretation
    p = liquid(components=[comp("황산", "7664-93-9", 96, 98)])
    c = [c for c in classify(p, rules).kr_osh if c.rule_id == "OSH-R-6A1"][0]
    assert c.status == "met"
    assert c.concentration_as_written == "황산 96~98 wt%"
    assert any("미명시" in r for r in c.review_reasons)


@pytest.mark.parametrize("lo,hi,unit,expected", [
    (25, None, "wt%", "review_required"),     # near above (20 ≤ x < 30)
    (15, None, "wt%", "review_required"),     # near below (13.3 ≤ x < 20)
    (10, None, "wt%", None),                  # clearly below
    (15, 25, "wt%", "review_required"),       # crossing
    (96, None, "mol%", "review_required"),    # ambiguous unit
    (96, None, "%", "met"),                   # bare % as written
])
def test_corrosive_concentration_tiers(rules, lo, hi, unit, expected):
    p = liquid(components=[comp("황산", "7664-93-9", lo, hi, unit=unit)])
    assert labels(classify(p, rules).kr_osh).get("OSH-R-6A1") == expected


def test_corrosive_missing_concentration(rules):
    p = liquid(components=[comp("황산", "7664-93-9")])
    assert labels(classify(p, rules).kr_osh).get("OSH-R-6A1") == "insufficient_data"


def test_ghs_corrosivity_separate_from_osh(rules):
    p = liquid(h_codes=["H314", "H290"], components=[comp("황산", "7664-93-9", 10)])
    r = classify(p, rules)
    assert r.ghs_flags["skin_corrosion_H314"] is True
    assert "OSH-R-6A1" not in labels(r.kr_osh)       # GHS corrosive ≠ 별표 1 candidate


def test_h2o2_below_threshold_not_called_harmless(rules):
    p = liquid(h_codes=["H271"], components=[comp("과산화수소", "7722-84-1", 35)], not_applicable_fields=["flash_point_c"])
    r = classify(p, rules)
    assert "DG-R-6-H2O2" not in labels(r.kr_hazmat)
    assert any("무해하다는 뜻이 아님" in n for n in r.notes)
    assert r.ghs_flags["oxidizer_H270_H272"]


def test_corrosive_base_below_40(rules):
    p = liquid(components=[comp("수산화나트륨", "1310-73-2", 25)])
    assert "OSH-R-6B" not in labels(classify(p, rules).kr_osh)


@pytest.mark.parametrize("val,species,expected", [(300, "rat", "met"), (301, "rat", None), (200, "mouse", None), (200, None, "insufficient_data")])
def test_oral_toxicity(rules, val, species, expected):
    p = liquid(tox=[ToxDatum(route="oral", species=species, value_mg_per_kg=R(val))])
    assert labels(classify(p, rules).kr_osh).get("OSH-R-7-ORAL") == expected


def test_gas_toxicity_requires_4h(rules):
    p = ProductFacts(product_key="g", name="g", physical_state="gas",
                     tox=[ToxDatum(route="inhalation_gas", species="rat", duration_h=1, value_ppm=R(1000))])
    assert "OSH-R-7-GAS" not in labels(classify(p, rules).kr_osh)
    p.tox[0].duration_h = 4
    assert labels(classify(p, rules).kr_osh).get("OSH-R-7-GAS") == "met"


def test_systems_kept_separate(rules):
    p = liquid(fp=-18, bp=56, ait=465, h_codes=["H225", "H319", "H336"])
    r = classify(p, rules)
    assert r.ghs_h_codes == ["H225", "H319", "H336"]
    assert all(c.system == "kr_hazmat" for c in r.kr_hazmat)
    assert all(c.system == "kr_osh" for c in r.kr_osh)


def test_sds_section15_statement_is_not_conclusion(rules):
    p = liquid(fp=-18, bp=56, ait=465, sds_hazmat_statement=ev("제4류 제1석유류(수용성)", section=15))
    r = classify(p, rules)
    s = [c for c in r.kr_hazmat if c.label.startswith("SDS 제15항")]
    assert s and s[0].status == "review_required"


def test_flash_point_not_applicable_vs_missing(rules):
    """'해당 없음' (not applicable) differs from '자료 없음' (missing → insufficient_data)."""
    na = liquid(components=[comp("과산화수소", "7722-84-1", 50)], not_applicable_fields=["flash_point_c"])
    r = classify(na, rules)
    assert labels(r.kr_hazmat) == {"DG-R-6-H2O2": "met"}
    assert not any(c.status == "insufficient_data" for c in r.kr_hazmat + r.kr_osh)
    assert any("해당 없음" in n for n in r.notes)
    missing = liquid(components=[comp("과산화수소", "7722-84-1", 50)])
    assert any(c.status == "insufficient_data" for c in classify(missing, rules).kr_hazmat)
