"""Tool Guard — every tool call passes these checks in order. The LLM cannot bypass them."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

from pydantic import ValidationError
from sqlalchemy.orm import sessionmaker

from app.config import Limits
from app.db.models import Approval, Registration
from app.tools.registry import REGISTRY

from .context import RunContext, build_package, canonical_hash


@dataclass
class GuardDecision:
    ok: bool
    code: str = "ok"
    reason: str = ""
    args: Optional[dict] = None
    fatal: bool = False           # integrity failure → run blocked


def call_signature(tool: str, args: dict, ctx: RunContext) -> str:
    return canonical_hash([tool, args, ctx.extraction_version, ctx.request.model_dump()])[:16]


def check(ctx: RunContext, tool: str, args: dict, sm: sessionmaker, limits: Limits) -> GuardDecision:
    # 1. registered
    spec = REGISTRY.get(tool)
    if spec is None:
        return GuardDecision(False, "unregistered", f"등록되지 않은 도구: {tool}")
    # 2. state
    if ctx.state not in spec.states:
        return GuardDecision(False, "state_not_allowed", f"{ctx.state} 상태에서 {tool} 사용 불가")
    # 3. schema
    try:
        parsed = spec.args_model.model_validate(args or {})
    except ValidationError as e:
        return GuardDecision(False, "schema", f"입력 스키마 오류: {e.errors()[:2]}")
    pargs = json.loads(parsed.model_dump_json(exclude_none=True))
    # 4. preconditions
    if spec.precondition:
        why = spec.precondition(ctx)
        if why:
            return GuardDecision(False, "precondition", why)
    # 5. approval (restricted write)
    if tool == "register_chemical":
        d = _approval_ok(ctx, sm)
        if not d.ok:
            return d
    if tool == "generate_documents" and not ctx.registration:
        return GuardDecision(False, "precondition", "등록 완료 전 문서 생성 불가")
    # 6. duplicates
    sig = call_signature(tool, pargs, ctx)
    if spec.checklist_item and ctx.checklist.get(spec.checklist_item) == "done" and sig in ctx.successful_calls:
        return GuardDecision(False, "duplicate", f"{tool} 이미 같은 입력으로 완료")
    if tool == "extract_sds" and pargs.get("mode") == "page_retry" and set(pargs.get("groups") or []) <= set(ctx.retried_groups):
        return GuardDecision(False, "duplicate", "같은 그룹 재추출은 1회만")
    if tool == "extract_sds" and pargs.get("mode") == "escalate":
        if not ctx.escalation_available:
            return GuardDecision(False, "transmission_denied", "외부 전송 허용 없음 — 보완 불가")
        if set(pargs.get("groups") or []) <= set(ctx.escalated):
            return GuardDecision(False, "duplicate", "같은 그룹 외부 보완은 1회만")
    # 7. limits
    if ctx.segment_iterations >= limits.max_loop_iterations:
        return GuardDecision(False, "limit_iterations", f"자율 구간 반복 한도 {limits.max_loop_iterations} 도달", fatal=True)
    if ctx.total_iterations >= limits.max_loop_iterations * 3:
        return GuardDecision(False, "limit_iterations", "실행 전체 반복 한도 도달", fatal=True)
    if ctx.recent_calls[-2:] == [sig, sig]:
        return GuardDecision(False, "repeated_call", "같은 호출 연속 2회 초과")
    if ctx.tool_failures.get(tool, 0) > limits.max_retries_per_tool:
        return GuardDecision(False, "limit_retries", f"{tool} 재시도 한도 초과", fatal=True)
    return GuardDecision(True, args=pargs)


def _approval_ok(ctx: RunContext, sm: sessionmaker) -> GuardDecision:
    if not ctx.approval_id or not ctx.package_hash:
        return GuardDecision(False, "approval_missing", "유효한 승인 없음")
    current = canonical_hash(build_package(ctx))
    if current != ctx.package_hash:
        return GuardDecision(False, "approval_hash_mismatch", "승인 후 패키지 내용이 바뀜 — 승인 무효", fatal=True)
    with sm() as s:
        a = s.get(Approval, ctx.approval_id)
        if a is None or a.workspace_id != ctx.workspace_id or a.run_id != ctx.run_id:
            return GuardDecision(False, "approval_missing", "승인 기록 없음", fatal=True)
        if a.decision != "approved":
            return GuardDecision(False, "approval_rejected", "승인되지 않은 패키지", fatal=True)
        if a.package_sha256 != current:
            return GuardDecision(False, "approval_hash_mismatch", "승인 해시와 현재 패키지 해시 불일치", fatal=True)
        if a.consumed:
            reg = s.query(Registration).filter_by(approval_id=a.id).one_or_none()
            if reg is None:
                return GuardDecision(False, "approval_consumed", "이미 사용된 승인", fatal=True)
    return GuardDecision(True)
