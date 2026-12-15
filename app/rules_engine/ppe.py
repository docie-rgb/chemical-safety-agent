"""PPE review from SDS section 8 text (keyword categorisation, no suitability decisions)."""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .facts import Evidence
from .loader import load_rules


class PpeItem(BaseModel):
    category: str
    label: str
    status: Literal["msds_stated", "needs_condition_check", "not_provided"]
    evidence: list[Evidence] = Field(default_factory=list)
    matched_terms: list[str] = Field(default_factory=list)
    linked_sign_no: Optional[int] = None
    review_notes: list[str] = Field(default_factory=list)


class PpeReview(BaseModel):
    items: list[PpeItem]
    always_review: list[dict]
    section8_provided: bool


def _hits(text: str, terms: list[str]) -> list[str]:
    low = text.lower()
    out = []
    for t in terms:
        tl = t.lower()
        if re.fullmatch(r"[a-z0-9][a-z0-9 \-]*", tl):
            if re.search(r"(?<![a-z0-9])" + re.escape(tl) + r"(?![a-z0-9])", low):
                out.append(t)
        elif tl in low:
            out.append(t)
    return out


def review_ppe(section8: Optional[list[Evidence]], rules: Optional[dict] = None) -> PpeReview:
    rules = rules or load_rules()
    pr = rules["ppe_review"]
    items: list[PpeItem] = []
    if section8 is None:
        for key, c in pr["categories"].items():
            items.append(PpeItem(category=key, label=c["label"], status="not_provided", linked_sign_no=None))
        return PpeReview(items=items, always_review=pr["always_review"], section8_provided=False)
    for key, c in pr["categories"].items():
        evs, terms = [], []
        for ev in section8:
            h = _hits(ev.text, c["keywords"])
            if h:
                evs.append(ev)
                terms += h
        if evs:
            notes = []
            if c.get("review"):
                notes.append(c["review"])
            if c.get("note"):
                notes.append(c["note"])
            if key == "hand":
                notes.append("장갑 재질·투과시간이 MSDS에 없으면 적합성 미확정")
            if key.startswith("respiratory"):
                notes.append("호흡보호구 종류·정화통은 작업조건(농도) 확인 필요")
            items.append(PpeItem(category=key, label=c["label"], status="msds_stated", evidence=evs,
                                 matched_terms=sorted(set(terms)), linked_sign_no=c.get("sign_no"), review_notes=notes))
    # if both specific respiratory types matched, the 'unspecified' entry is redundant
    keys = {i.category for i in items}
    if keys & {"respiratory_gas", "respiratory_particulate", "respiratory_supplied"}:
        items = [i for i in items if i.category != "respiratory_unspecified"]
    return PpeReview(items=items, always_review=pr["always_review"], section8_provided=True)
