"""Safety-sign minimum dimensions — 산업안전보건법 시행규칙 별표 9 (deterministic).

Variable meanings were checked on the official diagrams (2026-12-14):
- model 1 (금지, circle):  d = outer diameter; d1 = 0.8d; 0.7d < d2 < 0.8d; d3 = 0.1d (45° bar width)
- model 2T (경고, triangle): a = outer BASE (side) length of the equilateral triangle
- model 2D (경고, diamond): a = CORNER-TO-CORNER DIAGONAL (width = height). Side = a/√2. Not the side.
- model 3 (지시, circle):  d = outer diameter; d1 = 0.8d
- model 4 (안내, square):  b = side; b2 = 0.8b
- model 5 (안내, rectangle): l × h ≥ 0.0005 L²; h < l; h2 = 0.8h; h − h2 = l − l2 = 2e2; l/h ∈ {1,2,4,8}
  (unresolved: 'h < l' contradicts 'l/h = 1' → ratio 1 returns review_required)
- models 6/7 (관계자외 출입금지): fixed minimum sizes; which applies is not stated (review_required)
L and all dimensions must use the same unit (별표 9 참고 1). Internally: millimetres, Decimal.
"""
from __future__ import annotations

from decimal import ROUND_CEILING, Decimal, getcontext
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .loader import load_rules
from .values import D

getcontext().prec = 28
SQRT2 = Decimal(2).sqrt()
SQRT3 = Decimal(3).sqrt()

Model = Literal["1", "2T", "2D", "3", "4", "5", "6", "7"]
_DIST_UNITS = {"m": Decimal(1000), "cm": Decimal(10), "mm": Decimal(1)}


class DimensionError(ValueError):
    pass


class Dim(BaseModel):
    var: str
    meaning: str
    value_mm: Optional[Decimal] = None
    range_mm: Optional[tuple[Decimal, Decimal]] = None  # open interval (lo, hi)
    relation: str
    source: Literal["law", "derived_geometry"] = "law"


class SignDimResult(BaseModel):
    model: str
    sign_no: Optional[int] = None
    L_mm: Optional[Decimal] = None
    status: Literal["calculated", "review_required"]
    minimum: list[Dim] = Field(default_factory=list)
    minimum_rounded_up_mm: dict[str, int] = Field(default_factory=dict)
    internal: list[Dim] = Field(default_factory=list)
    formula: str = ""
    unresolved: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


def distance_to_mm(L, unit: str = "m") -> Decimal:
    if unit not in _DIST_UNITS:
        raise DimensionError(f"지원하지 않는 거리 단위: {unit!r} (m, cm, mm)")
    try:
        v = D(L)
    except ValueError as e:
        raise DimensionError(f"인식거리 L이 숫자가 아님: {L!r}") from e
    if not v.is_finite() or v <= 0:
        raise DimensionError("인식거리 L은 0보다 큰 유한한 값이어야 합니다")
    return v * _DIST_UNITS[unit]


def _ceil(x: Decimal) -> int:
    return int(x.to_integral_value(rounding=ROUND_CEILING))


def model_for_sign(sign_no: int, rules: Optional[dict] = None) -> str:
    rules = rules or load_rules()
    s = next((s for s in rules["safety_signs"]["signs"] if s["sign_no"] == sign_no), None)
    if s is None:
        raise DimensionError(f"알 수 없는 표지 번호: {sign_no}")
    return {"circle_prohibition": "1", "triangle": "2T", "diamond": "2D", "circle_mandatory": "3",
            "circle_guidance_no_bar": "1", "square": "4", "rectangle_text": "5"}[s["shape"]]


