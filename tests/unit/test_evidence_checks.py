"""Deterministic evidence checks added after the local pilot."""
from app.extraction.extract import group_model, llm_schema, stamp_provenance
from app.extraction.schema import SdsExtraction, XField
from app.extraction.validate import validate_extraction

PAGES = ["1. 제품명: 가상 제품 A\n2. 신호어: 위험", "9. 물리화학적 특성\n인화점: -18 ℃\n밀도: 0.79 g/mL"]


def test_page_corrected_by_code_when_quote_unique():
    x = SdsExtraction(flash_point=XField(value="-18 ℃", page=9, quote="인화점: -18 ℃", status="extracted"))
    rep = validate_extraction(x, PAGES)
    assert x.flash_point.status == "extracted" and x.flash_point.page == 2
    assert rep.page_corrections == 1 and any("쪽 번호 정정" in i for i in x.flash_point.issues)


def test_quote_not_in_document_stays_ambiguous():
    x = SdsExtraction(flash_point=XField(value="-40 ℃", page=2, quote="인화점: -40 ℃", status="extracted"))
    rep = validate_extraction(x, PAGES)
    assert x.flash_point.status == "ambiguous" and rep.page_corrections == 0


def test_label_mismatch_density_line_used_for_specific_gravity():
    x = SdsExtraction(specific_gravity=XField(value="0.79 g/mL", page=2, quote="밀도: 0.79 g/mL", status="extracted"),
                      density=XField(value="0.79 g/mL", page=2, quote="밀도: 0.79 g/mL", status="extracted"))
    rep = validate_extraction(x, PAGES)
    assert x.specific_gravity.status == "ambiguous" and x.density.status == "extracted"
    assert rep.label_mismatches == 1


def test_llm_schema_requires_every_key():
    sch = llm_schema(group_model("properties"))
    xf = sch["$defs"]["XField"]
    assert set(xf["required"]) >= {"value", "page", "quote", "status"}
    assert xf["additionalProperties"] is False


def test_model_cannot_claim_user_provenance():
    """Pilot finding: with every key required, qwen filled source='user', which skipped evidence checks."""
    sch = llm_schema(group_model("properties"))
    xf = sch["$defs"]["XField"]
    assert "source" not in xf["properties"] and "issues" not in xf["properties"]
    assert "user_confirmed" not in xf["properties"]["status"].get("enum", [])
    x = SdsExtraction(specific_gravity=XField(value="0.79 g/mL", page=2, quote="밀도: 0.79 g/mL", status="extracted", source="user"),
                      density=XField(value="1", page=2, quote="x", status="user_confirmed", source="user"))
    stamp_provenance(x)
    assert x.specific_gravity.source == "llm" and x.density.status == "ambiguous"
    validate_extraction(x, PAGES)
    assert x.specific_gravity.status == "ambiguous"     # now checked → label mismatch caught


def test_incomplete_composition_detected():
    pages = ["3. 구성성분\n에탄올 64-17-5 30~40 wt%\n2-프로판올 67-63-0 10~20 wt%\n물 7732-18-5 35~59 wt%"]
    from app.extraction.schema import XComponent
    x = SdsExtraction(components=[XComponent(name=XField(value="에탄올", page=1, quote="에탄올", status="extracted"),
                                             cas=XField(value="64-17-5", page=1, quote="64-17-5", status="extracted"),
                                             concentration=XField(value="30~40", unit="wt%", page=1, quote="30~40 wt%", status="extracted"))])
    rep = validate_extraction(x, pages)
    assert rep.components_unlisted == ["67-63-0", "7732-18-5"] and "components" in rep.missing_required


def test_hazmat_statement_must_cite_hazmat_law():
    pages = ["15. 법적 규제\n산업안전보건법: 관리대상 유해물질"]
    x = SdsExtraction(hazmat_statement=XField(value="관리대상 유해물질", page=1, quote="산업안전보건법: 관리대상 유해물질", status="extracted"))
    validate_extraction(x, pages)
    assert x.hazmat_statement.status == "ambiguous"


def test_every_question_field_is_answerable():
    """Any field validation may mark ambiguous must be accepted by the answer handler."""
    from app.agent.context import RunContext
    from app.agent.runner import Runner
    from app.extraction.validate import _SCALARS
    ctx = RunContext.model_construct(extraction=SdsExtraction().model_dump(mode="json"), extraction_version=1,
                                     checklist={"extract_sds": "done"}, resume_state=None)
    r = Runner.__new__(Runner)
    for f in list(_SCALARS) + ["ppe_statements[0]", "storage_conditions[1]", "h_codes[0]"]:
        r._apply_field(ctx, f, "자료 없음")
