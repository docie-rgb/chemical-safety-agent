"""Tool implementations. Read/compute tools only change the run context; the two Restricted Write
tools (register_chemical, generate_documents) are the only code paths that write business data or
files, and they run only after the guard has verified the approval."""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.context import Question, RunContext, build_package, canonical_hash
from app.db.models import (Approval, GeneratedDocument, InventoryItem, Location, Product, ProductComponent,
                           Registration, SdsDocument)
from app.db.repository import WorkspaceRepository
from app.extraction.extract import ContextLimit, extract_groups, interpret_scopes
from app.extraction.schema import GROUPS, SdsExtraction
from app.extraction.validate import detect_injection, to_facts, validate_extraction
from app.llm.base import ProviderError
from app.llm.client import LlmClient
from app.llm.quota import QuotaExhausted
from app.pdf.ocr import OcrEngine
from app.pdf.parser import identify_sections, inspect, page_texts
from app.rules_engine.classify import ClassificationResult, classify, resolve_dq
from app.rules_engine.compatibility import LocationInfo, review_location
from app.rules_engine.facts import ProductFacts
from app.rules_engine.loader import load_rules
from app.rules_engine.ppe import review_ppe
from app.rules_engine.quantity import dq_multiple, total_quantity
from app.rules_engine.sign_dimensions import DimensionError, minimum_dimensions, model_for_sign
from app.rules_engine.signs import select_signs
from app.rules_engine.values import NumRange


@dataclass
class ToolResult:
    ok: bool
    summary: str
    data: dict = field(default_factory=dict)
    error_code: Optional[str] = None
    retryable: bool = False
    pause: Optional[str] = None          # state to enter (waiting_for_input / waiting_for_approval)


@dataclass
class ToolDeps:
    sm: sessionmaker
    upload_dir: Path
    output_dir: Path
    ocr: OcrEngine
    llm: Optional[LlmClient]
    escalation: Optional[LlmClient] = None      # Hybrid: external model, only when transmission is permitted
    rules: dict = field(default_factory=load_rules)
    _pages_cache: dict = field(default_factory=dict)

    def pages(self, ctx: RunContext) -> list[str]:
        key = ctx.doc["sha256"]
        if key not in self._pages_cache:
            self._pages_cache[key] = page_texts(self.upload_dir / ctx.doc["storage_key"])
        return self._pages_cache[key]


def _j(model: BaseModel | list) -> Any:
    if isinstance(model, list):
        return [json.loads(m.model_dump_json()) for m in model]
    return json.loads(model.model_dump_json())


def _facts(ctx: RunContext) -> ProductFacts:
    return ProductFacts.model_validate(ctx.facts)


