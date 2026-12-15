"""Structured SDS extraction schema. Every value carries the page and a verbatim quote; the code
(not the LLM) checks that the quote exists on that page."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

FieldStatus = Literal["extracted", "not_provided", "not_applicable", "confidential", "not_found",
                      "ambiguous", "user_confirmed"]


class XField(BaseModel):
    value: Optional[str] = None          # as written in the SDS (e.g. "-18 ℃", "93~98")
    unit: Optional[str] = None
    page: Optional[int] = None
    quote: Optional[str] = None          # verbatim text from that page
    status: FieldStatus = "not_found"
    source: Literal["llm", "user", "rule"] = "llm"
    issues: list[str] = Field(default_factory=list)


class XComponent(BaseModel):
    name: XField
    cas: XField = Field(default_factory=XField)
    concentration: XField = Field(default_factory=XField)   # value "30~40", unit "wt%" | "%" | "vol%"
    confidential: bool = False


class XRestriction(BaseModel):
    text: str                             # verbatim restriction text (section 7/10)
    section: int = 10
    page: Optional[int] = None
    status: FieldStatus = "extracted"
    # interpretation (LLM) — kept apart from the text, checked deterministically
    scope: Optional[Literal["storage_incompatibility", "chemical_mixing", "direct_contact", "spill_interaction",
                            "handling", "environmental", "unclear"]] = None
    scope_quote: Optional[str] = None
    issues: list[str] = Field(default_factory=list)


class SdsExtraction(BaseModel):
    product_name: XField = Field(default_factory=XField)
    supplier: XField = Field(default_factory=XField)
    revision_date: XField = Field(default_factory=XField)
    signal_word: XField = Field(default_factory=XField)
    h_codes: list[XField] = Field(default_factory=list)
    components: list[XComponent] = Field(default_factory=list)
    storage_conditions: list[XField] = Field(default_factory=list)
    ppe_statements: list[XField] = Field(default_factory=list)
    physical_state: XField = Field(default_factory=XField)     # value: solid|liquid|gas (normalised) + quote
    flash_point: XField = Field(default_factory=XField)
    boiling_point: XField = Field(default_factory=XField)
    auto_ignition: XField = Field(default_factory=XField)
    specific_gravity: XField = Field(default_factory=XField)
    density: XField = Field(default_factory=XField)
    ph: XField = Field(default_factory=XField)
    solubility: XField = Field(default_factory=XField)
    section10_status: FieldStatus = "not_found"
    incompatible_materials: list[XRestriction] = Field(default_factory=list)
    hazmat_statement: XField = Field(default_factory=XField)     # section 15 (위험물안전관리법)
    llm_notes: list[str] = Field(default_factory=list)           # interpretation, never facts
    suspected_instructions: list[str] = Field(default_factory=list)


# Section groups sent to the LLM (context management: one group per call, only that group's text)
GROUPS: dict[str, dict] = {
    "identity_hazard_composition": {"sections": [1, 2, 3],
                                    "fields": ["product_name", "supplier", "revision_date", "signal_word", "h_codes", "components"]},
    "storage_ppe": {"sections": [7, 8], "fields": ["storage_conditions", "ppe_statements"]},
    "properties": {"sections": [9], "fields": ["physical_state", "flash_point", "boiling_point", "auto_ignition",
                                               "specific_gravity", "density", "ph", "solubility"]},
    "stability": {"sections": [10], "fields": ["section10_status", "incompatible_materials"]},
    "regulatory": {"sections": [15], "fields": ["hazmat_statement"]},
}
REQUIRED_FIELDS = ["product_name", "components", "physical_state", "flash_point", "incompatible_materials", "h_codes"]
