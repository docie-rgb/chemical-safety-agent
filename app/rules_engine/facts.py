"""Deterministic input model for the rule engine.

ProductFacts is built from validated SDS extraction (or seed data). Each fact may carry
evidence (section, page, original text). The engine never invents a fact: a missing field
stays None and leads to `insufficient_data` / `held`.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from .values import NumRange

PhysicalState = Literal["solid", "liquid", "gas"]
ConcUnit = Literal["wt%", "vol%", "%", "mol%", "ppm"]


RestrictionScope = Literal["storage_incompatibility", "chemical_mixing", "direct_contact", "spill_interaction",
                           "handling", "environmental", "unclear"]


class Evidence(BaseModel):
    section: Optional[int] = None
    page: Optional[int] = None
    text: str
    # optional interpretation of an SDS restriction's scope (section 7/10); never replaces `text`
    scope: Optional[RestrictionScope] = None
    scope_quote: Optional[str] = None          # verbatim words in `text` supporting the scope
    scope_source: Optional[Literal["llm", "annotator", "user"]] = None


class Component(BaseModel):
    name: str
    cas: Optional[str] = None
    conc: Optional[NumRange] = None
    conc_unit: Optional[ConcUnit] = None
    confidential: bool = False
    evidence: Optional[Evidence] = None


class ToxDatum(BaseModel):
    route: Literal["oral", "dermal", "inhalation_gas", "inhalation_vapour", "inhalation_dust_mist"]
    species: Optional[str] = None
    duration_h: Optional[float] = None
    value_mg_per_kg: Optional[NumRange] = None
    value_ppm: Optional[NumRange] = None
    value_mg_per_l: Optional[NumRange] = None
    component_cas: Optional[str] = None  # None = product (mixture) value
    evidence: Optional[Evidence] = None


class ProductFacts(BaseModel):
    product_key: str
    name: str
    physical_state: Optional[PhysicalState] = None
    flash_point_c: Optional[NumRange] = None
    boiling_point_c: Optional[NumRange] = None
    auto_ignition_c: Optional[NumRange] = None
    specific_gravity: Optional[NumRange] = None
    density_g_per_ml: Optional[NumRange] = None
    ph: Optional[NumRange] = None
    ph_conditions: Optional[str] = None       # measurement conditions as written (e.g. "1% 수용액, 25℃")
    h_codes: list[str] = Field(default_factory=list)
    components: list[Component] = Field(default_factory=list)
    tox: list[ToxDatum] = Field(default_factory=list)
    # SDS section 10 '피해야 할 물질'; None = not provided ('자료 없음' or missing); [] = stated none
    incompatible_materials: Optional[list[Evidence]] = None
    # SDS section 7 storage text (kept for human review)
    storage_conditions: Optional[list[Evidence]] = None
    # SDS section 15 statement on 위험물안전관리법 (as written; not a conclusion)
    sds_hazmat_statement: Optional[Evidence] = None
    # statutory water-solubility determination (세부기준 제13조②) confirmed by the user, if any
    water_soluble_confirmed: Optional[bool] = None
    sds_solubility_text: Optional[Evidence] = None
    # 제5류 종 (시험 결과) if stated
    hazmat_class5_type: Optional[Literal["type_1", "type_2"]] = None
    # fields the SDS states as '해당 없음' (not applicable) — distinct from missing ('자료 없음' → None)
    not_applicable_fields: list[str] = Field(default_factory=list)
    section2_provided: bool = True
    section10_provided: bool = True
    fictional: bool = False

    def component_by_cas(self, cas_list: list[str]) -> list[Component]:
        s = set(cas_list)
        return [c for c in self.components if c.cas in s and not c.confidential]

    @property
    def has_water(self) -> bool:
        return any(c.cas == "7732-18-5" for c in self.components)
