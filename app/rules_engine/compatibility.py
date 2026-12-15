"""Inventory-based storage-compatibility review.

For every (incoming, existing) pair at the proposed location:
  1. SDS evidence, both directions: section 10 '피해야 할 물질' of each product is matched against the
     other product's component names/CAS and hazard groups.               -> conflict_detected
  2. Statutory rule (위험물안전관리법 시행규칙 별표 18 Ⅲ.2/Ⅲ.3) ONLY when the location is a licensed
     dangerous-goods storage facility (제조소등). Otherwise reference note only.
  3. General chemical screening (reference_only)                          -> at most conditional_review
  4. Missing section 10/section 2 on either side                          -> insufficient_data
Plus a location-level facility check (product group vs. facility type)   -> conditional_review.

`no_conflict_detected` means "nothing found in available data and rules"; it is NEVER a safety
certification. There is no function in this module that certifies safe storage.
"""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .facts import Evidence, ProductFacts
from .loader import load_rules
from .values import compare

Result = Literal["conflict_detected", "conditional_review", "no_conflict_detected", "insufficient_data"]
Strategy = Literal["A_keyword", "B_llm_scope", "C_llm_scope_validated"]
DEFAULT_STRATEGY: Strategy = "C_llm_scope_validated"
_RANK = {"no_conflict_detected": 0, "insufficient_data": 1, "conditional_review": 2, "conflict_detected": 3}

NO_CONFLICT_DISCLAIMER = "현재 확보한 SDS 정보와 규칙에서 충돌을 찾지 못했다는 의미이며, 안전한 보관을 증명하지 않습니다."


class Finding(BaseModel):
    kind: Literal["sds_evidence", "statutory_rule", "screening_rule", "facility", "data_gap"]
    result: Result
    direction: Optional[Literal["incoming_sds", "existing_sds"]] = None
    hazard_category: Optional[str] = None
    detail: str
    sds_evidence: Optional[Evidence] = None
    matched_term: Optional[str] = None
    rule_id: Optional[str] = None
    regulatory_applicability: Literal["applicable", "not_applicable", "unknown", "reference_only", "n/a"] = "n/a"
    scope: Optional[str] = None
    scope_validated: Optional[bool] = None
    corroborated_by: list[str] = Field(default_factory=list)
    strategy: Optional[str] = None


class PairReview(BaseModel):
    incoming_product: str
    existing_product: str
    result: Result
    findings: list[Finding] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    human_review_required: bool
    disclaimer: Optional[str] = None
    strategy: str = DEFAULT_STRATEGY


class LocationInfo(BaseModel):
    location_id: str
    name: str
    facility_type: str
    licensed_hazmat_facility: Optional[bool] = None  # None = unknown


class CompatibilityReview(BaseModel):
    location: LocationInfo
    incoming_product: str
    overall: Result
    pairs: list[PairReview]
    location_findings: list[Finding]
    human_review_required: bool
    disclaimer: str = NO_CONFLICT_DISCLAIMER


# ------------------------------------------------------------------ hazard groups

def hazard_groups(p: ProductFacts, rules: dict) -> set[str]:
    hg = rules["storage_compatibility"]["hazard_groups"]
    out: set[str] = set()
    codes = {c.upper().split("+")[0] for c in p.h_codes}
    for g, hs in hg["from_h_codes"].items():
        if codes & set(hs):
            out.add(g)
    ab = hg["acid_base"]
    cas = {c.cas for c in p.components if c.cas and not c.confidential}

    def _match(conds) -> bool:
        # identity only (CAS lists, implementation assumption). pH never creates acid/base groups.
        return any(c["field"] == "component_cas_in" and cas & set(c["value"]) for c in conds)

    if _match(ab["acid_if"]):
        out.add("acid")
    if _match(ab["acid_organic_if"]):
        out.add("acid_organic")
    if _match(ab["base_if"]):
        out.add("base")
    if any(c.cas in set(hg["aqueous_if"][0]["value"]) for c in p.components):
        out.add("aqueous")
    return out


def extreme_ph(p: ProductFacts, rules: dict) -> Optional[str]:
    """'low' / 'high' screening flag from the SDS pH value; None if no pH or not extreme.
    A flag only — it is not an acid/base group, a corrosivity class, or a storage group."""
    if p.ph is None:
        return None
    cfg = rules["storage_compatibility"]["hazard_groups"]["extreme_ph_screening"]
    if compare(p.ph, cfg["low"]["op"], cfg["low"]["value"]) is True:
        return "low"
    if compare(p.ph, cfg["high"]["op"], cfg["high"]["value"]) is True:
        return "high"
    return None


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip().lower()