def minimum_dimensions(model: str, L, unit: str = "m", *, ratio: Optional[int] = None,
                       sign_no: Optional[int] = None) -> SignDimResult:
    model = str(model)
    if model not in ("1", "2T", "2D", "3", "4", "5", "6", "7"):
        raise DimensionError(f"알 수 없는 기본모형: {model!r}")
    res = SignDimResult(model=model, sign_no=sign_no, status="calculated")

    if model in ("6", "7"):
        spec = {"6": (400, 250), "7": (700, 500)}[model]
        res.status = "review_required"
        res.formula = "고정 최소 규격 (L 무관)"
        res.minimum = [Dim(var="width", meaning="모형 가로", value_mm=Decimal(spec[0]), relation="gte"),
                       Dim(var="height", meaning="모형 세로", value_mm=Decimal(spec[1]), relation="gte")]
        res.minimum_rounded_up_mm = {"width": spec[0], "height": spec[1]}
        res.unresolved.append("M67-SELECT: 별표 9에 모형 6·7 적용 구분 기준 없음, 별표 7은 501~503을 기본모형 5로 표기")
        if sign_no is not None and model_for_sign(sign_no) == "5":
            res.notes.append("별표 7 기준으로는 기본모형 5(직사각형) 계산도 함께 검토 필요")
        return res

    Lmm = distance_to_mm(L, unit)
    res.L_mm = Lmm

    if model in ("1", "3"):
        d = Decimal("0.025") * Lmm
        res.formula = "d ≧ 0.025L"
        res.minimum = [Dim(var="d", meaning="바깥 원 지름", value_mm=d, relation="gte")]
        res.minimum_rounded_up_mm = {"d": _ceil(d)}
        if model == "1":
            res.internal = [
                Dim(var="d1", meaning="빨간 테 안쪽 원 지름", value_mm=Decimal("0.8") * d, relation="eq 0.8d"),
                Dim(var="d2", meaning="점선(그림 영역) 지름", range_mm=(Decimal("0.7") * d, Decimal("0.8") * d), relation="0.7d < d2 < 0.8d"),
                Dim(var="d3", meaning="45° 사선 띠 폭", value_mm=Decimal("0.1") * d, relation="eq 0.1d"),
            ]
        else:
            res.internal = [Dim(var="d1", meaning="점선(그림 영역) 지름", value_mm=Decimal("0.8") * d, relation="eq 0.8d")]
    elif model == "2T":
        a = Decimal("0.034") * Lmm
        res.formula = "a ≧ 0.034L (a = 정삼각형 바깥 밑변)"
        res.minimum = [Dim(var="a", meaning="정삼각형 바깥 밑변(한 변)", value_mm=a, relation="gte")]
        res.minimum_rounded_up_mm = {"a": _ceil(a)}
        res.internal = [
            Dim(var="a1", meaning="안쪽 테 밑변", value_mm=Decimal("0.8") * a, relation="eq 0.8a"),
            Dim(var="a2", meaning="내부 영역 밑변", range_mm=(Decimal("0.7") * a, Decimal("0.8") * a), relation="0.7a < a2 < 0.8a"),
            Dim(var="height", meaning="정삼각형 높이(a·√3/2)", value_mm=a * SQRT3 / 2, relation="derived", source="derived_geometry"),
        ]
    elif model == "2D":
        a = Decimal("0.025") * Lmm
        res.formula = "a ≧ 0.025L (a = 마름모 꼭짓점 간 대각선)"
        res.minimum = [Dim(var="a", meaning="마름모 꼭짓점-꼭짓점 대각선(가로 폭 = 세로 높이)", value_mm=a, relation="gte")]
        res.minimum_rounded_up_mm = {"a": _ceil(a)}
        res.internal = [
            Dim(var="a1", meaning="안쪽 테 마름모 대각선", value_mm=Decimal("0.8") * a, relation="eq 0.8a"),
            Dim(var="a2", meaning="내부 영역 마름모 대각선", range_mm=(Decimal("0.7") * a, Decimal("0.8") * a), relation="0.7a < a2 < 0.8a"),
            Dim(var="side", meaning="마름모 한 변(a/√2) — 참고용, 규격 변수 아님", value_mm=a / SQRT2, relation="derived", source="derived_geometry"),
        ]
        res.notes.append("a는 대각선이다. 한 변 길이를 a로 사용하면 표지가 √2배 커지거나(변=a) 작아지는 오류가 생긴다")
    elif model == "4":
        b = Decimal("0.0224") * Lmm
        res.formula = "b ≧ 0.0224L"
        res.minimum = [Dim(var="b", meaning="정사각형 한 변", value_mm=b, relation="gte")]
        res.minimum_rounded_up_mm = {"b": _ceil(b)}
        res.internal = [Dim(var="b2", meaning="점선(그림 영역) 한 변", value_mm=Decimal("0.8") * b, relation="eq 0.8b")]
    elif model == "5":
        area = Decimal("0.0005") * Lmm * Lmm
        res.formula = "ℓ × h ≧ 0.0005L², h < ℓ, ℓ/h ∈ {1,2,4,8}"
        res.minimum = [Dim(var="area", meaning="ℓ × h (mm²)", value_mm=area, relation="gte")]
        if ratio is None:
            res.status = "review_required"
            res.unresolved.append("ℓ/h 비율(1, 2, 4, 8 중) 선택 필요")
            return res
        if ratio not in (1, 2, 4, 8):
            raise DimensionError("ℓ/h 비율은 1, 2, 4, 8 중 하나여야 합니다 (별표 9 모형 5)")
        r = Decimal(ratio)
        h = (area / r).sqrt()
        ell = r * h
        res.minimum += [Dim(var="h", meaning="세로", value_mm=h, relation="gte"),
                        Dim(var="l", meaning="가로", value_mm=ell, relation="gte")]
        h_up = _ceil(h)
        l_up = _ceil(ell)
        res.minimum_rounded_up_mm = {"h": h_up, "l": l_up}
        h2 = Decimal("0.8") * h
        e2 = (h - h2) / 2
        res.internal = [Dim(var="h2", meaning="점선 영역 세로", value_mm=h2, relation="eq 0.8h"),
                        Dim(var="e2", meaning="여백", value_mm=e2, relation="h − h2 = 2e2"),
                        Dim(var="l2", meaning="점선 영역 가로", value_mm=ell - 2 * e2, relation="ℓ − ℓ2 = 2e2")]
        if ratio == 1:
            res.status = "review_required"
            res.unresolved.append("M5-RATIO1: 원문이 'h < ℓ'과 'ℓ/h = 1'을 함께 기재(모순) — 임의 해소하지 않음")
    if sign_no is not None:
        expected = model_for_sign(sign_no)
        if expected != model:
            res.status = "review_required"
            res.notes.append(f"표지 {sign_no}의 별표 6·7 기준 모형은 {expected} — 요청 모형 {model}과 다름")
    return res


