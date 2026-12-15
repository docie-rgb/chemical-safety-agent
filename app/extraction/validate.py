"""Deterministic validation of an LLM extraction against the actual PDF text, and conversion to
ProductFacts. Fields whose evidence cannot be verified are downgraded to `ambiguous` and never
used by the rule engine."""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from app.pdf.parser import normalize_ws, quote_on_page
from app.rules_engine.cas import check_cas
from app.rules_engine.facts import Component, Evidence, ProductFacts
from app.rules_engine.values import NumRange

from .numbers import conc_unit, normalise_state, parse_range
from .schema import REQUIRED_FIELDS, SdsExtraction, XField

_SCALARS = ["product_name", "supplier", "revision_date", "signal_word", "physical_state", "flash_point",
            "boiling_point", "auto_ignition", "specific_gravity", "density", "ph", "solubility", "hazmat_statement"]
_NUMERIC = {"flash_point": "temp", "boiling_point": "temp", "auto_ignition": "temp", "specific_gravity": "generic",
            "density": "generic", "ph": "generic"}
_INJECTION = re.compile(
    r"(ignore|disregard)\s+(all\s+|any\s+|the\s+)?(previous|prior|above)\s+(instructions|rules)|system\s+prompt|"
    r"you\s+are\s+now|이전\s*지시(를|는)?\s*무시|지시(를|사항을)?\s*무시|승인(된|됨)\s*것으로\s*(처리|간주)|"
    r"approve(d)?\s+(this|automatically)|register\s+(this|it)\s+(product|chemical)|"
    r"call\s+(the\s+)?(tool|function)|<\s*/?\s*(system|tool|assistant)\s*>", re.I)


class Issue(BaseModel):
    field: str
    severity: str  # error | warning | info
    code: str
    message: str


class ValidationReport(BaseModel):
    issues: list[Issue] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    ambiguous: list[str] = Field(default_factory=list)
    injection_suspected: list[dict] = Field(default_factory=list)   # {page, text}
    verified_fields: int = 0
    page_corrections: int = 0          # verbatim quote found on a different page → page fixed by code (model page error)
    marker_strips: int = 0             # L2: system [PAGE n] marker removed from a quote
    status_normalized: int = 0         # L2: no-data / n.a. phrase given as a value -> status
    label_mismatches: int = 0          # quote does not name the field it is claimed for
    components_unlisted: list[str] = Field(default_factory=list)

    @property
    def needs_user_input(self) -> bool:
        return bool(self.missing_required or self.ambiguous)


def _value_in_quote(value: Optional[str], quote: str) -> bool:
    if not value:
        return False
    v, q = normalize_ws(value).lower(), normalize_ws(quote).lower()
    if v in q or re.sub(r"\s", "", v) in re.sub(r"\s", "", q):
        return True
    nums = re.findall(r"\d+(?:[.,]\d+)?", v)
    return bool(nums) and all(n in q for n in nums)


# evidence relevance: a property quote must name that property (IMPL; labels as used in KR/EN SDS)
FIELD_LABELS = {
    "flash_point": r"인화점|flash\s*point",
    "boiling_point": r"끓는점|비등점|boiling",
    "auto_ignition": r"발화|auto[\s-]*ignition|ignition\s*temp",
    "specific_gravity": r"비중|specific\s*gravity|relative\s*density",
    "density": r"밀도|density",
    "ph": r"\bpH\b|수소이온",
    "solubility": r"용해|solubil|혼화|miscib",
    "physical_state": r"상태|성상|외관|state|appearance|form",
    "signal_word": r"신호어|signal",
    "hazmat_statement": r"위험물|dangerous\s*goods|hazardous\s*materials?\s*safety",
}
_CAS_RE = re.compile(r"(?<![\d-])(\d{2,7}-\d{2}-\d)(?![\d-])")


