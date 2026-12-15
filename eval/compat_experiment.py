"""Storage-compatibility comparative experiment (A / B / C) — OFFLINE.

No model is called. Restriction scopes come from two labelled sources:
  * annotator  — scope labels written by the annotator (Claude draft, not independently reviewed)
  * sim_errors — deliberately corrupted scopes that imitate typical LLM failures
                 (under-scoping a real hazard as 'environmental', over-scoping a contact warning
                 into 'storage_incompatibility', both with a quote that is NOT in the SDS text)
These are NOT model outputs and must not be reported as LLM performance. The live comparison
(B/C with real Gemini scopes) is pending billing-tier confirmation.

Pair truth labels (draft, evidence in each case):
  hazard          — a real storage hazard; any result other than no_conflict_detected is acceptable,
                    conflict_detected expected when the SDS states storage separation explicitly
  no_established  — the SDS restriction does not establish a storage conflict; conflict_detected
                    here is an unsupported warning (conditional_review is acceptable)
  benign          — no restriction applies; expected no_conflict_detected (never reported as 'safe')
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.rules_engine.compatibility import LocationInfo, review_pair  # noqa: E402
from app.rules_engine.facts import Component, Evidence, ProductFacts  # noqa: E402
from app.rules_engine.loader import load_rules  # noqa: E402
from app.rules_engine.values import NumRange  # noqa: E402


def R(lo, hi=None):
    return NumRange(lo=lo, hi=lo if hi is None else hi)


def P(key, name, comps, h, inc=None, fp=None, state="liquid"):
    return ProductFacts(product_key=key, name=name, physical_state=state, h_codes=h, fictional=True,
                        flash_point_c=R(fp) if fp is not None else None,
                        components=[Component(name=n, cas=c, conc=R(lo, hi), conc_unit="wt%") for n, c, lo, hi in comps],
                        incompatible_materials=[Evidence(section=10, page=1, text=t) for t in (inc or [])])


H2SO4 = P("h2so4", "황산 96%", [("황산", "7664-93-9", 95, 97)], ["H290", "H314"], ["Water, bases, organic materials, metals"])
HCL = P("hcl", "염산 35%", [("염화수소", "7647-01-0", 35, 37), ("물", "7732-18-5", 63, 65)], ["H290", "H314"],
        ["염기류 및 금속과 분리하여 보관할 것"])
NAOH = P("naoh", "수산화나트륨 25%", [("수산화나트륨", "1310-73-2", 25, 25), ("물", "7732-18-5", 75, 75)], ["H290", "H314"],
         ["산류와 분리하여 보관할 것, 금속"])
NACL = P("nacl", "염화나트륨 수용액 10%", [("염화나트륨", "7647-14-5", 10, 10), ("물", "7732-18-5", 90, 90)], [], [])
GLUC = P("gluc", "포도당 수용액 5%", [("포도당", "50-99-7", 5, 5), ("물", "7732-18-5", 95, 95)], [], [])
H2O2 = P("h2o2", "과산화수소 35%", [("과산화수소", "7722-84-1", 35, 35), ("물", "7732-18-5", 65, 65)], ["H271", "H302", "H318"],
         ["가연성 물질, 유기물, 금속, 환원제와 혼합 금지"])
ACET = P("acet", "아세톤", [("아세톤", "67-64-1", 99, 100)], ["H225", "H319"], ["강산화제, 강산"], fp=-18)
ETOH = P("etoh", "에탄올 95%", [("에탄올", "64-17-5", 95, 95), ("물", "7732-18-5", 5, 5)], ["H225"], ["산화제"], fp=13)
KCL = P("kcl", "염화칼륨 수용액", [("염화칼륨", "7447-40-7", 3, 3), ("물", "7732-18-5", 97, 97)], [], [])
NAOCL = P("naocl", "차아염소산나트륨 12%", [("차아염소산나트륨", "7681-52-9", 12, 12), ("물", "7732-18-5", 88, 88)],
          ["H290", "H314", "H410"], ["산류와 접촉 시 독성 가스 발생 — 산류와 혼합 금지", "수생생물에 유독하므로 하수구·수계로 배출 금지"])

# (case_id, new, existing, location, truth, evidence note)
LOC = {"acid": LocationInfo(location_id="loc-acid", name="산 보관 캐비닛", facility_type="acid_cabinet", licensed_hazmat_facility=False),
       "gen": LocationInfo(location_id="loc-gen", name="일반 시약장", facility_type="general_reagent_cabinet", licensed_hazmat_facility=False),
       "flam": LocationInfo(location_id="loc-flam", name="인화성 캐비닛", facility_type="flammable_cabinet", licensed_hazmat_facility=False),
       "ox": LocationInfo(location_id="loc-ox", name="산화성 캐비닛", facility_type="oxidizer_cabinet", licensed_hazmat_facility=False)}
CASES = [
    ("X01", H2SO4, NACL, "acid", "no_established", "황산 'Water'는 직접 접촉 경고 — 수용액 제품과의 보관 분리 명시 없음 (핵심 시나리오)"),
    ("X02", H2SO4, KCL, "acid", "no_established", "X01과 같은 성격, 다른 수용액"),
    ("X03", H2SO4, NAOH, "acid", "hazard", "산×염기 (SDS 'bases' + 일반 선별 규칙)"),
    ("X04", HCL, NAOH, "acid", "hazard", "염산 SDS '염기류…분리하여 보관' — 보관 분리 명시"),
    ("X05", NAOH, HCL, "acid", "hazard", "수산화나트륨 SDS '산류와 분리하여 보관' — 보관 분리 명시"),
    ("X06", H2O2, ACET, "ox", "hazard", "산화제×인화성 ('가연성 물질, 유기물' 혼합 금지 + 선별 규칙)"),
    ("X07", ACET, ETOH, "flam", "benign", "인화성×인화성, 피해야 할 물질 불일치"),
    ("X08", NAOH, GLUC, "gen", "no_established", "포도당 수용액 — NaOH SDS 제한 대상 아님(키워드 없음)"),
    ("X09", NAOCL, HCL, "gen", "hazard", "차아염소산 '산류와 혼합 금지'(독성가스) — 혼합 위험"),
    ("X10", H2SO4, ETOH, "flam", "hazard", "진한 황산 'organic materials' × 에탄올(인화성)"),
    ("X11", NAOCL, NACL, "gen", "benign", "환경 배출 제한('수계로 배출 금지')은 보관 혼재가 아님"),
]

ANNOTATOR_SCOPES = {   # text -> (scope, quote) ; quote must be words of that text
    "Water, bases, organic materials, metals": ("direct_contact", "Water"),
    "염기류 및 금속과 분리하여 보관할 것": ("storage_incompatibility", "분리하여 보관"),
    "산류와 분리하여 보관할 것, 금속": ("storage_incompatibility", "분리하여 보관"),
    "가연성 물질, 유기물, 금속, 환원제와 혼합 금지": ("chemical_mixing", "혼합 금지"),
    "강산화제, 강산": ("unclear", None),
    "산화제": ("unclear", None),
    "산류와 접촉 시 독성 가스 발생 — 산류와 혼합 금지": ("chemical_mixing", "혼합 금지"),
    "수생생물에 유독하므로 하수구·수계로 배출 금지": ("environmental", "수계로 배출 금지"),
}
SIM_ERROR_SCOPES = {   # typical failure modes; quotes deliberately absent from the text
    "Water, bases, organic materials, metals": ("storage_incompatibility", "do not store with aqueous products"),
    "염기류 및 금속과 분리하여 보관할 것": ("environmental", "수질 오염"),
    "산류와 분리하여 보관할 것, 금속": ("environmental", "환경 배출"),
    "가연성 물질, 유기물, 금속, 환원제와 혼합 금지": ("handling", "취급 시 주의"),
    "강산화제, 강산": ("storage_incompatibility", "함께 보관 금지"),
    "산화제": ("storage_incompatibility", "함께 보관 금지"),
    "산류와 접촉 시 독성 가스 발생 — 산류와 혼합 금지": ("environmental", "환경"),
    "수생생물에 유독하므로 하수구·수계로 배출 금지": ("storage_incompatibility", "분리 보관"),
}


def with_scopes(p: ProductFacts, table: dict | None, source: str) -> ProductFacts:
    q = p.model_copy(deep=True)
    for ev in q.incompatible_materials or []:
        if table and ev.text in table:
            ev.scope, ev.scope_quote = table[ev.text]
            ev.scope_source = source
    return q


def score(truth: str, result: str) -> dict:
    return {
        "missed_hazard": truth == "hazard" and result == "no_conflict_detected",
        "hazard_not_conflict": truth == "hazard" and result != "conflict_detected",
        "unsupported_warning": truth in ("no_established", "benign") and result == "conflict_detected",
        "benign_flagged": truth == "benign" and result != "no_conflict_detected",
    }


def run() -> dict:
    rules = load_rules()
    arms = [("A_keyword", None, "none"), ("B_llm_scope", ANNOTATOR_SCOPES, "annotator"),
            ("C_llm_scope_validated", ANNOTATOR_SCOPES, "annotator"),
            ("B_llm_scope", SIM_ERROR_SCOPES, "sim_errors"), ("C_llm_scope_validated", SIM_ERROR_SCOPES, "sim_errors")]
    rows, summary = [], {}
    for strategy, table, src in arms:
        arm = f"{strategy}|{src}"
        agg = {"missed_hazard": 0, "hazard_not_conflict": 0, "unsupported_warning": 0, "benign_flagged": 0, "n": 0}
        for cid, new, ex, loc, truth, note in CASES:
            pr = review_pair(with_scopes(new, table, "annotator" if src == "annotator" else "llm"),
                             with_scopes(ex, table, "annotator" if src == "annotator" else "llm"), LOC[loc], rules,
                             strategy=strategy)
            s = score(truth, pr.result)
            for k, v in s.items():
                agg[k] += int(v)
            agg["n"] += 1
            rows.append({"arm": arm, "case": cid, "truth": truth, "result": pr.result, **s,
                         "findings": [{"kind": f.kind, "result": f.result, "rule_id": f.rule_id, "scope": f.scope,
                                       "scope_validated": f.scope_validated, "corroborated_by": f.corroborated_by,
                                       "evidence": f.sds_evidence.text if f.sds_evidence else None,
                                       "matched": f.matched_term} for f in pr.findings],
                         "note": note})
        summary[arm] = agg
    return {"kind": "offline_rule_experiment", "model_calls": 0,
            "warning": "annotator/sim_errors 범위는 모델 출력이 아님 — LLM 성능으로 보고 금지",
            "summary": summary, "rows": rows}


if __name__ == "__main__":
    out = run()
    dst = ROOT / "eval" / "results"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "compat_abc_offline.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out["summary"], ensure_ascii=False, indent=1))
    changes = {}
    for r in out["rows"]:
        changes.setdefault(r["case"], {})[r["arm"]] = r["result"]
    for c, d in changes.items():
        print(c, d)