class SizeCheck(BaseModel):
    model: str
    compliant: bool
    shortfalls: list[str] = Field(default_factory=list)
    minimum: SignDimResult


def check_chosen_size(model: str, L, unit: str = "m", *, chosen_mm: dict[str, float], ratio: Optional[int] = None) -> SizeCheck:
    """Warn when a chosen size is below the legal minimum."""
    m = minimum_dimensions(model, L, unit, ratio=ratio)
    short: list[str] = []
    for dim in m.minimum:
        if dim.var == "area":
            if "l" in chosen_mm and "h" in chosen_mm:
                got = D(chosen_mm["l"]) * D(chosen_mm["h"])
                if got < dim.value_mm:
                    short.append(f"ℓ×h {got} mm² < 최소 {dim.value_mm:.1f} mm²")
                if D(chosen_mm["h"]) >= D(chosen_mm["l"]):
                    short.append("h < ℓ 조건 불충족")
            else:
                short.append("ℓ와 h를 모두 입력해야 함")
            continue
        if dim.var in ("h", "l"):
            continue  # area governs for model 5
        if dim.var not in chosen_mm:
            short.append(f"{dim.var} 미입력")
            continue
        got = D(chosen_mm[dim.var])
        if got < dim.value_mm:
            short.append(f"{dim.var} {got} mm < 최소 {dim.value_mm:.1f} mm")
    return SizeCheck(model=str(model), compliant=not short, shortfalls=short, minimum=m)


class PictogramCheck(BaseModel):
    length_ratio: Decimal
    area_ratio: Decimal
    meets_length_basis: bool
    meets_area_basis: bool
    status: Literal["meets_both", "fails_both", "review_required"]
    basis: str = "시행규칙 제40조제3항: 그림 또는 부호의 크기는 표지 전체 규격의 30퍼센트 이상"
    note: str = "원문은 '규격의 30%'가 길이 기준인지 면적 기준인지 명시하지 않음 — 두 기준을 모두 계산"


def pictogram_check(model: str, outer_mm, pictogram_mm, *, outer_h_mm=None, pictogram_h_mm=None) -> PictogramCheck:
    """Compare pictogram region to the overall sign size (both length and area basis)."""
    o, p = D(outer_mm), D(pictogram_mm)
    if o <= 0 or p <= 0:
        raise DimensionError("치수는 0보다 커야 합니다")
    if p > o:
        raise DimensionError("그림 영역이 표지보다 클 수 없습니다")
    lr = p / o
    if str(model) == "5":
        if outer_h_mm is None or pictogram_h_mm is None:
            raise DimensionError("모형 5는 가로·세로를 모두 입력")
        oh, ph = D(outer_h_mm), D(pictogram_h_mm)
        ar = (p * ph) / (o * oh)
        lr = min(p / o, ph / oh)
    else:
        ar = lr * lr  # similar shapes: area ratio = (length ratio)^2
    t = Decimal("0.3")
    ml, ma = lr >= t, ar >= t
    status = "meets_both" if (ml and ma) else ("fails_both" if not (ml or ma) else "review_required")
    return PictogramCheck(length_ratio=lr, area_ratio=ar, meets_length_basis=ml, meets_area_basis=ma, status=status)