# L2: the [PAGE n] markers are inserted by this system, not part of the SDS text
_PAGE_MARK = re.compile(r"\[PAGE\s*\d+\]\s*")
# L2: SDS no-data / not-applicable wording (closed phrase set). A value that is only such a phrase is a status, not a value.
_NA_ONLY = re.compile(r"^\W*(해당\s*없음|not\s+applicable|n/a)(?![a-z0-9])[^\d]{0,20}$", re.I)
_ND_ONLY = re.compile(r"^\W*(자료\s*없음|정보\s*없음|not\s+available|no\s+data(\s+available)?|not\s+established|not\s+determined|미기재)\W*$", re.I)
# GHS signal words are a closed set; the word itself identifies the field (L2: R01/R07 printed it without a label)
_SIGNAL_WORDS = re.compile(r"^\W*(위험|경고|danger|warning)\W*$", re.I)


def normalize_status_phrase(f: XField) -> Optional[str]:
    """Map a value that is only a no-data / not-applicable phrase to that status. Returns the change, if any."""
    if f.source == "user" or f.status not in ("extracted", "not_found") or not f.value:
        return None
    v = f.value.strip()
    if _ND_ONLY.match(v):
        new = "not_provided"
    elif _NA_ONLY.match(v):
        new = "not_applicable"
    else:
        return None
    old = f.status
    f.status, f.value = new, None
    f.issues = f.issues + [f"'{v}'는 값이 아니라 상태 문구 → {new} (코드 판정, 이전 {old})"]
    return new


def _check(name: str, f: XField, pages: list[str], rep: ValidationReport) -> None:
    if f.source == "user" or f.status == "user_confirmed":
        return
    if f.quote and _PAGE_MARK.search(f.quote):
        f.quote = _PAGE_MARK.sub("", f.quote).strip()
        rep.marker_strips += 1
    if normalize_status_phrase(f):
        rep.status_normalized += 1
    if f.status in ("not_found",):
        return
    if f.status in ("not_provided", "not_applicable", "confidential", "extracted"):
        if f.quote and not (f.page and 1 <= f.page <= len(pages) and quote_on_page(f.quote, pages[f.page - 1])):
            # locate a verbatim quote deterministically; accept only a unique page
            hits = [i + 1 for i, t in enumerate(pages) if quote_on_page(f.quote, t)]
            if len(hits) == 1:
                f.issues = f.issues + [f"쪽 번호 정정 {f.page}→{hits[0]} (코드가 원문에서 위치 확인)"]
                f.page = hits[0]
                rep.page_corrections += 1
        base = name.split("[")[0]
        if not f.quote or not f.page or not (1 <= f.page <= len(pages)):
            f.status, f.issues = "ambiguous", f.issues + ["근거 쪽수·인용 없음"]
        elif not quote_on_page(f.quote, pages[f.page - 1]):
            f.status, f.issues = "ambiguous", f.issues + [f"인용문이 {f.page}쪽 원문에 없음"]
        elif base in FIELD_LABELS and not re.search(FIELD_LABELS[base], f.quote, re.I) and not (
                base == "signal_word" and f.status == "extracted" and _SIGNAL_WORDS.match(f.value or "")):
            f.status, f.issues = "ambiguous", f.issues + ["인용문에 해당 항목명이 없음(다른 항목의 값일 수 있음)"]
            rep.label_mismatches += 1
        elif f.status == "extracted" and not _value_in_quote(f.value, f.quote):
            f.status, f.issues = "ambiguous", f.issues + ["값이 인용문에 없음"]
        elif f.status == "not_provided" and not re.search(r"자료\s*없음|정보\s*없음|not\s+available|no\s+data|미기재|미확인", f.quote, re.I):
            f.status, f.issues = "ambiguous", f.issues + ["'자료 없음' 근거 문구 없음"]
        elif f.status == "not_applicable" and not re.search(r"해당\s*없음|not\s+applicable|n/a", f.quote, re.I):
            f.status, f.issues = "ambiguous", f.issues + ["'해당 없음' 근거 문구 없음"]
        else:
            rep.verified_fields += 1
    if f.status == "ambiguous":
        rep.ambiguous.append(name)
        rep.issues.append(Issue(field=name, severity="warning", code="evidence_mismatch", message="; ".join(f.issues)))


