"""The ONLY tools the agent can call. No SQL, shell or free file-system tools exist."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional, Type

from pydantic import BaseModel

from app.agent.context import RunContext
from app.extraction.schema import GROUPS

from . import impl


class NoArgs(BaseModel):
    model_config = {"extra": "forbid"}


class ExtractArgs(impl.ExtractArgs):
    model_config = {"extra": "forbid"}


class StorageArgs(impl.StorageArgs):
    model_config = {"extra": "forbid"}


class DimArgs(impl.DimArgs):
    model_config = {"extra": "forbid"}


class QuestionsArgs(impl.QuestionsArgs):
    model_config = {"extra": "forbid"}


class RegisterArgs(BaseModel):
    model_config = {"extra": "forbid"}
    approval_id: Optional[str] = None


class GenerateArgs(BaseModel):
    model_config = {"extra": "forbid"}
    kinds: Optional[list[str]] = None


def _done(*items: str) -> Callable[[RunContext], Optional[str]]:
    def pre(ctx: RunContext) -> Optional[str]:
        missing = [i for i in items if ctx.checklist.get(i) not in ("done", "skipped")]
        return f"선행 단계 미완료: {missing}" if missing else None
    return pre


def _pre_extract(ctx: RunContext) -> Optional[str]:
    return None if ctx.checklist["inspect_document"] == "done" else "inspect_document 먼저"


def _pre_quantity(ctx: RunContext) -> Optional[str]:
    r = ctx.request
    if not (r.per_container and r.unit and r.count):
        return "수량 입력(용기당 양·단위·용기 수) 없음"
    return _done("classify_hazards")(ctx)


def _pre_storage(ctx: RunContext) -> Optional[str]:
    return None if ctx.request.location_id else "보관 예정 장소 미지정"


def _pre_approval(ctx: RunContext) -> Optional[str]:
    if not ctx.checklist_complete():
        return f"필수 체크리스트 미완료: {[k for k, v in ctx.checklist.items() if v not in ('done', 'skipped')]}"
    if (ctx.validation or {}).get("missing_required"):
        return f"필수 항목 미확인: {ctx.validation['missing_required']}"
    if ctx.inventory and (ctx.inventory.get("same_document_product_id") or ctx.inventory.get("same_name_products")) \
            and not ctx.request.transaction_type:
        return "기존 등록 제품과의 관계(거래 유형) 미확인"
    if ctx.request.transaction_type in ("additional_purchase", "new_location", "sds_revision") and not ctx.request.existing_product_id:
        return "기존 제품 ID 미지정"
    return None


@dataclass
class ToolSpec:
    name: str
    kind: str                       # read | compute | pause | restricted_write
    states: set[str]
    args_model: Type[BaseModel]
    handler: Callable
    precondition: Optional[Callable[[RunContext], Optional[str]]] = None
    checklist_item: Optional[str] = None
    description: str = ""


REVIEW = {"reviewing"}
REGISTRY: dict[str, ToolSpec] = {s.name: s for s in [
    ToolSpec("inspect_document", "read", {"created", "extracting"}, NoArgs, impl.inspect_document, None,
             "inspect_document", "PDF 쪽수·텍스트층·항목 헤더·지시문 의심 검사"),
    ToolSpec("extract_sds", "read", {"created", "extracting", "validating"}, ExtractArgs, impl.extract_sds, _pre_extract,
             "extract_sds", f"LLM 구조화 추출. mode=text|page_retry|ocr, groups⊂{list(GROUPS)}"),
    ToolSpec("validate_sds", "compute", {"validating"}, NoArgs, impl.validate_sds, _done("extract_sds"),
             "validate_sds", "근거 인용·CAS·필수 항목·지시문 검사"),
    ToolSpec("classify_hazards", "compute", REVIEW, NoArgs, impl.classify_hazards, _done("validate_sds"),
             "classify_hazards", "위험물·안전보건규칙 분류 후보(규칙 엔진)"),
    ToolSpec("calculate_quantity", "compute", REVIEW, NoArgs, impl.calculate_quantity, _pre_quantity,
             "calculate_quantity", "총량·지정수량 배수"),
    ToolSpec("query_inventory", "read", REVIEW, NoArgs, impl.query_inventory, _done("validate_sds"),
             "query_inventory", "같은 SDS·같은 제품명·같은 물질 조회"),
    ToolSpec("query_storage", "read", REVIEW, StorageArgs, impl.query_storage, _pre_storage,
             "query_storage", "보관 예정 장소와 기존 재고"),
    ToolSpec("check_storage_compatibility", "compute", REVIEW, NoArgs, impl.check_storage_compatibility,
             _done("classify_hazards", "query_storage"), "check_storage_compatibility", "양방향 혼재 검토"),
    ToolSpec("review_ppe", "compute", REVIEW, NoArgs, impl.review_ppe_tool, _done("validate_sds"),
             "review_ppe", "제8항 보호구 분류"),
    ToolSpec("select_safety_signs", "compute", REVIEW, NoArgs, impl.select_safety_signs, _done("classify_hazards", "review_ppe"),
             "select_safety_signs", "안전보건표지 후보"),
    ToolSpec("calculate_sign_dimensions", "compute", REVIEW, DimArgs, impl.calculate_sign_dimensions,
             _done("select_safety_signs", "query_storage"), "calculate_sign_dimensions", "별표 9 최소 규격"),
    ToolSpec("request_user_input", "pause", {"created", "extracting", "validating", "reviewing"}, QuestionsArgs,
             impl.request_user_input, None, None, "사용자에게 질문하고 대기"),
    ToolSpec("request_approval", "pause", REVIEW, NoArgs, impl.request_approval, _pre_approval, None,
             "승인 패키지 생성·해시 후 대기"),
    ToolSpec("register_chemical", "restricted_write", {"approved", "registering"}, RegisterArgs, impl.register_chemical,
             None, None, "승인된 패키지 DB 등록"),
    ToolSpec("generate_documents", "restricted_write", {"generating_documents"}, GenerateArgs, impl.generate_documents,
             None, None, "Excel 대장·검토 보고서·표지 미리보기 생성"),
]}


def allowed_tools(state: str) -> list[str]:
    return [n for n, s in REGISTRY.items() if state in s.states]