# ------------------------------------------------------------------ document
def inspect_document(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    path = d.upload_dir / ctx.doc["storage_key"]
    pages = d.pages(ctx)
    prof = inspect(path, pages)
    smap = identify_sections(pages)
    ctx.profile = prof.__dict__
    ctx.sections = {"found": sorted(smap.sections), "missing": smap.missing, "out_of_order": smap.out_of_order,
                    "duplicates": smap.duplicates}
    ctx.injection = detect_injection(pages)
    notes = []
    if prof.image_only_pages:
        notes.append(f"텍스트층 없는 쪽 {prof.image_only_pages} (텍스트층 비율 {prof.text_layer_ratio:.2f})")
    if smap.missing:
        notes.append(f"항목 헤더 미발견 {smap.missing}")
    if smap.out_of_order:
        notes.append("항목 순서 이상")
    if prof.active_content_markers:
        notes.append(f"PDF 능동 콘텐츠 표식 {prof.active_content_markers} — 실행하지 않음")
    if ctx.injection:
        notes.append(f"문서 내 지시문 의심 {len(ctx.injection)}건 — 데이터로만 취급")
    for n in notes:
        ctx.observe(n)
    ctx.mark_done("inspect_document")
    return ToolResult(True, f"{prof.pages}쪽, 언어 {prof.language}, 항목 {len(smap.sections)}/16 식별" + ("; " + "; ".join(notes) if notes else ""),
                      {"pages": prof.pages, "text_layer_ratio": prof.text_layer_ratio, "missing_sections": smap.missing,
                       "image_only_pages": prof.image_only_pages, "injection_flags": len(ctx.injection)})


class ExtractArgs(BaseModel):
    mode: str = "text"                       # text | page_retry | ocr | escalate (Hybrid → external model)
    groups: Optional[list[str]] = None


def extract_sds(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    a = ExtractArgs.model_validate(args)
    pages = d.pages(ctx)
    if a.mode == "ocr":
        ctx.ocr_attempted = True
        if not d.ocr.available():
            ctx.observe("OCR 엔진 없음 → 텍스트 없는 쪽은 사람이 직접 입력해야 함(추출값을 만들지 않음)")
            return ToolResult(True, "OCR 사용 불가 — manual_review_required", {"manual_review_required": True})
        return ToolResult(False, "OCR 경로는 이 환경에서 구성되지 않음", error_code="ocr_not_configured")
    if a.mode not in ("text", "page_retry", "escalate"):
        return ToolResult(False, f"알 수 없는 mode {a.mode}", error_code="bad_args")
    client = d.escalation if a.mode == "escalate" else d.llm
    if client is None:
        if a.mode == "escalate":
            return ToolResult(False, "외부 모델 보완 불가(허용 없음 또는 사용 불가)", error_code="escalation_unavailable")
        return ToolResult(False, "LLM 공급자 없음 — 직접 입력 필요", error_code="no_llm")
    groups = a.groups or list(GROUPS)
    unknown = [g for g in groups if g not in GROUPS]
    if unknown:
        return ToolResult(False, f"알 수 없는 그룹 {unknown}", error_code="bad_args")
    smap = identify_sections(pages)
    x = SdsExtraction.model_validate(ctx.extraction) if ctx.extraction else None
    if a.mode == "text":
        groups = [g for g in groups if g not in ctx.extracted_groups]     # resume after a quota pause
    failed: list[str] = []
    for g in groups:
        split_log: list = []
        try:
            x = extract_groups(client, [g], smap, pages, ctx.doc["sha256"], x,
                               mode="page_retry" if a.mode in ("page_retry", "escalate") else "text", log=split_log)
            for s_ in split_log:
                ctx.observe(f"그룹 {g}: 컨텍스트 예산 {s_['budget']} 토큰에 맞춰 {s_['chunks']}개 구간으로 나눠 추출 "
                            f"(쪽 {s_['pages']}, 추정 {s_['est_tokens']} 토큰, 항목 식별 {'됨' if s_['section_map'] else '안 됨'})")
                ctx.subdivisions.append(s_)
            if a.mode == "text":
                ctx.extracted_groups.append(g)
                ctx.extraction = _j(x)                                  # checkpoint per group
        except ContextLimit as e:
            failed.append(g)
            ctx.observe(f"그룹 {g}: 컨텍스트 한도 — {e}. 자르지 않고 직접 확인(수동 검토)으로 넘김")
            ctx.subdivisions.append({"group": g, "manual_review": str(e)})
            continue
        except QuotaExhausted as e:
            if a.mode == "escalate":
                ctx.observe(f"외부 모델 한도 소진({e.kind}) — 보완 생략, 사용자 확인으로 진행")
                ctx.escalated = sorted(set(ctx.escalated) | set(groups))
                return ToolResult(True, f"보완 생략: 한도 {e.kind}", {"skipped": True})
            return ToolResult(False, f"한도 소진 {e.kind}: {e.detail}", {"kind": e.kind, "detail": e.detail,
                              "retry_after": e.retry_after.isoformat() if e.retry_after else None},
                              error_code="quota_exhausted")
        except ProviderError as e:
            # local schema failure / context overflow → selective escalation (Hybrid) for this group only
            if a.mode != "escalate" and d.escalation is not None and e.code in ("schema", "context_overflow") \
                    and g not in ctx.escalated:
                ctx.observe(f"로컬 추출 실패({e.code}) 그룹 {g} → 외부 모델로 보완")
                ctx.escalated.append(g)
                try:
                    x = extract_groups(d.escalation, [g], smap, pages, ctx.doc["sha256"], x, mode="page_retry")
                    continue
                except (ProviderError, QuotaExhausted) as e2:
                    ctx.observe(f"외부 보완도 실패: {e2}")
            if e.code in ("schema", "context_overflow"):
                failed.append(g)             # group left empty → validation will ask the user
                ctx.observe(f"그룹 {g} 추출 실패({e.code}) — 빈 값으로 두고 검증·질문 단계로")
                continue
            return ToolResult(False, f"추출 실패: {e}", error_code="llm_error", retryable=e.retryable)
    if x is None:
        x = SdsExtraction()
    if a.mode == "escalate":
        ctx.escalated = sorted(set(ctx.escalated) | set(groups))
    ctx.extraction = _j(x)
    ctx.extraction_version += 1
    if failed:
        ctx.observe(f"추출 실패 그룹 {failed}")
    if a.mode == "page_retry":
        ctx.retried_groups = sorted(set(ctx.retried_groups) | set(groups))
    if x.suspected_instructions:
        ctx.observe(f"모델이 문서 내 지시문 {len(x.suspected_instructions)}건을 보고함(따르지 않음)")
    ctx.invalidate("extract_sds")
    ctx.mark_done("extract_sds")
    return ToolResult(True, f"추출 v{ctx.extraction_version} ({a.mode}, 그룹 {groups})" + (f", 실패 {failed}" if failed else ""),
                      {"groups": groups, "failed": failed})


def validate_sds(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    pages = d.pages(ctx)
    x = SdsExtraction.model_validate(ctx.extraction or {})
    rep = validate_extraction(x, pages)
    ctx.extraction = _j(x)
    ctx.validation = json.loads(rep.model_dump_json())
    ctx.validation["needs_user_input"] = rep.needs_user_input
    ctx.facts = _j(to_facts(x, product_key=f"run-{ctx.run_id[:8]}"))
    seen = {i["text"] for i in ctx.injection}
    ctx.injection += [i for i in rep.injection_suspected if i["text"] not in seen]
    ctx.invalidate("validate_sds")
    ctx.mark_done("validate_sds")
    msg = f"근거 확인 {rep.verified_fields}건, 필수 누락 {rep.missing_required}, 근거 불일치 {rep.ambiguous}"
    ctx.observe(msg)
    return ToolResult(True, msg, {"missing_required": rep.missing_required, "ambiguous": rep.ambiguous,
                                  "needs_user_input": rep.needs_user_input})


# ------------------------------------------------------------------ review
def classify_hazards(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    r = classify(_facts(ctx), d.rules)
    ctx.classification = _j(r)
    ctx.invalidate("classify_hazards")
    ctx.mark_done("classify_hazards")
    hz = [f"{c.label}({c.status})" for c in r.kr_hazmat]
    osh = [f"{c.label}({c.status})" for c in r.kr_osh]
    return ToolResult(True, f"위험물 후보 {hz or '없음'}; 안전보건규칙 후보 {osh or '없음'}",
                      {"kr_hazmat": len(r.kr_hazmat), "kr_osh": len(r.kr_osh)})


def calculate_quantity(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    rq = ctx.request
    try:
        tq = total_quantity(rq.per_container, rq.unit, rq.count)
    except Exception as e:
        return ToolResult(False, f"수량 입력 오류: {e}", error_code="bad_quantity")
    f = _facts(ctx)
    cls = ClassificationResult.model_validate(ctx.classification)
    out = {"total": str(tq.total), "total_base": str(tq.total_base), "dq": []}
    # S11: a candidate whose CLASSIFICATION input is missing (e.g. specific gravity) is still shown,
    # with the classification gap and the unit-CONVERSION gap reported separately.
    cand_status = {}
    for c in cls.kr_hazmat:
        if c.item_id and c.status in ("met", "review_required", "insufficient_data"):
            cand_status.setdefault(c.item_id, (c.status, c.missing))
    for item in sorted(cand_status):
        cstat, cmissing = cand_status[item]
        opts, held = resolve_dq(item, f, d.rules)
        for o in opts:
            m = dq_multiple(tq, o.value, o.unit, physical_state=f.physical_state, density_g_per_ml=f.density_g_per_ml,
                            item_id=item, dq_variant=o.variant)
            out["dq"].append({"item_id": item, "variant": o.variant, "dq": f"{o.value} {o.unit}", "status": m.status,
                              "multiple": str(m.multiple) if m.multiple else None,
                              "held_reason": m.held_reason,                     # conversion gap (e.g. density_missing)
                              "classification_status": cstat,
                              "classification_missing": cmissing,              # classification gap (e.g. specific_gravity)
                              "notes": m.notes + (["분류 미확정 — 배수는 해당 품명일 경우의 참고값"] if cstat != "met" else []),
                              "selection_held": held})
    items = set(cand_status)
    if not items:
        out["note"] = "위험물 품명 후보가 없어 지정수량 배수를 계산하지 않음(위험물 아님을 확정한 것은 아님)"
    ctx.quantity = out
    ctx.mark_done("calculate_quantity")
    held = [x for x in out["dq"] if x["status"] == "held"]
    return ToolResult(True, f"총량 {tq.total}; 배수 {[(x['variant'], x['multiple']) for x in out['dq']]}" + (f"; 보류 {len(held)}" if held else ""), out)


def query_inventory(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    f = _facts(ctx)
    with d.sm() as s:
        repo = WorkspaceRepository(s, ctx.workspace_id)
        same_doc = s.scalar(select(SdsDocument).where(SdsDocument.workspace_id == ctx.workspace_id,
                                                      SdsDocument.sha256 == ctx.doc["sha256"],
                                                      SdsDocument.product_id.is_not(None)))
        name = re.sub(r"\s+", "", f.name).lower()
        same_name = [p for p in s.scalars(select(Product).where(Product.workspace_id == ctx.workspace_id))
                     if re.sub(r"\s+", "", p.name).lower() == name]
        cas = {c.cas for c in f.components if c.cas}
        sub = []
        if cas:
            for pc in s.scalars(select(ProductComponent).where(ProductComponent.workspace_id == ctx.workspace_id,
                                                               ProductComponent.cas.in_(cas))):
                sub.append({"product_id": pc.product_id, "cas": pc.cas})
        locs = {}
        cand_ids = {p.id for p in same_name} | ({same_doc.product_id} if same_doc else set())
        for pid in cand_ids:
            locs[pid] = [i.location_id for i in s.scalars(select(InventoryItem).where(
                InventoryItem.workspace_id == ctx.workspace_id, InventoryItem.product_id == pid, InventoryItem.status == "active"))]
    out = {"same_document_product_id": same_doc.product_id if same_doc else None,
           "same_name_products": [p.id for p in same_name], "same_substance_cas": sub, "locations": locs}
    ctx.inventory = out
    ctx.mark_done("query_inventory")
    if out["same_document_product_id"] or out["same_name_products"]:
        ctx.observe("같은 SDS 또는 같은 제품명이 이미 등록됨 → 거래 유형(추가 구매/다른 장소/개정본/다른 제품) 확인 필요")
    return ToolResult(True, f"동일 SDS 제품 {out['same_document_product_id']}, 동일 제품명 {out['same_name_products']}, "
                            f"같은 물질(CAS) 포함 제품 {len({x['product_id'] for x in sub})}개(물질 일치 ≠ 제품 일치)", out)


class StorageArgs(BaseModel):
    location_id: Optional[str] = None


def query_storage(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    loc_id = StorageArgs.model_validate(args).location_id or ctx.request.location_id
    with d.sm() as s:
        repo = WorkspaceRepository(s, ctx.workspace_id)
        loc = repo.location(loc_id) if loc_id else None
        if loc is None:
            return ToolResult(False, "보관장소 없음(작업공간 밖이거나 미지정)", error_code="unknown_location")
        inv = [{"inventory_item_id": i.id, "product_id": p.id, "product_name": p.name, "facts": p.facts_json,
                "hazmat_item_id": i.hazmat_item_id} for i, p in repo.inventory_at(loc.id)]
        info = {"location_id": loc.id, "name": loc.name, "facility_type": loc.facility_type,
                "licensed_hazmat_facility": loc.licensed_hazmat_facility,
                "recognition_distance_m": str(loc.recognition_distance_m) if loc.recognition_distance_m is not None else None,
                "inventory": inv}
    ctx.storage = info
    ctx.mark_done("query_storage")
    return ToolResult(True, f"{info['name']}({info['facility_type']}), 기존 제품 {len(inv)}개", {"count": len(inv)})


def _class_of(item_id: Optional[str]) -> Optional[int]:
    m = re.match(r"DG-(\d)-", item_id or "")
    return int(m.group(1)) if m else None


def check_storage_compatibility(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    st = ctx.storage
    new = _facts(ctx)
    existing = []
    classes: dict[str, set[int]] = {}
    for it in st["inventory"]:
        pf = ProductFacts.model_validate({**it["facts"], "product_key": it["product_id"]})
        existing.append(pf)
        c = _class_of(it["hazmat_item_id"])
        if c:
            classes[it["product_id"]] = {c}
    cls = ClassificationResult.model_validate(ctx.classification)
    new_classes = {c.hazmat_class for c in cls.kr_hazmat if c.item_id and c.status == "met" and c.hazmat_class}
    if new_classes:
        classes[new.product_key] = new_classes
    strategy = ctx.compat_strategy
    scope_note = None
    if strategy in ("B_llm_scope", "C_llm_scope_validated"):
        restr = [(p.name, ev) for p in [new] + existing for ev in (p.incompatible_materials or []) if not ev.scope]
        valid = ("storage_incompatibility", "chemical_mixing", "direct_contact", "spill_interaction",
                 "handling", "environmental", "unclear")

        def apply(items, pool, source):
            for it in items:
                if 0 <= it.index < len(pool):
                    ev = pool[it.index][1]
                    ev.scope = it.scope if it.scope in valid else "unclear"
                    ev.scope_quote, ev.scope_source = it.scope_quote, "llm"

        if restr and d.llm is not None:
            try:
                apply(interpret_scopes(d.llm, [(n, ev.text) for n, ev in restr]), restr, "primary")
            except QuotaExhausted as e:
                return ToolResult(False, f"한도 소진 {e.kind}", {"kind": e.kind, "detail": e.detail,
                                  "retry_after": e.retry_after.isoformat() if e.retry_after else None},
                                  error_code="quota_exhausted")
            except ProviderError as e:
                scope_note = f"범위 해석 LLM 실패({e.code}) — 범위 미확인으로 처리"
            # escalate ONLY restrictions that actually matched another product and stayed unclear
            unclear = []
            if d.escalation is not None and "compat_scope" not in ctx.escalated:
                pre = review_location(new, existing, LocationInfo(location_id=st["location_id"], name=st["name"],
                                      facility_type=st["facility_type"], licensed_hazmat_facility=st["licensed_hazmat_facility"]),
                                      hazmat_classes=classes, rules=d.rules, strategy=strategy)
                hit = {f.sds_evidence.text for p in pre.pairs for f in p.findings
                       if f.kind == "sds_evidence" and f.sds_evidence and f.scope in (None, "unclear")}
                unclear = [(n, ev) for n, ev in restr if ev.scope in (None, "unclear") and ev.text in hit]
            if unclear:
                ctx.escalated.append("compat_scope")
                try:
                    apply(interpret_scopes(d.escalation, [(n, ev.text) for n, ev in unclear]), unclear, "escalation")
                    ctx.observe(f"범위 미확인 {len(unclear)}건 → 외부 모델로 보완")
                except (ProviderError, QuotaExhausted) as e:
                    ctx.observe(f"범위 보완 실패/생략: {e}")
        elif restr:
            scope_note = "LLM 없음 — 범위 미확인으로 처리"
    loc = LocationInfo(location_id=st["location_id"], name=st["name"], facility_type=st["facility_type"],
                       licensed_hazmat_facility=st["licensed_hazmat_facility"])
    r = review_location(new, existing, loc, hazmat_classes=classes, rules=d.rules, strategy=strategy)
    ctx.compatibility = _j(r) | {"strategy": strategy, "scope_note": scope_note}
    ctx.mark_done("check_storage_compatibility")
    if r.overall in ("conflict_detected", "conditional_review", "insufficient_data"):
        ctx.observe(f"혼재 검토 {r.overall} — 승인 패키지에 표시, 장소 변경 여부는 사람이 결정")
    return ToolResult(True, f"전체 {r.overall}; 쌍별 {[(p.existing_product, p.result) for p in r.pairs]}",
                      {"overall": r.overall})


def review_ppe_tool(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    x = SdsExtraction.model_validate(ctx.extraction or {})
    from app.rules_engine.facts import Evidence
    s8 = [Evidence(section=8, page=f.page, text=f.quote or f.value or "") for f in x.ppe_statements
          if f.status in ("extracted", "user_confirmed")]
    r = review_ppe(s8 or None, d.rules)
    ctx.ppe = _j(r)
    ctx.invalidate("review_ppe")
    ctx.mark_done("review_ppe")
    return ToolResult(True, f"보호구 {[(i.category, i.status) for i in r.items if i.status != 'not_provided']}", {})


def select_safety_signs(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    from app.rules_engine.ppe import PpeReview
    cls = ClassificationResult.model_validate(ctx.classification)
    ppe = PpeReview.model_validate(ctx.ppe) if ctx.ppe else None
    signs = select_signs(cls, ppe, d.rules)
    ctx.signs = _j(signs)
    ctx.invalidate("select_safety_signs")
    ctx.mark_done("select_safety_signs")
    return ToolResult(True, f"표지 후보 {[(s.sign_no, s.candidate_type) for s in signs]}", {"count": len(signs)})


class DimArgs(BaseModel):
    recognition_distance_m: Optional[str] = None


def calculate_sign_dimensions(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    a = DimArgs.model_validate(args)
    L = a.recognition_distance_m or ctx.request.recognition_distance_m or (ctx.storage or {}).get("recognition_distance_m")
    if ctx.request.skip_sign_dimensions:
        ctx.checklist["calculate_sign_dimensions"] = "skipped"
        return ToolResult(True, "사용자가 규격 계산 생략을 선택", {})
    if L is None:
        return ToolResult(False, "인식거리 L 없음", error_code="distance_missing")
    out = []
    try:
        for s in ctx.signs or []:
            model = model_for_sign(s["sign_no"], d.rules)
            r = minimum_dimensions(model, L, "m", sign_no=s["sign_no"])
            out.append({"sign_no": s["sign_no"], "model": model, "status": r.status, "L_m": str(L),
                        "minimum_mm": {k: v for k, v in r.minimum_rounded_up_mm.items()},
                        "formula": r.formula, "unresolved": r.unresolved, "notes": r.notes,
                        "verified_compliant_final": False})
    except DimensionError as e:
        return ToolResult(False, f"규격 계산 오류: {e}", error_code="bad_distance")
    ctx.sign_dims = out
    ctx.mark_done("calculate_sign_dimensions")
    return ToolResult(True, f"L={L} m, {len(out)}종 최소 규격 계산", {"count": len(out)})


# ------------------------------------------------------------------ pause tools
class QuestionsArgs(BaseModel):
    questions: list[Question]


def request_user_input(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    a = QuestionsArgs.model_validate(args)
    ctx.questions = a.questions
    ctx.resume_state = ctx.state if ctx.state != "waiting_for_input" else ctx.resume_state
    return ToolResult(True, f"사용자 확인 요청 {len(a.questions)}건", {"qids": [q.qid for q in a.questions]},
                      pause="waiting_for_input")


def request_approval(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    pkg = build_package(ctx)
    ctx.package = pkg
    ctx.package_hash = canonical_hash(pkg)
    return ToolResult(True, f"승인 패키지 해시 {ctx.package_hash[:12]}…", {"package_hash": ctx.package_hash},
                      pause="waiting_for_approval")


# ------------------------------------------------------------------ restricted write
def register_chemical(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    """Single transaction; idempotent on (workspace, package hash)."""
    tt = ctx.request.transaction_type or "new_product"
    with d.sm() as s, s.begin():
        existing = s.scalar(select(Registration).where(Registration.workspace_id == ctx.workspace_id,
                                                       Registration.package_sha256 == ctx.package_hash))
        if existing:
            ctx.registration = {"registration_id": existing.id, "product_id": existing.product_id,
                                "inventory_item_id": existing.inventory_item_id, "transaction_type": existing.transaction_type,
                                "idempotent_replay": True}
            return ToolResult(True, "이미 등록된 요청(멱등) — 새 기록을 만들지 않음", ctx.registration)
        appr = s.get(Approval, ctx.approval_id)
        f = _facts(ctx)
        doc = s.get(SdsDocument, ctx.doc["document_id"])
        if tt == "new_product":
            pid = f"prd-{uuid.uuid4().hex[:12]}"
            prod = Product(id=pid, workspace_id=ctx.workspace_id, product_key=pid, name=f.name,
                           supplier=(ctx.extraction or {}).get("supplier", {}).get("value"),
                           sds_revision_date=(ctx.extraction or {}).get("revision_date", {}).get("value"),
                           facts_json=ctx.facts, classification_json=ctx.classification, registered_by_run_id=ctx.run_id)
            for c in f.components:
                prod.components.append(ProductComponent(workspace_id=ctx.workspace_id, name=c.name, cas=c.cas,
                                                        conc_min=c.conc.lo if c.conc else None, conc_max=c.conc.hi if c.conc else None,
                                                        conc_unit=c.conc_unit, confidential=c.confidential))
            s.add(prod)
            s.flush()
        else:
            pid = ctx.request.existing_product_id
            prod = s.get(Product, pid) if pid else None
            if prod is None or prod.workspace_id != ctx.workspace_id:
                raise ValueError("기존 제품을 찾을 수 없음")
        if doc is not None and doc.product_id is None:
            doc.product_id = pid
        if tt == "sds_revision" and doc is not None:
            prev = s.scalar(select(SdsDocument).where(SdsDocument.workspace_id == ctx.workspace_id,
                                                      SdsDocument.product_id == pid, SdsDocument.id != doc.id)
                            .order_by(SdsDocument.created_at.desc()))
            doc.product_id, doc.supersedes_id = pid, prev.id if prev else None
            prod.facts_json, prod.classification_json = ctx.facts, ctx.classification
        inv_id = None
        if tt in ("new_product", "additional_purchase", "new_location"):
            dq_items = [x for x in (ctx.quantity or {}).get("dq", []) if x["status"] == "calculated"]
            inv_id = f"inv-{uuid.uuid4().hex[:12]}"
            s.add(InventoryItem(id=inv_id, workspace_id=ctx.workspace_id, product_id=pid, location_id=ctx.request.location_id,
                                per_container=Decimal(ctx.request.per_container), unit=ctx.request.unit,
                                container_count=ctx.request.count,
                                hazmat_item_id=dq_items[0]["item_id"] if len({x["item_id"] for x in dq_items}) == 1 else None))
            s.flush()
        reg = Registration(id=f"reg-{uuid.uuid4().hex[:12]}", workspace_id=ctx.workspace_id, run_id=ctx.run_id,
                           package_sha256=ctx.package_hash, approval_id=appr.id, transaction_type=tt, product_id=pid,
                           inventory_item_id=inv_id, sds_document_id=doc.id if doc else None)
        s.add(reg)
        appr.consumed = True
    # verify by re-reading
    with d.sm() as s:
        r = s.get(Registration, reg.id)
        ok = r is not None and s.get(Product, r.product_id) is not None and (inv_id is None or s.get(InventoryItem, inv_id) is not None)
    if not ok:
        return ToolResult(False, "등록 후 재조회 검증 실패", error_code="verify_failed")
    ctx.registration = {"registration_id": reg.id, "product_id": pid, "inventory_item_id": inv_id, "transaction_type": tt,
                        "idempotent_replay": False}
    return ToolResult(True, f"등록 완료({tt}) 제품 {pid}" + (f", 재고 {inv_id}" if inv_id else ""), ctx.registration)


def generate_documents(ctx: RunContext, args: dict, d: ToolDeps) -> ToolResult:
    from app.docgen.generate import generate_all
    results = generate_all(ctx, d)
    ctx.documents = results
    bad = [r for r in results if r["status"] != "verified"]
    if bad:
        return ToolResult(False, f"문서 검증 실패 {[(b['kind'], b.get('error')) for b in bad]}", {"documents": results},
                          error_code="doc_verify_failed", retryable=True)
    return ToolResult(True, f"문서 {len(results)}건 생성·검증", {"documents": [(r["kind"], r["filename"]) for r in results]})