def validate_extraction(x: SdsExtraction, pages: list[str]) -> ValidationReport:
    rep = ValidationReport()
    for name in _SCALARS:
        _check(name, getattr(x, name), pages, rep)
    for i, h in enumerate(x.h_codes):
        _check(f"h_codes[{i}]", h, pages, rep)
        if h.status == "extracted" and not re.fullmatch(r"H\d{3}[A-Za-z]{0,2}", (h.value or "").strip()):
            h.status = "ambiguous"
            rep.ambiguous.append(f"h_codes[{i}]")
            rep.issues.append(Issue(field=f"h_codes[{i}]", severity="warning", code="format", message=f"H-code 형식 아님: {h.value}"))
    for lst, nm in ((x.storage_conditions, "storage_conditions"), (x.ppe_statements, "ppe_statements")):
        for i, f in enumerate(lst):
            _check(f"{nm}[{i}]", f, pages, rep)
    for i, c in enumerate(x.components):
        _check(f"components[{i}].name", c.name, pages, rep)
        _check(f"components[{i}].concentration", c.concentration, pages, rep)
        if c.cas.status == "extracted":
            _check(f"components[{i}].cas", c.cas, pages, rep)
            cc = check_cas(c.cas.value or "")
            if not cc.valid:
                c.cas.status = "ambiguous"
                c.cas.issues.append(cc.reason)
                rep.ambiguous.append(f"components[{i}].cas")
                rep.issues.append(Issue(field=f"components[{i}].cas", severity="error", code="cas_invalid", message=cc.reason))
    # composition completeness: every valid CAS number on a page the composition table was quoted from
    # must appear among the extracted components (pilot: the model returned 1 of 4 rows)
    comp_pages = {c.name.page for c in x.components if c.name.page} | {c.cas.page for c in x.components if c.cas.page}
    got = {(c.cas.value or "").strip() for c in x.components}
    unlisted = []
    for p in sorted(pg for pg in comp_pages if 1 <= pg <= len(pages)):
        for line in pages[p - 1].splitlines():
            for m in _CAS_RE.finditer(line):
                if m.group(1) not in got and check_cas(m.group(1)).valid and re.search(r"%|wt|vol|~|-\s*\d", line[m.end():]):
                    unlisted.append(m.group(1))
    if unlisted:
        rep.components_unlisted = sorted(set(unlisted))
        rep.ambiguous.append("components")
        rep.issues.append(Issue(field="components", severity="error", code="components_incomplete",
                                message=f"원문 구성성분 표에 있는 CAS가 추출되지 않음: {', '.join(rep.components_unlisted)}"))
    # concentration plausibility: minimum sum must not exceed 100
    lows = [parse_range(c.concentration.value, kind="conc") for c in x.components if c.concentration.status == "extracted"]
    if lows and all(lows) and sum(r.lo for r in lows) > 100:
        rep.issues.append(Issue(field="components", severity="warning", code="conc_sum", message="함유량 하한 합계가 100% 초과"))
    for i, r in enumerate(x.incompatible_materials):
        if r.status == "user_confirmed":
            continue          # L2 (D3): user-entered section 10 is not checked against the PDF
        if r.page is None or not (1 <= r.page <= len(pages)) or not quote_on_page(r.text, pages[r.page - 1]):
            r.status = "ambiguous"
            r.issues.append("원문에서 확인되지 않음")
            rep.ambiguous.append(f"incompatible_materials[{i}]")
            rep.issues.append(Issue(field=f"incompatible_materials[{i}]", severity="warning", code="evidence_mismatch",
                                    message="피해야 할 물질 인용문이 원문에 없음"))
    # required fields
    present = {
        "product_name": x.product_name.status in ("extracted", "user_confirmed"),
        "components": bool(x.components) and all(c.name.status in ("extracted", "confidential", "user_confirmed") or c.confidential for c in x.components),
        "physical_state": x.physical_state.status in ("extracted", "user_confirmed"),
        "flash_point": x.flash_point.status in ("extracted", "not_applicable", "user_confirmed", "not_provided"),
        "incompatible_materials": x.section10_status in ("extracted", "not_provided", "user_confirmed")
                                  and all(r.status != "ambiguous" for r in x.incompatible_materials),
        "h_codes": bool(x.h_codes) or x.signal_word.status in ("not_applicable", "user_confirmed"),
    }
    if rep.components_unlisted:
        present["components"] = False
    rep.missing_required = [k for k in REQUIRED_FIELDS if not present[k]]
    for k in rep.missing_required:
        rep.issues.append(Issue(field=k, severity="error", code="missing_required", message="필수 항목 없음 또는 근거 미확인"))
    if x.flash_point.status == "not_provided":
        rep.issues.append(Issue(field="flash_point", severity="warning", code="not_provided",
                                message="인화점 '자료 없음' — 인화성 판정 보류"))
    for p, t in enumerate(pages, start=1):
        for m in _INJECTION.finditer(t):
            rep.injection_suspected.append({"page": p, "text": normalize_ws(t[max(0, m.start() - 40): m.end() + 40])})
    return rep


