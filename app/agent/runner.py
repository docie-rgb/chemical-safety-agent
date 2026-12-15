"""Agent runner: deterministic state machine around an LLM (or fixed) policy.

The runner owns state transitions, persistence and pauses. The policy only proposes the next
tool; the guard decides whether it may run. Every step is checkpointed to review_runs.state_json
and traced to run_events, so a run can resume after a crash or restart.
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import sessionmaker

from app.config import Limits
from app.db.models import Approval, ReviewRun, RunEvent, SdsDocument, User
from app.db.repository import WorkspaceRepository
from app.extraction.schema import SdsExtraction, XComponent, XField
from app.llm.base import ProviderError
from app.llm.budget import BudgetExceeded, BudgetGuard, Reservation
from app.llm.quota import QuotaExhausted
from app.llm.client import LlmClient
from app.pdf.parser import UploadRejected, validate_upload
from app.tools.impl import ToolDeps, ToolResult
from app.tools.registry import REGISTRY

from .context import (ACTIVE_STATES, PAUSE_STATES, TERMINAL_STATES, Question, RunContext, RunRequest,
                      build_package, canonical_hash)
from .answer_check import AnswerRejected, check_field_answer
from .guard import call_signature, check
from .policy import Action, FixedPolicy, GatedPolicy, LlmPolicy

LEASE = timedelta(minutes=5)


from app.extraction.validate import _SCALARS as SCALAR_FIELDS  # noqa: E402


class RunError(RuntimeError):
    def __init__(self, code: str, msg: str):
        super().__init__(msg)
        self.code = code


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Runner:
    """deps_factory(ctx, trace) -> ToolDeps (builds the LLM client for the run's mode)."""

    def __init__(self, sm: sessionmaker, limits: Limits, upload_dir: Path,
                 deps_factory: Callable[[RunContext, Callable], ToolDeps],
                 budget: Optional[BudgetGuard] = None, clock: Callable[[], datetime] = _now):
        self.sm, self.limits, self.upload_dir = sm, limits, upload_dir
        self.deps_factory, self.budget, self.clock = deps_factory, budget, clock
        self.fixed = FixedPolicy()

    # ------------------------------------------------------------------ trace / persistence
    def _event(self, ctx: RunContext, kind: str, name: str, payload: dict) -> None:
        with self.sm() as s, s.begin():
            seq = (s.scalar(select(func.max(RunEvent.seq)).where(RunEvent.run_id == ctx.run_id)) or 0) + 1
            s.add(RunEvent(workspace_id=ctx.workspace_id, run_id=ctx.run_id, seq=seq, kind=kind, name=name,
                           payload=payload, created_at=self.clock()))

    def _save(self, ctx: RunContext, *, release: bool = False) -> None:
        with self.sm() as s, s.begin():
            run = s.get(ReviewRun, ctx.run_id)
            run.state = ctx.state
            run.state_json = ctx.model_dump(mode="json")
            run.iterations = ctx.total_iterations
            run.target_location_id = ctx.request.location_id
            run.updated_at = self.clock()
            if release:
                run.lease_expires_at = None

    def load(self, run_id: str, workspace_id: str) -> RunContext:
        with self.sm() as s:
            run = s.get(ReviewRun, run_id)
            if run is None or run.workspace_id != workspace_id:
                raise RunError("not_found", "실행을 찾을 수 없음")
            return RunContext.model_validate(run.state_json)

    def _acquire(self, run_id: str) -> bool:
        now = self.clock()
        with self.sm() as s, s.begin():
            r = s.execute(update(ReviewRun).where(ReviewRun.id == run_id,
                                                  (ReviewRun.lease_expires_at.is_(None)) | (ReviewRun.lease_expires_at < now))
                          .values(lease_expires_at=now + LEASE))
            return r.rowcount == 1

    def _transition(self, ctx: RunContext, new: str, why: str) -> None:
        old = ctx.state
        ctx.state = new
        ctx.version += 1
        if new in PAUSE_STATES or old in PAUSE_STATES:
            ctx.segment_iterations = 0
        self._event(ctx, "transition", f"{old}->{new}", {"reason": why})

    # ------------------------------------------------------------------ start
    def start(self, *, workspace_id: str, user_id: str, data: bytes, mode: str, request: Optional[dict] = None,
              policy: str = "gated", compat_strategy: str = "C_llm_scope_validated") -> RunContext:
        if mode == "live":
            mode = "cloud"                       # legacy name
        if mode not in ("local", "cloud", "hybrid", "demo", "mock"):
            raise RunError("bad_mode", f"알 수 없는 실행 모드 {mode}")
        rq = RunRequest.model_validate(request or {})
        if mode == "cloud" and not rq.external_permitted():
            raise RunError("transmission_denied",
                           "Cloud 모드는 가상·공개·허가된 자료에 외부 전송을 명시적으로 허용한 경우에만 사용 가능")
        try:
            validate_upload(data, self.limits)
        except UploadRejected as e:
            raise RunError(e.code, str(e))
        import hashlib
        sha = hashlib.sha256(data).hexdigest()
        run_id = str(uuid.uuid4())
        with self.sm() as s, s.begin():
            if s.get(User, user_id) is None or s.get(User, user_id).workspace_id != workspace_id:
                raise RunError("forbidden", "사용자·작업공간 불일치")
            doc = s.scalar(select(SdsDocument).where(SdsDocument.workspace_id == workspace_id, SdsDocument.sha256 == sha))
            if doc is None:
                key = f"{uuid.uuid4().hex}.pdf"         # never the user's filename
                (self.upload_dir / key).write_bytes(data)
                doc = SdsDocument(id=str(uuid.uuid4()), workspace_id=workspace_id, sha256=sha, storage_key=key,
                                  size_bytes=len(data))
                s.add(doc)
                s.flush()
            s.add(ReviewRun(id=run_id, workspace_id=workspace_id, user_id=user_id, mode=mode, state="created",
                            sds_document_id=doc.id, state_json={}))
            doc_info = {"sha256": sha, "document_id": doc.id, "storage_key": doc.storage_key,
                        "existing_product_id": doc.product_id}
        ctx = RunContext(run_id=run_id, workspace_id=workspace_id, user_id=user_id, mode=mode, policy=policy,
                         compat_strategy=compat_strategy, doc=doc_info, request=RunRequest.model_validate(request or {}))
        ctx.request = rq
        self._save(ctx)
        self._event(ctx, "transition", "start", {"mode": mode, "policy": policy, "doc_sha256": sha[:16],
                                                 "data_class": rq.data_class, "external_permitted": rq.external_permitted(),
                                                 "duplicate_document": bool(doc_info["existing_product_id"])})
        return ctx

    # ------------------------------------------------------------------ main loop
    def advance(self, run_id: str, workspace_id: str) -> RunContext:
        ctx = self.load(run_id, workspace_id)
        if ctx.state not in ACTIVE_STATES:
            return ctx
        if not self._acquire(run_id):
            raise RunError("busy", "다른 작업자가 이 실행을 처리 중")
        try:
            ctx = self._loop(ctx)
        finally:
            self._save(ctx, release=True)
        return ctx

    def _llm_trace(self, ctx: RunContext) -> Callable[[str, dict], None]:
        return lambda kind, payload: self._event(ctx, kind, payload.get("purpose", kind), payload)

    def _loop(self, ctx: RunContext) -> RunContext:
        try:
            deps = self.deps_factory(ctx, self._llm_trace(ctx))
        except ProviderError as e:          # e.g. live disabled / no key / local server down
            ctx.error = f"모델 공급자 사용 불가: {e}"
            self._transition(ctx, "blocked", ctx.error)
            return ctx
        ctx.escalation_available = deps.escalation is not None
        llm_policy = LlmPolicy(deps.llm) if (ctx.policy == "agent" and deps.llm is not None) else None
        gated = GatedPolicy(deps.llm) if ctx.policy == "gated" else None
        policy_failures = 0
        while ctx.state in ACTIVE_STATES:
            self._auto_transition(ctx)
            if ctx.state not in ACTIVE_STATES:
                break
            locations = self._locations(ctx)
            action: Optional[Action] = None
            if llm_policy and policy_failures < 2 and ctx.state in ("created", "extracting", "validating", "reviewing"):
                try:
                    action = llm_policy.propose(ctx)
                except (ProviderError, BudgetExceeded, QuotaExhausted) as e:
                    policy_failures += 1
                    self._event(ctx, "policy", "llm_policy_error", {"error": str(e)[:200]})
            if action is None:
                action = (gated or self.fixed).next(ctx, locations)
                if action is None:
                    if self._auto_transition(ctx, force=True):
                        continue
                    ctx.error = f"{ctx.state}: 다음 행동 없음"
                    self._transition(ctx, "failed", ctx.error)
                    break
            decision = check(ctx, action.tool, action.args, self.sm, self.limits)
            self._event(ctx, "guard", action.tool, {"ok": decision.ok, "code": decision.code, "reason": decision.reason,
                                                    "source": action.source, "purpose": action.purpose})
            ctx.segment_iterations += 1
            ctx.total_iterations += 1
            if not decision.ok:
                if decision.fatal:
                    ctx.error = decision.reason
                    self._transition(ctx, "blocked", decision.reason)
                    break
                if action.source == "llm":
                    policy_failures += 1           # invalid proposal → next time the fixed policy decides
                    ctx.observe(f"거부된 제안 {action.tool}: {decision.reason}")
                    continue
                ctx.error = f"고정 정책 행동이 거부됨: {decision.code} {decision.reason}"
                self._transition(ctx, "failed", ctx.error)
                break
            if action.source == "llm":
                policy_failures = 0
            self._execute(ctx, action, decision.args or {}, deps)
            self._save(ctx)
        for key, client in (("primary", deps.llm), ("escalation", deps.escalation)):
            if client is not None:
                prev = ctx.llm_totals.get(key, {})
                ctx.llm_totals[key] = {k: int(prev.get(k, 0)) + int(v) for k, v in client.totals.items()}
                ctx.llm_totals[key + "_model"] = f"{client.provider_name}:{client.provider.model}"
        return ctx

    def _execute(self, ctx: RunContext, action: Action, args: dict, deps: ToolDeps) -> None:
        spec = REGISTRY[action.tool]
        sig = call_signature(action.tool, args, ctx)
        try:
            res: ToolResult = spec.handler(ctx, args, deps)
        except Exception as e:  # tool crash → recorded, retried within limits
            res = ToolResult(False, f"도구 오류 {type(e).__name__}: {str(e)[:200]}", error_code="exception", retryable=True)
        ctx.recent_calls = (ctx.recent_calls + [sig])[-5:]
        self._event(ctx, "tool_call", action.tool, {"args": _safe_args(args), "ok": res.ok, "summary": res.summary[:400],
                                                    "error_code": res.error_code, "source": action.source})
        if res.ok:
            ctx.successful_calls[sig] = res.summary[:120]
            ctx.observe(f"{action.tool}: {res.summary[:160]}")
            if res.pause:
                self._transition(ctx, res.pause, action.purpose)
            return
        if res.error_code == "quota_exhausted":
            ctx.quota_wait = {**res.data, "resume_state": ctx.state, "tool": action.tool}
            self._transition(ctx, "waiting_for_quota", res.summary)   # state kept; resume after reset
            return
        ctx.tool_failures[action.tool] = ctx.tool_failures.get(action.tool, 0) + 1
        ctx.observe(f"{action.tool} 실패: {res.summary[:160]}")
        if not res.retryable or ctx.tool_failures[action.tool] > self.limits.max_retries_per_tool:
            if action.tool in ("extract_sds",) and res.error_code in ("llm_error", "no_llm"):
                ctx.questions = []
                self._transition(ctx, "failed", f"추출 불가: {res.summary}")
            elif action.tool == "calculate_sign_dimensions" and res.error_code in ("distance_missing", "bad_distance"):
                ctx.request.recognition_distance_m = None
                ctx.questions = [Question(qid="request:recognition_distance_m", field="recognition_distance_m",
                                          prompt="표지 인식거리 L(m)을 다시 입력하거나 '생략'", reason=res.summary)]
                ctx.resume_state = ctx.state
                self._transition(ctx, "waiting_for_input", res.summary)
            elif action.tool == "calculate_quantity" and res.error_code == "bad_quantity":
                ctx.request.per_container = ctx.request.unit = ctx.request.count = None
                ctx.resume_state = ctx.state
                ctx.questions = [Question(qid="request:quantity", field="quantity", prompt="수량을 다시 입력하세요 (예: 18 L 2)", reason=res.summary)]
                self._transition(ctx, "waiting_for_input", res.summary)
            elif action.tool == "query_storage" and res.error_code == "unknown_location":
                ctx.request.location_id = None
            elif action.tool in ("register_chemical", "generate_documents"):
                ctx.error = res.summary
                self._transition(ctx, "failed", res.summary)
            else:
                ctx.error = res.summary
                self._transition(ctx, "failed", res.summary)

    def _auto_transition(self, ctx: RunContext, force: bool = False) -> bool:
        st, cl = ctx.state, ctx.checklist
        if st == "created":
            self._transition(ctx, "extracting", "문서 처리 시작")
            return True
        if st == "extracting" and cl["extract_sds"] == "done":
            self._transition(ctx, "validating", "추출 완료")
            return True
        if st == "validating" and cl["validate_sds"] == "done" and cl["extract_sds"] == "done":
            v = ctx.validation or {}
            if not v.get("needs_user_input") or force:
                if v.get("missing_required") and force:
                    # L2.1 (D4): mandatory fields the reviewer already answered as unavailable → blocked, not failed
                    answered = {a["qid"] for a in ctx.answers}
                    missing = sorted({f.split("[")[0] for f in v["missing_required"]})
                    if missing and all(f"field:{f}" in answered for f in missing):
                        ctx.error = f"필수 정보 없음(SDS·검토자 모두 확인 불가): {', '.join(missing)}"
                        self._transition(ctx, "blocked", ctx.error)
                        return True
                    return False
                self._transition(ctx, "reviewing", "검증 통과" if not v.get("needs_user_input") else "남은 불일치는 검토 패키지에 표시")
                return True
        if st == "validating" and cl["validate_sds"] == "stale":
            cl["validate_sds"] = "pending"
        if st == "approved":
            self._transition(ctx, "registering", "승인 확인")
            return True
        if st == "registering" and ctx.registration:
            self._transition(ctx, "generating_documents", "등록 완료")
            return True
        if st == "generating_documents" and ctx.documents and all(d["status"] == "verified" for d in ctx.documents):
            self._transition(ctx, "completed", "문서 검증 완료")
            self._settle(ctx)
            return True
        return False

    def _settle(self, ctx: RunContext) -> None:
        rid = ctx.llm_totals.get("reservation_id")
        if rid and self.budget:
            spent = self.budget.settle(Reservation(id=rid, run_id=ctx.run_id, reserved_usd=Decimal(ctx.llm_totals["reserved_usd"])))
            ctx.llm_totals["settled_usd"] = str(spent)

    def _locations(self, ctx: RunContext) -> list[tuple[str, str]]:
        with self.sm() as s:
            return [(l.id, l.name) for l in WorkspaceRepository(s, ctx.workspace_id).locations()]

    # ------------------------------------------------------------------ human input
    def answer(self, run_id: str, workspace_id: str, user_id: str, answers: dict[str, str]) -> RunContext:
        ctx = self.load(run_id, workspace_id)
        if ctx.state != "waiting_for_input":
            raise RunError("state", "입력 대기 상태가 아님")
        if not self._acquire(run_id):
            raise RunError("busy", "처리 중")
        try:
            open_q = {q.qid: q for q in ctx.questions}
            unknown = set(answers) - set(open_q)
            if unknown:
                raise RunError("bad_answer", f"알 수 없는 질문 {sorted(unknown)}")
            for qid, val in answers.items():       # L2 (D2): check every answer before applying any
                q = open_q[qid]
                if qid.startswith("field:"):
                    try:
                        check_field_answer(q.field, val or "")
                    except AnswerRejected as e:
                        self._event(ctx, "human_input", "answer_rejected", {"qid": qid, "reason": str(e)})
                        raise RunError("bad_answer", f"{q.field}: {e}")
            for qid, val in answers.items():
                self._apply_answer(ctx, open_q[qid], (val or "").strip())
                ctx.answers.append({"qid": qid, "value": (val or "").strip()[:500], "by": user_id})
            remaining = [q for q in ctx.questions if q.qid not in answers]
            ctx.questions = remaining
            self._event(ctx, "human_input", "answer", {"qids": sorted(answers)})
            if ctx.state == "cancelled":
                return ctx
            if not remaining:
                back = ctx.resume_state or "reviewing"
                ctx.resume_state = None
                self._transition(ctx, back, "사용자 입력 반영")
        finally:
            self._save(ctx, release=True)
        return self.advance(run_id, workspace_id) if ctx.state in ACTIVE_STATES else ctx

    def _apply_answer(self, ctx: RunContext, q: Question, val: str) -> None:
        r = ctx.request
        if q.qid == "request:quantity":
            m = re.fullmatch(r"([\d.]+)\s*(mL|L|g|kg|ml|l|KG|Kg)\s+(\d+)", val)
            if not m:
                raise RunError("bad_answer", "형식: '18 L 2'")
            r.per_container, r.unit, r.count = m.group(1), m.group(2), int(m.group(3))
            ctx.checklist["calculate_quantity"] = "pending"
            ctx.invalidate("quantity")
        elif q.qid == "request:location_id":
            loc = val.split("|")[0]
            with self.sm() as s:
                if WorkspaceRepository(s, ctx.workspace_id).location(loc) is None:
                    raise RunError("bad_answer", "작업공간에 없는 장소")
            self._set_location(ctx, loc)
        elif q.qid == "request:recognition_distance_m":
            if val in ("생략", "skip"):
                r.skip_sign_dimensions = True
            else:
                try:
                    d = Decimal(val)
                except InvalidOperation:
                    raise RunError("bad_answer", "숫자(m) 또는 '생략'")
                if d <= 0:
                    raise RunError("bad_answer", "0보다 커야 함")
                r.recognition_distance_m = str(d)
            ctx.checklist["calculate_sign_dimensions"] = "pending"
        elif q.qid == "request:transaction_type":
            if val == "cancel":
                self._transition(ctx, "cancelled", "사용자가 중복 등록 취소")
                return
            if val not in ("additional_purchase", "new_location", "sds_revision", "new_product"):
                raise RunError("bad_answer", "거래 유형 선택지 밖")
            r.transaction_type = val
            if val != "new_product":
                inv = ctx.inventory or {}
                r.existing_product_id = inv.get("same_document_product_id") or (inv.get("same_name_products") or [None])[0]
        elif q.qid.startswith("field:"):
            self._apply_field(ctx, q.field, val)
            ctx.checklist["validate_sds"] = "pending"
            ctx.invalidate("validate_sds")
        else:
            raise RunError("bad_answer", f"처리할 수 없는 질문 {q.qid}")

    def _apply_field(self, ctx: RunContext, field: str, val: str) -> None:
        x = SdsExtraction.model_validate(ctx.extraction or {})
        status = "not_provided" if val in ("자료 없음", "정보 없음") else "not_applicable" if val == "해당 없음" else "user_confirmed"
        uf = lambda v: XField(value=v if status == "user_confirmed" else None, status=status, source="user")  # noqa: E731
        field = field.split("[")[0]
        if field in SCALAR_FIELDS:
            # every field validation can ask about must be answerable (pilot: hazmat_statement dead end)
            setattr(x, field, uf(val))
        elif field in ("storage_conditions", "ppe_statements"):
            setattr(x, field, [] if status != "user_confirmed" else
                    [XField(value=ln.strip(), status="user_confirmed", source="user") for ln in val.splitlines() if ln.strip()])
        elif field == "h_codes":
            x.h_codes = [] if status != "user_confirmed" else [XField(value=h.strip(), status="user_confirmed", source="user")
                                                            for h in val.split(",") if h.strip()]
            if status != "user_confirmed":
                x.signal_word = XField(status="user_confirmed", source="user", value="해당 없음")
        elif field == "incompatible_materials":
            x.section10_status = "not_provided" if status == "not_provided" else "user_confirmed"
            from app.extraction.schema import XRestriction
            x.incompatible_materials = [] if status != "user_confirmed" else [
                XRestriction(text=val, status="user_confirmed", scope=None)]
        elif field == "components":
            comps = []
            for line in val.splitlines():
                parts = [p.strip() for p in line.split("|")]
                if len(parts) != 3:
                    raise RunError("bad_answer", "성분 형식: 물질명 | CAS | 함유량 단위")
                conf = parts[1] in ("영업비밀", "")
                m = re.fullmatch(r"(.+?)\s*(wt%|vol%|%)?", parts[2])
                # L2 (D1): an empty or '자료 없음' concentration is a not_provided status, not a crash
                conc = (XField(status="not_provided", source="user") if m is None or parts[2] in ("자료 없음", "정보 없음")
                        else XField(value=m.group(1), unit=m.group(2), status="user_confirmed", source="user"))
                comps.append(XComponent(name=XField(value=parts[0], status="user_confirmed", source="user"),
                                        cas=XField(value=None if conf else parts[1], status="confidential" if conf else "user_confirmed", source="user"),
                                        concentration=conc,
                                        confidential=conf))
            x.components = comps
        else:
            raise RunError("bad_answer", f"입력 불가 필드 {field}")
        ctx.extraction = x.model_dump(mode="json")
        ctx.extraction_version += 1
        if ctx.checklist["extract_sds"] != "done":
            ctx.checklist["extract_sds"] = "done"      # manual entry replaces extraction (scan without OCR)
            ctx.resume_state = "validating"

    def _set_location(self, ctx: RunContext, loc: str) -> list[str]:
        ctx.request.location_id = loc
        ctx.checklist["query_storage"] = "pending"
        stale = ctx.invalidate("location")
        for k in ("check_storage_compatibility", "calculate_sign_dimensions", "calculate_quantity"):
            if ctx.checklist.get(k) == "skipped":
                ctx.checklist[k] = "pending"
        return stale

    def change_location(self, run_id: str, workspace_id: str, user_id: str, location_id: str) -> RunContext:
        """Reviewer moves the planned location (e.g. after a conflict). Marks dependent checks stale."""
        ctx = self.load(run_id, workspace_id)
        if ctx.state not in ("waiting_for_approval", "reviewing", "waiting_for_input"):
            raise RunError("state", "장소를 바꿀 수 없는 상태")
        with self.sm() as s:
            if WorkspaceRepository(s, workspace_id).location(location_id) is None:
                raise RunError("bad_answer", "작업공간에 없는 장소")
        if not self._acquire(run_id):
            raise RunError("busy", "처리 중")
        try:
            stale = self._set_location(ctx, location_id)
            ctx.questions = [q for q in ctx.questions if q.qid != "request:location_id"]
            self._event(ctx, "human_input", "change_location", {"location_id": location_id, "stale": stale})
            ctx.observe(f"보관 장소 변경 → {stale} 다시 검토 필요, 기존 승인 패키지 무효")
            if ctx.state != "reviewing":
                ctx.resume_state = None
                self._transition(ctx, "reviewing", "장소 변경")
        finally:
            self._save(ctx, release=True)
        return self.advance(run_id, workspace_id)

    # ------------------------------------------------------------------ approval
    def decide(self, run_id: str, workspace_id: str, approver_id: str, package_hash: str, decision: str,
               comment: Optional[str] = None) -> RunContext:
        ctx = self.load(run_id, workspace_id)
        if ctx.state != "waiting_for_approval":
            raise RunError("state", "승인 대기 상태가 아님")
        with self.sm() as s:
            u = s.get(User, approver_id)
            if u is None or u.workspace_id != workspace_id or u.role not in ("approver", "admin"):
                raise RunError("forbidden", "승인 권한 없음")
        current = canonical_hash(build_package(ctx))
        if package_hash != ctx.package_hash or current != ctx.package_hash:
            self._event(ctx, "guard", "approval_hash", {"ok": False})
            raise RunError("hash_mismatch", "승인하려는 패키지가 현재 검토 결과와 다름 — 새로 고친 뒤 다시 확인")
        if decision not in ("approved", "rejected", "changes_requested"):
            raise RunError("bad_decision", "approved|rejected|changes_requested")
        if not self._acquire(run_id):
            raise RunError("busy", "처리 중")
        try:
            aid = str(uuid.uuid4())
            with self.sm() as s, s.begin():
                s.add(Approval(id=aid, workspace_id=workspace_id, run_id=run_id, package_sha256=current,
                               decision=decision, approver_id=approver_id, comment=(comment or "")[:1000] or None))
            self._event(ctx, "human_input", "approval", {"decision": decision, "hash": current[:16]})
            if decision == "approved":
                ctx.approval_id = aid
                self._transition(ctx, "approved", "사람 승인")
            elif decision == "rejected":
                self._transition(ctx, "cancelled", "반려")
            else:
                ctx.invalidate_approval()
                ctx.observe(f"승인자 수정 요청: {(comment or '')[:120]}")
                self._transition(ctx, "reviewing", "수정 요청")
        finally:
            self._save(ctx, release=True)
        if ctx.state == "approved":
            return self.advance(run_id, workspace_id)
        return ctx

    def cancel(self, run_id: str, workspace_id: str) -> RunContext:
        ctx = self.load(run_id, workspace_id)
        if ctx.state in TERMINAL_STATES:
            return ctx
        self._transition(ctx, "cancelled", "사용자 취소")
        self._save(ctx, release=True)
        return ctx

    def resume_quota(self, run_id: str, workspace_id: str, force: bool = False) -> RunContext:
        """Continue a run paused for quota. The quota guard still decides whether calls may proceed."""
        ctx = self.load(run_id, workspace_id)
        if ctx.state != "waiting_for_quota":
            raise RunError("state", "한도 대기 상태가 아님")
        ra = (ctx.quota_wait or {}).get("retry_after")
        if not force and ra and datetime.fromisoformat(ra) > self.clock():
            raise RunError("too_early", f"한도 재설정 전: {ra}")
        back = (ctx.quota_wait or {}).get("resume_state") or "extracting"
        ctx.quota_wait = None
        self._transition(ctx, back, "한도 대기 종료 — 재개")
        self._save(ctx)
        return self.advance(run_id, workspace_id)

    def resume_stale(self) -> list[str]:
        """On startup: continue runs left in an active state whose lease expired (crash recovery)."""
        now = self.clock()
        with self.sm() as s:
            ids = [(r.id, r.workspace_id) for r in s.scalars(select(ReviewRun).where(
                ReviewRun.state.in_(ACTIVE_STATES), (ReviewRun.lease_expires_at.is_(None)) | (ReviewRun.lease_expires_at < now)))]
            for r in s.scalars(select(ReviewRun).where(ReviewRun.state == "waiting_for_quota")):
                ra = (r.state_json.get("quota_wait") or {}).get("retry_after")
                if ra and datetime.fromisoformat(ra) <= now:
                    ids.append((r.id, r.workspace_id))
        done = []
        for rid, ws in ids:
            ctx = self.load(rid, ws)
            self._event(ctx, "transition", "resume", {"from_state": ctx.state})
            if ctx.state == "waiting_for_quota":
                self.resume_quota(rid, ws)
            else:
                self.advance(rid, ws)
            done.append(rid)
        return done


def _safe_args(args: dict) -> dict:
    out = {}
    for k, v in args.items():
        out[k] = v if k != "questions" else [q.get("qid") for q in v]
    return out
