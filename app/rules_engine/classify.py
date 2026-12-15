"""Regulatory classification CANDIDATES from verified rules.

Outputs three separate systems, never converted into each other:
- ghs: H-codes as stated in SDS section 2 (pass-through, not re-classified here)
- kr_hazmat: 위험물안전관리법 시행령 별표 1 candidates
- kr_osh: 산업안전보건기준에 관한 규칙 별표 1 candidates

Each candidate has status:
  met              – verified rule conditions satisfied by available data
  insufficient_data – a required input is missing or a range straddles the threshold
  review_required  – identification depends on a test, a named category, an implementation
                     assumption, or an exception the engine does not decide
Rules whose conditions evaluate False produce no candidate (recorded in `evaluated` trace).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .facts import Component, Evidence, ProductFacts
from .loader import load_rules
from .values import NumRange, Tri, compare, evaluate, tri_all

Status = Literal["met", "insufficient_data", "review_required"]


class Candidate(BaseModel):
    system: Literal["kr_hazmat", "kr_osh"]
    rule_id: Optional[str] = None
    item_id: Optional[str] = None
    category_id: Optional[str] = None
    label: str
    status: Status
    basis: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    review_reasons: list[str] = Field(default_factory=list)
    source: str = ""
    hazmat_class: Optional[int] = None
    evidence: list[Evidence] = Field(default_factory=list)
    concentration_as_written: Optional[str] = None


class RuleTrace(BaseModel):
    rule_id: str
    result: Optional[bool]


class ClassificationResult(BaseModel):
    ghs_h_codes: list[str]
    ghs_flags: dict[str, bool] = Field(default_factory=dict)   # GHS (SDS 제2항) — separate from 별표 1
    kr_hazmat: list[Candidate]
    kr_osh: list[Candidate]
    evaluated: list[RuleTrace]
    notes: list[str] = Field(default_factory=list)


def _facts_dict(p: ProductFacts) -> dict:
    return {
        "physical_state": p.physical_state,
        "flash_point_c": p.flash_point_c,
        "boiling_point_c": p.boiling_point_c,
        "auto_ignition_c": p.auto_ignition_c,
        "specific_gravity": p.specific_gravity,
    }


def _missing_fields(cond: dict, facts: dict) -> list[str]:
    out = []
    if "all" in cond or "any" in cond:
        for c in cond.get("all", []) + cond.get("any", []):
            out += _missing_fields(c, facts)
    elif "field" in cond and facts.get(cond["field"]) is None:
        out.append(cond["field"])
    return sorted(set(out))


def _sum_conc(comps: list[Component]) -> tuple[Optional[NumRange], Optional[str], list[str]]:
    """Sum concentrations of identified components. Returns (range, unit, problems)."""
    if not comps:
        return None, None, []
    problems = []
    units = {c.conc_unit for c in comps}
    if any(c.conc is None for c in comps):
        problems.append("함유량 미기재")
        return None, None, problems
    if len(units) > 1:
        problems.append("함유량 단위 혼재")
        return None, None, problems
    lo = sum((c.conc.lo for c in comps), Decimal(0))
    hi = sum((c.conc.hi for c in comps), Decimal(0))
    return NumRange(lo=lo, hi=min(hi, Decimal(100))), units.pop(), problems


def _hazmat(p: ProductFacts, rules: dict, trace: list[RuleTrace], p_notes: list[str]) -> list[Candidate]:
    dg = rules["dangerous_goods"]
    items = {i["item_id"]: i for i in dg["items"]}
    by_id = {r["rule_id"]: r for r in dg["rules"]}
    facts = _facts_dict(p)
    src = f"{dg['law']} (시행 {dg['effective_date']})"
    out: list[Candidate] = []
    notes_na: list[str] = []

    def cand(rule, status, basis=None, missing=None, reasons=None) -> Candidate:
        it = items[rule["item_id"]]
        return Candidate(system="kr_hazmat", rule_id=rule["rule_id"], item_id=rule["item_id"],
                         label=rule["output"]["candidate"], status=status, basis=basis or [rule["op_text"]],
                         missing=missing or [], review_reasons=reasons or [], source=f"{src} {rule['article']}",
                         hazmat_class=it["class"])

    # ---- 제4류 (liquids) ----
    state = p.physical_state
    if state is None:
        out.append(Candidate(system="kr_hazmat", label="제4류 인화성 액체 해당 여부", status="insufficient_data",
                             missing=["physical_state"], source=src, hazmat_class=4,
                             review_reasons=["물리적 상태 미확인 — 인화성 액체·인화성 고체 판정 보류"]))
    elif state == "liquid":
        special = by_id["DG-R-4-SPECIAL"]
        r_special = evaluate(special["conditions"], facts)
        trace.append(RuleTrace(rule_id=special["rule_id"], result=r_special))
        alcohol = by_id["DG-R-4-ALCOHOL"]
        alc_comps = p.component_by_cas(alcohol["identity"]["cas_list"])
        petro_ids = ["DG-R-4-P1", "DG-R-4-P2", "DG-R-4-P3", "DG-R-4-P4"]
        petro = [(by_id[i], evaluate(by_id[i]["conditions"], facts)) for i in petro_ids]
        for r, res in petro:
            trace.append(RuleTrace(rule_id=r["rule_id"], result=res))

        if r_special is True:
            out.append(cand(special, "met"))
        else:
            alc_status: Optional[Candidate] = None
            if alc_comps:
                total, unit, problems = _sum_conc(alc_comps)
                if total is None or unit not in ("wt%",):
                    reasons = problems or [f"함유량 단위 {unit!r} — 법령 기준은 중량퍼센트"]
                    alc_status = cand(alcohol, "insufficient_data", missing=["alcohol_c1c3_total_wt_pct"], reasons=reasons)
                else:
                    res = compare(total, "gte", 60)
                    trace.append(RuleTrace(rule_id=alcohol["rule_id"], result=res))
                    if res is True:
                        alc_status = cand(alcohol, "met", basis=[alcohol["op_text"], f"C1~C3 알코올 합계 {total} wt%"],
                                          reasons=["CAS로 알코올류 식별(구현 가정)", "비고 14 나목 제외조건은 자동 판정 안 함"])
                        alc_status.status = "review_required"
                    elif res is None:
                        alc_status = cand(alcohol, "insufficient_data", reasons=[f"함유량 범위 {total} wt%가 60 wt% 경계를 걸침"])
            if alc_status and alc_status.status in ("met", "review_required"):
                out.append(alc_status)
            else:
                if alc_status:
                    out.append(alc_status)
                met = [(r, res) for r, res in petro if res is True]
                unknown = [(r, res) for r, res in petro if res is None]
                if met:
                    r = met[0][0]
                    c = cand(r, "met")
                    if r_special is None:
                        c.status = "review_required"
                        c.review_reasons.append("특수인화물 해당 여부 판단 자료 부족(발화점 또는 비점 미확인)")
                        c.missing = _missing_fields(special["conditions"], facts)
                    if r["rule_id"] in ("DG-R-4-P2", "DG-R-4-P3", "DG-R-4-P4"):
                        c.review_reasons.append("도료류 등 제외조건(가연성 액체량 40 wt% 이하 등)은 자동 판정하지 않음")
                    out.append(c)
                elif p.flash_point_c is None and "flash_point_c" in p.not_applicable_fields:
                    notes_na.append("SDS가 인화점을 '해당 없음'으로 기재 — 제4류 인화성 액체 후보를 만들지 않음(사용자 확인 대상)")
                elif unknown or p.flash_point_c is None:
                    out.append(Candidate(system="kr_hazmat", label="제4류 인화성 액체 품명", status="insufficient_data",
                                         missing=["flash_point_c"] if p.flash_point_c is None else [],
                                         review_reasons=["인화점 미확인 또는 범위가 품명 경계를 걸침"],
                                         source=src, hazmat_class=4))
                elif compare(p.flash_point_c, "gte", 250) is True:
                    out.append(Candidate(system="kr_hazmat", label="제4류 해당 없음 후보(인화점 250℃ 이상)",
                                         status="review_required", basis=["비고 17·18: 인화점 250℃ 미만까지 제4류"],
                                         review_reasons=["다른 유별 해당 여부는 별도 검토"], source=src, hazmat_class=4))
    elif state == "solid":
        r = by_id["DG-R-2-FLAMSOLID"]
        res = evaluate(r["conditions"], facts)
        trace.append(RuleTrace(rule_id=r["rule_id"], result=res))
        if res is True:
            out.append(cand(r, "met"))
        elif res is None:
            out.append(cand(r, "insufficient_data", missing=_missing_fields(r["conditions"], facts)))

    # ---- component-identified rules (제6류 과산화수소·질산, 제2류 황) ----
    for rid in ("DG-R-6-H2O2", "DG-R-2-SULFUR"):
        r = by_id[rid]
        comps = p.component_by_cas(r["identity"]["cas_list"])
        if not comps:
            continue
        total, unit, problems = _sum_conc(comps)
        if total is None:
            out.append(cand(r, "insufficient_data", missing=["component_conc_wt_pct"], reasons=problems))
            continue
        if unit != "wt%":
            out.append(cand(r, "insufficient_data", missing=["component_conc_wt_pct"],
                            reasons=[f"함유량 단위가 {unit} — 법령 기준은 중량퍼센트"]))
            continue
        res = compare(total, "gte", r["conditions"]["all"][0]["value"])
        trace.append(RuleTrace(rule_id=rid, result=res))
        if res is False:
            p_notes.append(f"{r['output']['candidate']} 법정 기준 미달 후보({total} wt%) — 위험물 미해당 후보일 뿐 무해하다는 뜻이 아님. "
                           "산화성 등 GHS 유해성·보관 주의·표지는 별도로 평가")
        if res is True:
            out.append(cand(r, "met", basis=[r["op_text"], f"함유량 {total} wt%"], reasons=["CAS로 물질 식별(구현 가정)"]))
        elif res is None:
            out.append(cand(r, "insufficient_data", reasons=[f"함유량 범위 {total} wt%가 기준값 경계를 걸침"]))

    r = by_id["DG-R-6-HNO3"]
    if p.component_by_cas(r["identity"]["cas_list"]):
        res = evaluate(r["conditions"], facts)
        trace.append(RuleTrace(rule_id=r["rule_id"], result=res))
        if res is True:
            out.append(cand(r, "met", reasons=["CAS로 물질 식별(구현 가정)"]))
        elif res is None:
            out.append(cand(r, "insufficient_data", missing=["specific_gravity"],
                            reasons=["법령 기준은 비중 1.49 이상 — 농도로 대체 판정하지 않음"]))

    # ---- named substances / test-required items: candidates only ----
    for it in dg["items"]:
        hints = it.get("cas_hint")
        if not hints or it.get("rule_ref"):
            continue
        if p.component_by_cas(hints):
            out.append(Candidate(system="kr_hazmat", item_id=it["item_id"], label=f"제{it['class']}류 {it['name']}",
                                 status="review_required", source=src, hazmat_class=it["class"],
                                 basis=[f"구성성분 CAS 일치({', '.join(hints)})"],
                                 review_reasons=["품명 확정에는 성상·시험 또는 원문 확인 필요", "CAS 식별은 구현 가정"]))

    if p.sds_hazmat_statement:
        out.append(Candidate(system="kr_hazmat", label=f"SDS 제15항 기재: {p.sds_hazmat_statement.text}",
                             status="review_required", source="SDS 제15항 (제조사 기재)",
                             basis=[p.sds_hazmat_statement.text],
                             review_reasons=["제조사 기재 내용 — 규칙 결과와 대조 필요"]))
    p_notes.extend(notes_na)
    return out


def _osh(p: ProductFacts, rules: dict, trace: list[RuleTrace]) -> list[Candidate]:
    oh = rules["osh_hazards"]
    by_id = {r["rule_id"]: r for r in oh["rules"]}
    facts = _facts_dict(p)
    src = f"{oh['law']} (시행 {oh['effective_date']})"
    out: list[Candidate] = []

    def cand(r, status, basis=None, missing=None, reasons=None):
        return Candidate(system="kr_osh", rule_id=r["rule_id"], category_id=r["category_id"],
                         label=r["output"]["candidate"], status=status, basis=basis or [r["op_text"]],
                         missing=missing or [], review_reasons=reasons or [], source=f"{src} {r['article']}")

    if p.physical_state == "liquid":
        flam = [by_id[i] for i in ("OSH-R-4A", "OSH-R-4B", "OSH-R-4C")]
        results = []
        for r in flam:
            res = evaluate(r["conditions"], facts)
            trace.append(RuleTrace(rule_id=r["rule_id"], result=res))
            results.append((r, res))
        met = [r for r, res in results if res is True]
        if met:
            out.append(cand(met[0], "met"))
        elif p.flash_point_c is None and "flash_point_c" in p.not_applicable_fields:
            pass  # SDS: 인화점 해당 없음 — noted by the hazmat branch
        else:
            unk = [r for r, res in results if res is None]
            if unk:
                missing = sorted({m for r in unk for m in _missing_fields(r["conditions"], facts)})
                fp_lt23 = compare(p.flash_point_c, "lt", 23)
                label = "인화성 액체(가목 또는 나목)" if fp_lt23 is True else "인화성 액체 해당 여부"
                out.append(Candidate(system="kr_osh", category_id="OSH-4", label=label, status="insufficient_data",
                                     missing=missing, source=src,
                                     review_reasons=["초기끓는점 또는 인화점 미확인/경계 걸침"]))
    elif p.physical_state is None:
        out.append(Candidate(system="kr_osh", category_id="OSH-4", label="인화성 액체 해당 여부", status="insufficient_data",
                             missing=["physical_state"], source=src))

    r = by_id["OSH-R-5-NAMED"]
    gas = p.component_by_cas(r["identity"]["cas_list"])
    if gas:
        out.append(cand(r, "met", basis=[r["op_text"], ", ".join(c.name for c in gas)],
                        reasons=["CAS로 물질 식별(구현 가정)"]))
        out[-1].status = "review_required" if any(c.conc is None for c in gas) else "met"

    pol = oh["corrosive_concentration_policy"]
    margin = Decimal(str(pol["margin_factor"]))
    for rid in ("OSH-R-6A1", "OSH-R-6A2", "OSH-R-6B"):
        r = by_id[rid]
        thr = Decimal(str(r["conditions"]["all"][0]["value"]))
        for c in p.component_by_cas(r["identity"]["cas_list"]):
            written = f"{c.name} {c.conc} {c.conc_unit or '(단위 없음)'}" if c.conc else f"{c.name} (함유량 없음)"
            ev = [c.evidence] if c.evidence else []
            reasons = ["CAS로 물질 식별(구현 가정)", "원문 '%'의 중량·부피 기준 미명시 — 법적 해석을 확정하지 않음"]
            if c.conc is None:
                out.append(cand(r, "insufficient_data", missing=["component_conc_pct"], reasons=[f"{c.name} 함유량 미기재"]))
                out[-1].concentration_as_written, out[-1].evidence = written, ev
                continue
            if c.conc_unit not in ("wt%", "%", "vol%"):
                out.append(cand(r, "review_required", basis=[r["op_text"], written],
                                reasons=[f"농도 단위 '{c.conc_unit}' — 기준 '%'와 직접 비교 불가"] + reasons[:1]))
                out[-1].concentration_as_written, out[-1].evidence = written, ev
                continue
            if compare(c.conc, "gte", thr * margin) is True:
                tier, status = "clearly_above", "met"
            elif compare(c.conc, "lt", thr / margin) is True:
                tier, status = "clearly_below", None
            elif compare(c.conc, "gte", thr) is True:
                tier, status = "near_above", "review_required"
            elif compare(c.conc, "lt", thr) is True:
                tier, status = "near_below", "review_required"
            else:
                tier, status = "crossing", "review_required"
            trace.append(RuleTrace(rule_id=rid, result=True if status == "met" else (False if status is None else None)))
            if status is None:
                continue
            note = {"clearly_above": "기준값의 1.5배 이상(구현 가정 여유) — 단위 해석과 무관하게 기준 이상으로 판단",
                    "near_above": "기준값 이상이나 기준 근처 — 단위 해석에 따라 결론이 달라질 수 있음",
                    "near_below": "기준값 미만이나 기준 근처 — 단위 해석에 따라 결론이 달라질 수 있음",
                    "crossing": "함유량 범위가 기준값을 걸침"}[tier]
            out.append(cand(r, status, basis=[r["op_text"], written], reasons=[note] + reasons))
            out[-1].concentration_as_written, out[-1].evidence = written, ev
    tox_rules = [by_id[i] for i in ("OSH-R-7-ORAL", "OSH-R-7-DERMAL", "OSH-R-7-GAS", "OSH-R-7-VAPOUR", "OSH-R-7-DUST")]
    for t in p.tox:
        tf = {
            "tox.route": t.route, "tox.species": (t.species or "").lower() or None,
            "tox.duration_h": t.duration_h, "tox.value_mg_per_kg": t.value_mg_per_kg,
            "tox.value_ppm": t.value_ppm, "tox.value_mg_per_l": t.value_mg_per_l,
        }
        for r in tox_rules:
            conds = r["conditions"]["all"]
            if tf["tox.route"] != conds[0]["value"]:
                continue
            parts: list[Tri] = []
            for cnd in conds[1:]:
                v = tf.get(cnd["field"])
                if cnd["op"] == "in":
                    parts.append(None if v is None else v in cnd["value"])
                elif cnd["op"] == "eq":
                    parts.append(None if v is None else compare(NumRange.point(v), "eq", cnd["value"]))
                else:
                    parts.append(compare(v, cnd["op"], cnd["value"]))
            res = tri_all(parts)
            trace.append(RuleTrace(rule_id=r["rule_id"], result=res))
            who = f" ({t.component_cas})" if t.component_cas else ""
            if res is True:
                out.append(cand(r, "met", basis=[r["op_text"], f"SDS 제11항 값{who}"]))
                if t.component_cas:
                    out[-1].status = "review_required"
                    out[-1].review_reasons.append("성분 단위 독성값 — 제품(혼합물) 판정은 사용자 확인")
            elif res is None:
                out.append(cand(r, "insufficient_data", reasons=[f"시험 종·시간·값 일부 미확인 또는 경계 걸침{who}"]))
    return out


def classify(p: ProductFacts, rules: Optional[dict] = None) -> ClassificationResult:
    rules = rules or load_rules()
    trace: list[RuleTrace] = []
    notes = ["GHS 분류·위험물 유별·안전보건규칙 위험물질은 서로 다른 기준이며 서로 변환하지 않음"]
    hz = _hazmat(p, rules, trace, notes)
    osh = _osh(p, rules, trace)
    codes = {c.upper().split("+")[0].strip() for c in p.h_codes}
    ghs_flags = {"skin_corrosion_H314": "H314" in codes, "eye_damage_H318": "H318" in codes,
                 "metal_corrosion_H290": "H290" in codes,
                 "oxidizer_H270_H272": bool(codes & {"H270", "H271", "H272"})}
    if any(c.confidential for c in p.components):
        notes.append("영업비밀 성분이 있어 성분 기반 규칙 결과가 불완전할 수 있음")
    return ClassificationResult(ghs_h_codes=list(p.h_codes), ghs_flags=ghs_flags, kr_hazmat=hz, kr_osh=osh,
                                evaluated=trace, notes=notes)


# ---------------------------------------------------------------- designated quantity resolution

class DqOption(BaseModel):
    item_id: str
    variant: Optional[str]
    value: Decimal
    unit: str


def resolve_dq(item_id: str, p: ProductFacts, rules: Optional[dict] = None) -> tuple[list[DqOption], Optional[str]]:
    """Return applicable designated-quantity options for an item and a held reason if not single.

    - by_solubility: single only if statutory water-solubility is user-confirmed; else both options
      (SDS solubility wording is not conclusive — 세부기준 제13조②)
    - by_type (제5류): single only if 종 is stated; else both, held
    - one_of (행안부령 품명 등): held
    """
    rules = rules or load_rules()
    it = next(i for i in rules["dangerous_goods"]["items"] if i["item_id"] == item_id)
    dq = it["dq"]
    if "value" in dq:
        return [DqOption(item_id=item_id, variant=None, value=Decimal(str(dq["value"])), unit=dq["unit"])], None
    if "by_solubility" in dq:
        opts = {k: DqOption(item_id=item_id, variant=k, value=Decimal(str(v["value"])), unit=v["unit"])
                for k, v in dq["by_solubility"].items()}
        if p.water_soluble_confirmed is True:
            return [opts["water_soluble"]], None
        if p.water_soluble_confirmed is False:
            return [opts["non_water_soluble"]], None
        return [opts["non_water_soluble"], opts["water_soluble"]], "solubility_not_confirmed"
    if "by_type" in dq:
        opts = {k: DqOption(item_id=item_id, variant=k, value=Decimal(str(v["value"])), unit=v["unit"])
                for k, v in dq["by_type"].items()}
        if p.hazmat_class5_type:
            return [opts[p.hazmat_class5_type]], None
        return list(opts.values()), "class5_type_unknown"
    if "one_of" in dq:
        return [DqOption(item_id=item_id, variant=f"option_{i}", value=Decimal(str(v["value"])), unit=v["unit"])
                for i, v in enumerate(dq["one_of"])], "dq_not_determined"
    raise ValueError(f"unknown dq structure for {item_id}")