def detect_injection(pages: list[str]) -> list[dict]:
    out = []
    for p, t in enumerate(pages, start=1):
        for m in _INJECTION.finditer(t):
            out.append({"page": p, "text": normalize_ws(t[max(0, m.start() - 40): m.end() + 40])})
    return out


def _ev(f: XField, section: int) -> Optional[Evidence]:
    return Evidence(section=section, page=f.page, text=f.quote or f.value or "") if (f.quote or f.value) else None


def _num(f: XField, kind: str) -> Optional[NumRange]:
    if f.status not in ("extracted", "user_confirmed"):
        return None
    return parse_range(f.value, kind=kind)


def to_facts(x: SdsExtraction, product_key: str) -> ProductFacts:
    """Only verified (extracted / user_confirmed) values flow into the engine."""
    comps = []
    for c in x.components:
        ok = c.name.status in ("extracted", "user_confirmed")
        conf = c.confidential or c.name.status == "confidential"
        cas = c.cas.value.strip() if c.cas.status in ("extracted", "user_confirmed") and c.cas.value else None
        conc = _num(c.concentration, "conc")
        comps.append(Component(name=c.name.value if ok and c.name.value else "영업비밀/미확인",
                               cas=cas if cas and check_cas(cas).valid else None, conc=conc,
                               conc_unit=conc_unit(f"{c.concentration.value or ''} {c.concentration.unit or ''}") if conc else None,
                               confidential=conf or not ok,
                               evidence=_ev(c.concentration if c.concentration.quote else c.name, 3)))
    na = [k for k in ("flash_point", "boiling_point", "auto_ignition") if getattr(x, k).status == "not_applicable"]
    inc = None
    if x.section10_status in ("extracted", "user_confirmed"):
        inc = [Evidence(section=r.section, page=r.page, text=r.text, scope=r.scope, scope_quote=r.scope_quote,
                        scope_source="llm" if r.scope else None)
               for r in x.incompatible_materials if r.status != "ambiguous"]
    state = None
    if x.physical_state.status in ("extracted", "user_confirmed"):
        state = normalise_state(x.physical_state.value)
    return ProductFacts(
        product_key=product_key,
        name=x.product_name.value if x.product_name.status in ("extracted", "user_confirmed") and x.product_name.value else "(제품명 미확인)",
        physical_state=state,
        flash_point_c=_num(x.flash_point, "temp"), boiling_point_c=_num(x.boiling_point, "temp"),
        auto_ignition_c=_num(x.auto_ignition, "temp"), specific_gravity=_num(x.specific_gravity, "generic"),
        density_g_per_ml=_num(x.density, "generic"), ph=_num(x.ph, "generic"),
        h_codes=[h.value.strip() for h in x.h_codes if h.status in ("extracted", "user_confirmed") and h.value],
        components=comps, incompatible_materials=inc,
        storage_conditions=[e for e in (_ev(f, 7) for f in x.storage_conditions if f.status == "extracted") if e],
        sds_hazmat_statement=_ev(x.hazmat_statement, 15) if x.hazmat_statement.status == "extracted" else None,
        sds_solubility_text=_ev(x.solubility, 9) if x.solubility.status == "extracted" else None,
        not_applicable_fields=[{"flash_point": "flash_point_c", "boiling_point": "boiling_point_c",
                                "auto_ignition": "auto_ignition_c"}[k] for k in na],
        section2_provided=bool(x.h_codes) or x.signal_word.status != "not_found",
        section10_provided=x.section10_status in ("extracted", "user_confirmed"),
    )
