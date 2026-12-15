"""Regression tests for defects found in the L1 local evaluation (fixed in configuration L2)."""
import pytest

from app.agent.answer_check import AnswerRejected, check_field_answer
from app.extraction.schema import SdsExtraction, XField, XRestriction
from app.extraction.validate import normalize_status_phrase, validate_extraction

PAGE = "9. 물리화학적 특성\n가. 외관 기체\n사. 인화점 해당없음(불연성)\n너. 자연발화온도 455 ℃\n- 신호어\n- 위험\n10. 피해야 할 물질 강산화제"


def _x(**kw):
    return SdsExtraction(**kw)


def test_system_page_marker_is_removed_from_quote():
    x = _x(physical_state=XField(value="기체", status="extracted", page=1, quote="[PAGE 1] 가. 외관 기체"))
    rep = validate_extraction(x, [PAGE])
    assert x.physical_state.status == "extracted" and rep.marker_strips == 1


@pytest.mark.parametrize("value,status", [("해당없음(불연성)", "not_applicable"), ("Not applicable", "not_applicable"),
                                          ("No data available", "not_provided"), ("Not established", "not_provided"),
                                          ("자료없음", "not_provided")])
def test_status_phrase_given_as_value_becomes_status(value, status):
    f = XField(value=value, status="extracted")
    assert normalize_status_phrase(f) == status and f.value is None


@pytest.mark.parametrize("value", ["-108 °C", "Naphtha", "N/A2", "455 ℃"])
def test_real_values_are_not_turned_into_status(value):
    f = XField(value=value, status="extracted")
    assert normalize_status_phrase(f) is None and f.value == value


def test_status_phrase_validated_against_quote():
    x = _x(flash_point=XField(value="해당없음(불연성)", status="extracted", page=1, quote="사. 인화점 해당없음(불연성)"))
    validate_extraction(x, [PAGE])
    assert x.flash_point.status == "not_applicable"


def test_signal_word_closed_set_needs_no_label():
    x = _x(signal_word=XField(value="위험", status="extracted", page=1, quote="- 위험"))
    validate_extraction(x, [PAGE])
    assert x.signal_word.status == "extracted"


def test_other_fields_still_need_a_label():
    x = _x(auto_ignition=XField(value="기체", status="extracted", page=1, quote="가. 외관 기체"))
    validate_extraction(x, [PAGE])
    assert x.auto_ignition.status == "ambiguous"


def test_user_entered_section10_is_not_checked_against_pdf():
    x = _x(section10_status="user_confirmed",
           incompatible_materials=[XRestriction(text="강산화제, 알칼리 금속", status="user_confirmed")])
    rep = validate_extraction(x, [PAGE])
    assert not any(a.startswith("incompatible_materials") for a in rep.ambiguous)


@pytest.mark.parametrize("field,val", [("flash_point", "모름 abc"), ("physical_state", "파란색"), ("physical_state", ""),
                                       ("components", "에탄올 | 64-17-6 | 30~40 wt%"), ("h_codes", "H99, flammable"),
                                       ("flash_point", "9999 ℃"), ("ph", "15"), ("signal_word", "주의")])
def test_bad_answers_rejected(field, val):
    with pytest.raises(AnswerRejected):
        check_field_answer(field, val)


@pytest.mark.parametrize("field,val", [("flash_point", "12 ℃"), ("flash_point", "해당 없음"), ("physical_state", "액체"),
                                       ("components", "에탄올 | 64-17-5 | 30~40 wt%"), ("components", "에탄올 | 64-17-5 | "),
                                       ("components", "혼합물 | 영업비밀 | 자료 없음"), ("h_codes", "H225, H319"),
                                       ("signal_word", "DANGER!")])
def test_good_answers_accepted(field, val):
    check_field_answer(field, val)


# ---- F4 / F5 (post-L2.1, storage compatibility)
from app.rules_engine.compatibility import _term_hits  # noqa: E402


def _aqueous_exclusions():
    import json
    from pathlib import Path
    d = json.loads((Path(__file__).resolve().parents[2] / "rules" / "storage_compatibility.json").read_text(encoding="utf-8"))
    return d["sds_incompatibility_terms"]["term_exclusions"]["aqueous"]


@pytest.mark.parametrize("text", ["유기물", "가연성 물질, 유기물, 금속", "무기물", "폐기물"])
def test_water_not_matched_inside_compound_words(text):
    assert "물" not in _term_hits(text, ["물"], _aqueous_exclusions())


def test_water_still_matched_as_its_own_word():
    assert _term_hits("물, 염기, 유기물, 금속분", ["물"], _aqueous_exclusions()) == ["물"]
