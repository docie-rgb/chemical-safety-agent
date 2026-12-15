"""Storage compatibility: bidirectional SDS evidence, licensed-facility statutory rule,
screening cap, missing data, no-conflict wording; transport table separation."""
import pytest

from app.rules_engine.compatibility import (
    NO_CONFLICT_DISCLAIMER, LocationInfo, hazard_groups, review_location, transport_compatible,
)
from app.rules_engine.facts import ProductFacts
from tests.conftest import R, comp, ev

CAB = LocationInfo(location_id="L1", name="일반 시약장", facility_type="general_reagent_cabinet")
FLAM = LocationInfo(location_id="L2", name="인화성 캐비닛", facility_type="flammable_cabinet")
LICENSED = LocationInfo(location_id="L9", name="옥내저장소", facility_type="hazmat_indoor_storage", licensed_hazmat_facility=True)
UNKNOWN_LIC = LocationInfo(location_id="L8", name="옥내저장소?", facility_type="hazmat_indoor_storage")


def P(name, h=(), comps=(), incompat=None, ph=None, **kw):
    return ProductFacts(product_key=name, name=name, h_codes=list(h), components=list(comps), ph=ph,
                        incompatible_materials=incompat, fictional=True, **kw)


acetone = P("아세톤", ["H225"], [comp("아세톤", "67-64-1", 99)], [ev("강산화제, 강산, 강염기")])
h2o2 = P("과산화수소 35%", ["H271", "H302", "H318"], [comp("과산화수소", "7722-84-1", 35), comp("물", "7732-18-5", 65)],
         [ev("가연성 물질, 금속, 환원제")])
naoh = P("수산화나트륨 용액", ["H290", "H314"], [comp("수산화나트륨", "1310-73-2", 25), comp("물", "7732-18-5", 75)],
         [ev("산류, 금속")], ph=R(14))
nacl = P("염화나트륨", [], [comp("염화나트륨", "7647-14-5", 100)], [])


def test_hazard_groups(rules):
    assert hazard_groups(acetone, rules) == {"flammable"}
    assert {"oxidizer", "aqueous"} <= hazard_groups(h2o2, rules)
    assert {"base", "corrosive", "aqueous"} <= hazard_groups(naoh, rules)


def test_conflict_detected_from_incoming_sds(rules):
    r = review_location(h2o2, [acetone], FLAM, rules=rules)
    pair = r.pairs[0]
    assert pair.result == "conflict_detected"
    f = [f for f in pair.findings if f.kind == "sds_evidence" and f.direction == "incoming_sds"]
    assert f and f[0].sds_evidence.text == "가연성 물질, 금속, 환원제"


def test_conflict_detected_from_existing_sds(rules):
    # 반대 방향: 기존 아세톤 SDS가 '강산화제'를 피해야 할 물질로 기재
    r = review_location(h2o2, [acetone], FLAM, rules=rules)
    assert any(f.direction == "existing_sds" and f.hazard_category == "oxidizer" for f in r.pairs[0].findings)


def test_bidirectional_symmetry(rules):
    a = review_location(h2o2, [acetone], FLAM, rules=rules).pairs[0]
    b = review_location(acetone, [h2o2], FLAM, rules=rules).pairs[0]
    assert a.result == b.result == "conflict_detected"


def test_screening_only_caps_at_conditional_review(rules):
    ox = P("산화제X", ["H272"], [], [])        # SDS 제10항: 명시 없음(빈 목록)
    fl = P("인화성Y", ["H226"], [], [])
    pair = review_location(ox, [fl], CAB, rules=rules).pairs[0]
    assert pair.result == "conditional_review"
    assert all(f.result != "conflict_detected" for f in pair.findings if f.kind == "screening_rule")


def test_missing_section10_is_insufficient(rules):
    a = P("A", [], [], None)
    b = P("B", [], [], [])
    pair = review_location(a, [b], CAB, rules=rules).pairs[0]
    assert pair.result == "insufficient_data" and pair.missing_information


def test_no_conflict_has_disclaimer_not_safe(rules):
    pair = review_location(nacl, [P("황산나트륨", [], [comp("황산나트륨", "7757-82-6", 100)], [])], CAB, rules=rules).pairs[0]
    assert pair.result == "no_conflict_detected"
    assert pair.disclaimer == NO_CONFLICT_DISCLAIMER
    assert "안전" in pair.disclaimer and "증명하지 않" in pair.disclaimer


def test_term_exclusion_acid_vs_oxidizer(rules):
    # '산화제'에 들어 있는 '산'을 산류로 오인하지 않아야 함
    ox_only = P("X", [], [], [ev("산화제")])
    acid = P("염산", ["H314"], [comp("염화수소", "7647-01-0", 35)], [])
    pair = review_location(ox_only, [acid], CAB, rules=rules).pairs[0]
    assert not any(f.kind == "sds_evidence" and f.hazard_category == "acid" for f in pair.findings)


