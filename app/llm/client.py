"""LLM client: schema validation with one repair attempt, persistent quota reservation before
each call (free-tier first; paid billing not authorised), external-transmission control, and a
trace callback (no raw SDS text or keys in the trace)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError

from .base import LlmRequest, LlmResponse, Provider, ProviderError
from .pricing import UnknownModelPrice, estimate_cost
from .quota import EXTERNAL_PROVIDERS, QuotaExhausted, QuotaGuard

T = TypeVar("T", bound=BaseModel)


def estimate_tokens(text: str) -> int:
    """Conservative: ~1 token per 2 chars (Korean-heavy text tokenises densely)."""
    return len(text) // 2 + 50


class TransmissionDenied(ProviderError):
    def __init__(self, msg: str):
        super().__init__(msg, code="transmission_denied")


class LlmClient:
    def __init__(self, provider: Provider, *, quota: Optional[QuotaGuard] = None, workflow_key: str = "local",
                 run_id: Optional[str] = None, workspace_id: Optional[str] = None, allow_external: bool = False,
                 trace: Optional[Callable[[str, dict], None]] = None, budget=None, reservation=None):
        self.provider = provider
        self.provider_name = getattr(provider, "provider", "")
        self.quota, self.workflow_key = quota, workflow_key
        self.run_id, self.workspace_id = run_id, workspace_id
        self.allow_external = allow_external
        self.trace = trace or (lambda kind, payload: None)
        self.budget = budget                    # legacy paid-budget ledger (optional, informational)
        self.totals = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0,
                       "latency_ms": 0, "schema_failures": 0}
        self.calls: list[dict] = []             # per-call metrics (for evaluation)

    @property
    def mode(self) -> str:
        return self.provider.mode

    @property
    def external(self) -> bool:
        return self.provider_name in EXTERNAL_PROVIDERS

    def _reserve(self, req: LlmRequest) -> Optional[str]:
        if self.external and not self.allow_external:
            raise TransmissionDenied("외부 전송 허용 없음 — 이 실행은 외부 LLM을 쓸 수 없음")
        if self.quota is None:
            if self.external:
                raise ProviderError("외부 호출에는 한도 추적이 필요", code="unavailable")
            return None
        return self.quota.reserve(provider=self.provider_name, model=self.provider.model, workflow_key=self.workflow_key,
                                  run_id=self.run_id, est_input_tokens=estimate_tokens(req.system + req.user),
                                  est_output_tokens=req.max_output_tokens)

    def _record(self, req: LlmRequest, r: Optional[LlmResponse], status: str, event_id: Optional[str]) -> None:
        if event_id and self.quota:
            self.quota.settle(event_id, input_tokens=r.input_tokens if r else 0,
                              output_tokens=(r.output_tokens + r.thinking_tokens) if r else 0,
                              status="done" if r else "failed")
        if r is not None:
            self.totals["calls"] += 1
            for k in ("input_tokens", "output_tokens", "thinking_tokens", "latency_ms"):
                self.totals[k] += getattr(r, k)
        if status == "schema_error":
            self.totals["schema_failures"] += 1
        paid_equiv = Decimal(0)
        if r is not None and self.external:
            try:
                paid_equiv = estimate_cost(r.model, datetime.now(timezone.utc).date(), r.input_tokens, r.output_tokens,
                                           r.thinking_tokens)
            except UnknownModelPrice:
                pass
        rec = {"purpose": req.purpose, "mode": self.provider.mode, "provider": self.provider_name,
               "model": r.model if r else self.provider.model, "status": status,
               "external_transmission": self.external, "replayed": bool(r and r.replayed),
               "input_tokens": r.input_tokens if r else 0, "output_tokens": r.output_tokens if r else 0,
               "thinking_tokens": r.thinking_tokens if r else 0, "latency_ms": r.latency_ms if r else 0,
               "billing": "free_tier_quota" if self.external else "none",
               "paid_equivalent_usd": str(paid_equiv), "metrics": r.metrics if r else {}}
        self.calls.append(rec)
        self.trace("llm_call", rec)

    def structured(self, req: LlmRequest, model: Type[T]) -> T:
        attempt_req = req
        last_err = ""
        for attempt in range(2):
            eid = self._reserve(attempt_req)            # may raise QuotaExhausted / TransmissionDenied
            try:
                r = self.provider.generate(attempt_req)
            except ProviderError as e:
                if e.code == "rate_limited" and eid and self.quota:
                    self.quota.provider_429(eid)
                    self._record(attempt_req, None, "rate_limited", None)
                    raise QuotaExhausted("provider_429", str(e))
                self._record(attempt_req, None, f"error:{e.code}", eid)
                if e.code == "schema" and attempt == 0:
                    self.totals["schema_failures"] += 1
                    last_err = str(e)
                    continue
                raise
            try:
                out = model.model_validate(r.data)
                self._record(attempt_req, r, "ok", eid)
                return out
            except ValidationError as e:
                self._record(attempt_req, r, "schema_error", eid)
                last_err = str(e)[:800]
                attempt_req = LlmRequest(purpose=req.purpose + ":repair", system=req.system,
                                         user=req.user + f"\n\n[이전 응답 스키마 오류 — 스키마에 맞게 다시 작성]\n{last_err}",
                                         schema=req.schema, max_output_tokens=req.max_output_tokens,
                                         thinking_budget=req.thinking_budget, meta=req.meta)
        raise ProviderError(f"스키마 검증 2회 실패: {last_err[:200]}", code="schema")
