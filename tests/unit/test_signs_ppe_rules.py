"""Sign selection, PPE review, rule-data invariants, blueprint cross-check."""
import copy
import json
from pathlib import Path

import pytest

from app.rules_engine.classify import classify
from app.rules_engine.loader import RULE_FILES, RULES_DIR, validate_rules
from app.rules_engine.ppe import review_ppe
from app.rules_engine.signs import select_signs
from tests.conftest import comp, ev, liquid

ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------- PPE
def test_ppe_categories_and_signs(rules):
    s8 = [ev("보안경 또는 고글을 착용할 것", section=8), ev("내화학장갑(니트릴) 착용", section=8),
          ev("유기가스용 방독마스크", section=8)]
    r = review_ppe(s8, rules)
    got = {i.category: i.linked_sign_no for i in r.items}
    assert got == {"eye": 301, "hand": 308, "respiratory_gas": 302}
    assert all(i.status == "msds_stated" for i in r.items)
    assert any("투과시간" in n for i in r.items if i.category == "hand" for n in i.review_notes)


def test_ppe_not_provided(rules):
    r = review_ppe(None, rules)
    assert not r.section8_provided and all(i.status == "not_provided" for i in r.items)


def test_ppe_english_word_boundary(rules):
    r = review_ppe([ev("Wear protective gloves. Use in a well-ventilated area.", section=8)], rules)
    cats = {i.category for i in r.items}
    assert "hand" in cats and "engineering" in cats
    assert "respiratory_particulate" not in cats


# ---------------------------------------------------------------- signs
def test_sign_selection_flammable(rules):
    p = liquid(fp=-18, bp=56, ait=465, h_codes=["H225", "H319"])
    signs = select_signs(classify(p, rules), rules=rules)
    nos = [s.sign_no for s in signs]
    assert 201 in nos and 107 in nos and 106 in nos
    assert all(s.sign_system == "osh_safety_sign" for s in signs)
    s106 = next(s for s in signs if s.sign_no == 106)
    assert any("비어 있거나" in a for a in s106.additional_checks)   # 106 example blank in 별표 7


def test_sign_selection_gas_215_review(rules):
    from app.rules_engine.facts import ProductFacts
    p = ProductFacts(product_key="n2", name="질소", physical_state="gas", h_codes=["H280"])
    signs = select_signs(classify(p, rules), rules=rules)
    s = next(s for s in signs if s.sign_no == 215)
    assert s.review_required and s.candidate_type == "conditional_candidate"
    assert s.requires_conditions and "GHS04" in s.related_but_distinct
    assert "전용" in " ".join(s.additional_checks)   # explicitly says it is NOT a dedicated gas sign


def test_sign_selection_with_ppe(rules):
    p = liquid(fp=100, bp=300, ait=400, h_codes=["H314"], components=[comp("황산", "7664-93-9", 96)])
    ppe = review_ppe([ev("보안면 착용", section=8), ev("보호장갑", section=8)], rules)
    nos = {s.sign_no for s in select_signs(classify(p, rules), ppe, rules)}
    assert {205, 304, 308} <= nos


def test_no_ghs_pictogram_emitted_as_osh_sign(rules):
    p = liquid(fp=-18, bp=56, ait=465, h_codes=["H225"])
    for s in select_signs(classify(p, rules), rules=rules):
        assert not str(s.sign_no).startswith("GHS")


# ---------------------------------------------------------------- rule data invariants
def _raw():
    return {n: json.loads((RULES_DIR / f"{n}.json").read_text(encoding="utf-8")) for n in RULE_FILES}


def test_rules_load_clean(rules):
    assert validate_rules(_raw()) == []


def test_unverified_executable_rule_rejected():
    d = _raw()
    d["dangerous_goods"]["rules"][0]["verification"] = "unverified"
    assert any("must be verified" in e for e in validate_rules(d))


def test_invalid_operator_rejected():
    d = _raw()
    d["dangerous_goods"]["rules"][2]["conditions"]["all"][0]["op"] = "approx"
    assert any("invalid op" in e for e in validate_rules(d))


def test_screening_cap_enforced():
    d = _raw()
    d["storage_compatibility"]["screening_rules"]["max_result"] = "conflict_detected"
    assert validate_rules(d)


def test_transport_flag_enforced():
    d = _raw()
    d["transport_compatibility"]["do_not_use_for_storage"] = False
    assert validate_rules(d)


def test_sign_count_and_systems(rules):
    signs = rules["safety_signs"]["signs"]
    assert len(signs) == 43
    cats = {}
    for s in signs:
        cats[s["category"]] = cats.get(s["category"], 0) + 1
    assert cats == {"prohibition": 8, "warning": 15, "mandatory": 9, "guidance": 8, "restricted_entry": 3}


def test_unresolved_place_examples_marked(rules):
    st = {s["sign_no"]: s["place_example_status"] for s in rules["safety_signs"]["signs"]}
    assert st[106] == "blank_in_source"
    assert all(st[n] == "unverified" for n in range(403, 409))


# ---------------------------------------------------------------- blueprint cross-check (private, optional)
STAGING = ROOT / "sources" / "derived" / "blueprint_staging.json"


@pytest.mark.skipif(not STAGING.exists(), reason="private blueprint staging not present")
def test_blueprint_dq_values_match_official(rules):
    bp = json.loads(STAGING.read_text(encoding="utf-8"))
    for cls in (1, 2, 3, 4, 6):
        bp_vals = sorted((r["qty"]["value"], r["qty"]["unit"]) for r in bp["A_rows"] if r["class"] == cls and r["qty"])
        off = []
        for it in rules["dangerous_goods"]["items"]:
            if it["class"] != cls:
                continue
            dq = it["dq"]
            if "value" in dq:
                off.append((dq["value"], dq["unit"]))
            elif "by_solubility" in dq:
                off += [(v["value"], v["unit"]) for v in dq["by_solubility"].values()]
        # every blueprint value must exist in the official set (blueprint may merge/split rows)
        missing = [v for v in bp_vals if v not in off]
        assert not missing, f"class {cls}: blueprint values not in official rules: {missing}"


@pytest.mark.skipif(not STAGING.exists(), reason="private blueprint staging not present")
def test_blueprint_transport_pairs_match_official(rules):
    bp = json.loads(STAGING.read_text(encoding="utf-8"))
    assert sorted(map(tuple, bp["transport_ok"])) == sorted(map(tuple, rules["transport_compatibility"]["allowed_pairs"]))


def test_214_and_302_have_separate_evidence(rules):
    # S06: carcinogen → 214 only; 302 only from SDS 제8항 respiratory statement
    p = liquid(fp=100, bp=300, ait=400, h_codes=["H350"])
    nos = {s.sign_no for s in select_signs(classify(p, rules), rules=rules)}
    assert 214 in nos and 302 not in nos
    ppe = review_ppe([ev("유기가스용 방독마스크 착용", section=8)], rules)
    signs = {s.sign_no: s for s in select_signs(classify(p, rules), ppe, rules)}
    assert any("제8항" in r for r in signs[302].reasons) and not any("제8항" in r for r in signs[214].reasons)