def test_statutory_rule_only_for_licensed_facility(rules):
    classes = {"아세톤": {4}, "과산화수소 35%": {6}}
    lic = review_location(h2o2, [acetone], LICENSED, hazmat_classes=classes, rules=rules).pairs[0]
    st = [f for f in lic.findings if f.kind == "statutory_rule"]
    assert st[0].result == "conflict_detected" and st[0].regulatory_applicability == "applicable"
    cab = review_location(h2o2, [acetone], CAB, hazmat_classes=classes, rules=rules).pairs[0]
    st2 = [f for f in cab.findings if f.kind == "statutory_rule"]
    assert st2[0].regulatory_applicability == "reference_only"


def test_statutory_exception_pair_conditional(rules):
    # 별표 18 Ⅲ.2 라목: 제2류 인화성고체 + 제4류 → 예외 가능 → 사용자 확인
    s = P("고체연료", ["H228"], [], [])
    l = P("등유", ["H226"], [], [])
    pair = review_location(s, [l], LICENSED, hazmat_classes={"고체연료": {2}, "등유": {4}}, rules=rules).pairs[0]
    st = [f for f in pair.findings if f.kind == "statutory_rule"][0]
    assert st.result == "conditional_review"


def test_unknown_license_status_requires_review(rules):
    pair = review_location(h2o2, [acetone], UNKNOWN_LIC, hazmat_classes={"아세톤": {4}, "과산화수소 35%": {6}}, rules=rules).pairs[0]
    st = [f for f in pair.findings if f.kind == "statutory_rule"][0]
    assert st.regulatory_applicability == "unknown" and st.result == "conditional_review"


def test_facility_mismatch(rules):
    r = review_location(h2o2, [], FLAM, rules=rules)
    assert r.overall == "conditional_review"
    assert any(f.kind == "facility" for f in r.location_findings)


def test_unknown_facility_type(rules):
    r = review_location(nacl, [], LocationInfo(location_id="z", name="z", facility_type="unknown_type"), rules=rules)
    assert r.overall == "insufficient_data"


def test_confidential_component_not_matched(rules):
    secret = P("S", [], [comp("영업비밀", None, None).model_copy(update={"confidential": True})], [])
    a = P("A", [], [], [ev("영업비밀")])
    pair = review_location(a, [secret], CAB, rules=rules).pairs[0]
    assert not any(f.kind == "sds_evidence" for f in pair.findings)


# ---------------------------------------------------------------- transport (별표 19 부표 2)
@pytest.mark.parametrize("a,b,ok", [(1, 6, True), (2, 4, True), (2, 5, True), (3, 4, True), (4, 5, True),
                                    (1, 4, False), (6, 4, False), (3, 5, False), (5, 6, False)])
def test_transport_matrix(rules, a, b, ok):
    r = transport_compatible(a, b, rules)
    assert (r["result"] == "allowed") is ok and r["transport_only"] is True
    assert transport_compatible(b, a, rules)["result"] == r["result"]


def test_transport_not_used_by_storage_review(rules):
    # 운반 허용 쌍(4,5)이라도 허가 저장소에서는 유별 다른 위험물 동일 저장 금지(예외 바목 한정)
    a = P("A4", ["H225"], [], [])
    b = P("B5", ["H241"], [], [])
    pair = review_location(a, [b], LICENSED, hazmat_classes={"A4": {4}, "B5": {5}}, rules=rules).pairs[0]
    assert any(f.kind == "statutory_rule" and f.result in ("conflict_detected", "conditional_review") for f in pair.findings)


# ---------------------------------------------------------------- pH correction (assumption 5)
def test_ph_alone_does_not_create_acid_or_base_group(rules):
    x = P("미상 세정제", [], [comp("성분X", "7647-14-5", 10)], [], ph=R(1))
    y = P("미상 알칼리 세정제", [], [comp("성분Y", "7757-82-6", 10)], [], ph=R(13))
    assert "acid" not in hazard_groups(x, rules) and "base" not in hazard_groups(y, rules)


def test_extreme_ph_pair_is_screening_only(rules):
    x = P("X", [], [comp("성분X", "7647-14-5", 10)], [], ph=R(1))
    y = P("Y", [], [comp("성분Y", "7757-82-6", 10)], [], ph=R(13))
    pair = review_location(x, [y], CAB, rules=rules).pairs[0]
    f = [f for f in pair.findings if f.rule_id == "SCR-PH"]
    assert f and f[0].result == "conditional_review" and pair.result == "conditional_review"


def test_ph_not_used_for_osh_corrosive(rules):
    from app.rules_engine.classify import classify
    x = P("X", [], [comp("성분X", "7647-14-5", 10)], [], ph=R(0.5), physical_state="liquid")
    assert not any(c.category_id == "OSH-6" for c in classify(x, rules).kr_osh)


def test_overall_keeps_all_findings_S05(rules):
    hcl = P("염산", ["H290", "H314"], [comp("염화수소", "7647-01-0", 35)], [ev("강염기, 금속")])
    acid_cab = LocationInfo(location_id="A", name="산 캐비닛", facility_type="acid_cabinet")
    r = review_location(naoh, [hcl], acid_cab, rules=rules)
    assert r.overall == "conflict_detected"
    assert r.pairs[0].result == "conflict_detected"
    assert any(f.kind == "facility" and f.result == "conditional_review" for f in r.location_findings)