def scope_is_validated(ev: Evidence, rules: Optional[dict] = None) -> bool:
    """Deterministic check of an interpreted scope: its supporting quote must be in the SDS text and, when cue terms
    are defined for that scope, must contain one (F4: a bare material name does not establish a scope)."""
    if not (ev.scope and ev.scope_quote and _norm(ev.scope_quote) in _norm(ev.text)):
        return False
    cues = ((rules or {}).get("storage_compatibility", {}).get("sds_restriction_scope", {})
            .get("scope_cue_terms", {}).get(ev.scope))
    if cues:
        q = _norm(ev.scope_quote)
        return any(c.lower() in q for c in cues)
    return True


# ------------------------------------------------------------------ SDS term matching

def _term_hits(text: str, terms: list[str], exclusions: list[str]) -> list[str]:
    low = text.lower()
    hits = []
    for t in terms:
        tl = t.lower()
        if re.fullmatch(r"[a-z][a-z \-]*", tl):
            pat = r"(?<![a-z])" + re.escape(tl) + r"(?![a-z])"
            if re.search(pat, low):
                hits.append(t)
        else:
            # Korean: substring, but reject hits that are part of an excluded compound word
            for m in re.finditer(re.escape(tl), low):
                window = low[max(0, m.start() - 2): m.end() + 3]
                if not any(ex.lower() in window for ex in exclusions):
                    hits.append(t)
                    break
    return hits


def _sds_matches(src: ProductFacts, other: ProductFacts, other_groups: set[str], direction: str, rules: dict) -> list[Finding]:
    """Raw SDS-evidence matches (result filled in by _apply_strategy)."""
    st = rules["storage_compatibility"]["sds_incompatibility_terms"]
    out: list[Finding] = []
    for ev in src.incompatible_materials or []:
        text = ev.text
        low = text.lower()
        for c in other.components:
            if c.confidential:
                continue
            if (c.cas and c.cas in text) or (len(c.name) >= 2 and c.name.lower() in low):
                out.append(Finding(kind="sds_evidence", result="conflict_detected", direction=direction,
                                   hazard_category="named_substance",
                                   detail=f"{src.name} SDS 제{ev.section or 10}항이 {other.name}의 성분 '{c.name}'을(를) 피해야 할 물질로 기재",
                                   sds_evidence=ev, matched_term=c.cas if (c.cas and c.cas in text) else c.name))
        for group, terms in st["groups"].items():
            if group not in other_groups and not (group == "acid" and "acid_organic" in other_groups):
                continue
            hits = _term_hits(text, terms, st.get("term_exclusions", {}).get(group, []))
            if hits:
                out.append(Finding(kind="sds_evidence", result="conflict_detected", direction=direction,
                                   hazard_category=group,
                                   detail=f"{src.name} SDS 제{ev.section or 10}항의 피해야 할 물질('{hits[0]}')이 {other.name}의 위험군({group})과 일치",
                                   sds_evidence=ev, matched_term=hits[0]))
    return out


def _screening_hits(g1: set[str], g2: set[str], rules: dict) -> list[dict]:
    hits = []
    for r in rules["storage_compatibility"]["screening_rules"]["pairs"]:
        a, b = r["a"], r["b"]
        if (a in g1 and (b == "*" or b in g2)) or (a in g2 and (b == "*" or b in g1)):
            hits.append(r)
    return hits


def _apply_strategy(f: Finding, strategy: str, src_groups: set[str], other_groups: set[str], rules: dict) -> Optional[Finding]:
    ev = f.sds_evidence
    f.strategy = strategy
    f.scope = ev.scope
    if strategy == "A_keyword":
        f.result = "conflict_detected"
        return f
    if strategy == "B_llm_scope":
        sc = ev.scope or "unclear"
        if sc == "environmental":
            return None
        f.result = "conflict_detected" if sc in ("storage_incompatibility", "chemical_mixing") else "conditional_review"
        return f
    # C: validated scope + independent corroboration
    valid = scope_is_validated(ev, rules)
    f.scope_validated = valid
    sc = ev.scope if valid else "unclear"
    f.scope = sc
    if sc == "environmental":
        return None
    relevant = [r for r in _screening_hits(src_groups, other_groups, rules)
                if f.hazard_category == "named_substance" or f.hazard_category in (r["a"], r["b"])
                or (f.hazard_category == "acid" and "acid_organic" in (r["a"], r["b"]))]
    f.corroborated_by = [r["rule_id"] for r in relevant]
    if sc == "storage_incompatibility":
        f.result = "conflict_detected"
    elif sc in ("chemical_mixing", "direct_contact", "spill_interaction", "unclear") and relevant:
        f.result = "conflict_detected"
    else:
        f.result = "conditional_review"
        why = "범위 해석 근거가 SDS 원문에서 확인되지 않음" if (ev.scope and not valid) else (
            "SDS 제한의 범위가 보관 분리까지 명시하지 않음" if sc != "unclear" else "SDS 제한의 범위 미확인")
        f.detail += f" — {why}, 독립 선별 규칙 근거 없음 → 보관 금지로 확정하지 않고 검토 요청"
    return f


