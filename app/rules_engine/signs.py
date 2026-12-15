"""Safety-sign candidate selection (산안법 별표 6 signs only).

GHS pictograms and 위험물 게시판/운반용기 표시 are separate systems and are never emitted as
osh_safety_sign candidates.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .classify import ClassificationResult
from .loader import load_rules
from .ppe import PpeReview


class SignCandidate(BaseModel):
    sign_no: int
    official_name: str
    sign_system: str = "osh_safety_sign"
    reasons: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    related_h_codes: list[str] = Field(default_factory=list)
    purpose_and_place: str
    place_example: Optional[str] = None
    place_example_status: str
    law: str = "산업안전보건법 시행규칙 제38조·별표 6·별표 7"
    review_required: bool = False
    candidate_type: str = "candidate"   # candidate | conditional_candidate (needs workplace conditions)
    requires_conditions: list[str] = Field(default_factory=list)
    related_but_distinct: dict[str, str] = Field(default_factory=dict)
    additional_checks: list[str] = Field(default_factory=list)
    user_approved: bool = False


def select_signs(cls: ClassificationResult, ppe: Optional[PpeReview] = None, rules: Optional[dict] = None) -> list[SignCandidate]:
    rules = rules or load_rules()
    meta = {s["sign_no"]: s for s in rules["safety_signs"]["signs"]}
    codes = {c.upper().split("+")[0].strip() for c in cls.ghs_h_codes}
    osh_cats = {c.category_id for c in cls.kr_osh if c.category_id and c.status in ("met", "review_required")}
    hz_classes = {c.hazmat_class for c in cls.kr_hazmat if c.hazmat_class and c.status in ("met", "review_required") and c.item_id}
    out: dict[int, SignCandidate] = {}

    def get(no: int) -> SignCandidate:
        if no not in out:
            m = meta[no]
            out[no] = SignCandidate(sign_no=no, official_name=m["official_name"], purpose_and_place=m["purpose_and_place"],
                                    place_example=m.get("place_example"), place_example_status=m["place_example_status"])
        return out[no]

    for r in rules["sign_selection"]["rules"]:
        w = r["when_any"]
        hc = sorted(codes & set(w.get("h_codes", [])))
        oc = sorted(osh_cats & set(w.get("osh_categories", [])))
        hzc = sorted(hz_classes & set(w.get("hazmat_classes", [])))
        if not (hc or oc or hzc):
            continue
        c = get(r["sign_no"])
        c.rule_ids.append(r["rule_id"])
        if hc:
            c.related_h_codes += hc
            c.reasons.append(f"SDS 제2항 유해·위험문구 {', '.join(hc)}")
        if oc:
            c.reasons.append(f"안전보건규칙 별표 1 후보 {', '.join(oc)}")
        if hzc:
            c.reasons.append(f"위험물 제{', '.join(map(str, hzc))}류 후보")
        if r.get("review_required"):
            c.review_required = True
        if r.get("candidate_type") == "conditional_candidate":
            c.candidate_type = "conditional_candidate"
            c.review_required = True
            c.requires_conditions = list(r.get("requires_conditions", []))
            c.related_but_distinct = dict(r.get("related_but_distinct", {}))
        if r.get("note"):
            c.additional_checks.append(r["note"])
        c.additional_checks.append("근거 매핑(SDS 유해성 → 표지)은 구현 가정 — 설치 여부는 관리자가 결정")

    if ppe:
        for item in ppe.items:
            if item.status == "msds_stated" and item.linked_sign_no:
                c = get(item.linked_sign_no)
                c.rule_ids.append(f"PPE-{item.category}")
                c.reasons.append(f"SDS 제8항에 {item.label} 명시: {', '.join(item.matched_terms)}")
                c.additional_checks += item.review_notes
    for c in out.values():
        c.related_h_codes = sorted(set(c.related_h_codes))
        c.additional_checks = list(dict.fromkeys(c.additional_checks))
        if c.place_example_status != "verified":
            c.additional_checks.append("별표 7 설치·부착 장소 예시가 원문에서 비어 있거나 확인되지 않음")
    return sorted(out.values(), key=lambda c: c.sign_no)