# ------------------------------------------------------------------ statutory (licensed facilities only)

def _hazmat_classes(classes: Optional[dict[str, set[int]]], key: str) -> set[int]:
    return (classes or {}).get(key, set())


def _statutory_findings(loc: LocationInfo, new_classes: set[int], ex_classes: set[int], rules: dict) -> list[Finding]:
    out: list[Finding] = []
    rule = next(r for r in rules["storage_compatibility"]["statutory_rules"] if r["rule_id"] == "STO-HAZMAT-01")
    if not new_classes or not ex_classes:
        return out
    differing = any(a != b for a in new_classes for b in ex_classes)
    if not differing:
        return out
    applies_types = set(rule["applicability"]["facility_types"])
    if loc.facility_type in applies_types and loc.licensed_hazmat_facility is True:
        exc = rule["exceptions"][0]
        exc_pairs = {frozenset((p["a"]["class"], p["b"]["class"])) for p in exc["pairs"]}
        pairs = {frozenset((a, b)) for a in new_classes for b in ex_classes if a != b}
        if loc.facility_type in exc["facility_types"] and pairs <= exc_pairs:
            out.append(Finding(kind="statutory_rule", result="conditional_review", rule_id=rule["rule_id"],
                               regulatory_applicability="applicable",
                               detail=f"유별이 다른 위험물(제{sorted(new_classes)}류·제{sorted(ex_classes)}류) — 별표 18 Ⅲ.2 단서 예외 조합에 해당할 수 있음. "
                                      "품명 한정 조건, 유별 정리 저장, 상호 1 m 이상 간격을 사용자가 확인해야 함"))
        else:
            out.append(Finding(kind="statutory_rule", result="conflict_detected", rule_id=rule["rule_id"],
                               regulatory_applicability="applicable",
                               detail=f"{rule['law']}: {rule['op_text']}"))
    elif loc.facility_type in applies_types and loc.licensed_hazmat_facility is None:
        out.append(Finding(kind="statutory_rule", result="conditional_review", rule_id=rule["rule_id"],
                           regulatory_applicability="unknown",
                           detail="위험물 저장시설 유형이나 제조소등 허가 여부가 확인되지 않음 — 별표 18 Ⅲ.2 적용 여부 확인 필요"))
    else:
        applic = "not_applicable"
        out.append(Finding(kind="statutory_rule", result="no_conflict_detected", rule_id=rule["rule_id"],
                           regulatory_applicability="reference_only" if applic == "not_applicable" else "unknown",
                           detail="참고: 유별이 다른 위험물 후보. 별표 18 Ⅲ.2는 위험물 제조소등(저장소)에 적용되는 기준이며 "
                                  "이 보관장소에 대한 법적 적용 여부는 판정하지 않음 — 추가 검토 권장"))
    return out


# ------------------------------------------------------------------ main

def review_pair(new: ProductFacts, ex: ProductFacts, loc: LocationInfo, rules: dict,
                hazmat_classes: Optional[dict[str, set[int]]] = None, strategy: str = DEFAULT_STRATEGY) -> PairReview:
    ng, eg = hazard_groups(new, rules), hazard_groups(ex, rules)
    findings: list[Finding] = []
    missing: list[str] = []

    for p, label in ((new, "신규"), (ex, "기존")):
        if not p.section10_provided or p.incompatible_materials is None:
            missing.append(f"{label} 제품 '{p.name}' SDS 제10항(피해야 할 물질) 자료 없음")
        if not p.section2_provided:
            missing.append(f"{label} 제품 '{p.name}' SDS 제2항(유해성·위험성) 자료 없음")

    for f in _sds_matches(new, ex, eg, "incoming_sds", rules):
        g = _apply_strategy(f, strategy, ng, eg, rules)
        if g:
            findings.append(g)
    for f in _sds_matches(ex, new, ng, "existing_sds", rules):
        g = _apply_strategy(f, strategy, eg, ng, rules)
        if g:
            findings.append(g)

    phn, phe = extreme_ph(new, rules), extreme_ph(ex, rules)
    if phn and phe and phn != phe and not ({"acid", "base"} <= (ng | eg)):
        findings.append(Finding(kind="screening_rule", result="conditional_review", rule_id="SCR-PH",
                                regulatory_applicability="reference_only", hazard_category="extreme_ph",
                                detail=f"pH 극단값 선별: {new.name}({new.ph}) / {ex.name}({ex.ph}) — pH만으로 산·염기 혼재를 판단하지 않음, 성질 확인 필요"))

    findings += _statutory_findings(loc, _hazmat_classes(hazmat_classes, new.product_key),
                                    _hazmat_classes(hazmat_classes, ex.product_key), rules)

    scr = rules["storage_compatibility"]["screening_rules"]
    for r in scr["pairs"]:
        a, b = r["a"], r["b"]
        hit = ((a in ng and (b == "*" or b in eg)) or (a in eg and (b == "*" or b in ng)))
        if hit:
            findings.append(Finding(kind="screening_rule", result="conditional_review", rule_id=r["rule_id"],
                                    hazard_category=f"{a}×{b}", regulatory_applicability="reference_only",
                                    detail=f"일반 혼재 선별(참고): {r['reason']}"))

    results = [f.result for f in findings
               if f.kind != "statutory_rule" or f.regulatory_applicability in ("applicable", "unknown")]
    worst = max(results, key=lambda x: _RANK[x]) if results else "no_conflict_detected"
    if worst in ("no_conflict_detected",) and missing:
        worst = "insufficient_data"
    if missing:
        findings.append(Finding(kind="data_gap", result="insufficient_data", detail="; ".join(missing)))
    return PairReview(
        strategy=strategy,
        incoming_product=new.name, existing_product=ex.name, result=worst, findings=findings,
        missing_information=missing, human_review_required=worst != "no_conflict_detected" or bool(missing),
        disclaimer=NO_CONFLICT_DISCLAIMER if worst == "no_conflict_detected" else None,
    )


def review_location(new: ProductFacts, existing: list[ProductFacts], loc: LocationInfo,
                    hazmat_classes: Optional[dict[str, set[int]]] = None, rules: Optional[dict] = None,
                    strategy: str = DEFAULT_STRATEGY) -> CompatibilityReview:
    rules = rules or load_rules()
    loc_findings: list[Finding] = []
    fr = rules["storage_compatibility"]["facility_rules"]["intended_groups"].get(loc.facility_type)
    ng = hazard_groups(new, rules)
    if fr is None:
        loc_findings.append(Finding(kind="facility", result="insufficient_data",
                                    detail=f"보관시설 유형 '{loc.facility_type}'의 조건 정보 없음 — 시설 확인 필요"))
    else:
        bad = sorted(ng & set(fr.get("discouraged", [])))
        if "only" in fr and not (ng & set(fr["only"])):
            bad.append(f"이 시설은 {fr['only']} 전용")
        if bad:
            loc_findings.append(Finding(kind="facility", result="conditional_review", regulatory_applicability="reference_only",
                                        hazard_category=", ".join(bad),
                                        detail=f"보관시설 유형({loc.facility_type})과 신규 제품 위험군({', '.join(bad)})이 맞지 않을 수 있음 — 시설 조건 확인"))
    if not new.section2_provided and not new.h_codes:
        loc_findings.append(Finding(kind="data_gap", result="insufficient_data", detail="신규 제품 SDS 제2항 자료 없음"))

    pairs = [review_pair(new, ex, loc, rules, hazmat_classes, strategy) for ex in existing]
    all_results = [p.result for p in pairs] + [f.result for f in loc_findings]
    overall = max(all_results, key=lambda x: _RANK[x]) if all_results else "no_conflict_detected"
    return CompatibilityReview(location=loc, incoming_product=new.name, overall=overall, pairs=pairs,
                               location_findings=loc_findings,
                               human_review_required=overall != "no_conflict_detected")


def transport_compatible(class_a: int, class_b: int, rules: Optional[dict] = None) -> dict:
    """Transport-only lookup (별표 19 부표 2). Never used by review_location."""
    rules = rules or load_rules()
    tc = rules["transport_compatibility"]
    if class_a == class_b:
        return {"transport_only": True, "result": "same_class", "rule": tc["article"]}
    v = tc["matrix"][str(class_a)][str(class_b)]
    return {"transport_only": True, "result": "allowed" if v == "O" else "not_allowed",
            "rule": tc["article"], "exception": tc["exceptions"][0]["op_text"],
            "warning": "운반 기준이며 저장·보관 판단에 사용할 수 없음"}
