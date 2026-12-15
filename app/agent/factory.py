"""Builds provider / client / tool dependencies for a run's execution mode.

  local  — Ollama only. No external client is ever created (no silent fallback).
  cloud  — Gemini free tier only; requires permitted data class + CSA_ALLOW_CLOUD=1 + owner-verified quota.
  hybrid — Ollama primary; Gemini escalation client only when the run permits external transmission
           and cloud is enabled. Otherwise it behaves exactly like local (disclosed in the trace).
  demo   — replays recorded genuine runs (data/replay); never fabricates.
  mock   — deterministic test double (tests only).
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

from sqlalchemy.orm import sessionmaker

from app.config import ROOT, Settings
from app.extraction.extract import TruthRegistry, mock_extract_handler, mock_scope_handler
from app.llm.base import LlmRequest, ProviderError
from app.llm.client import LlmClient
from app.llm.providers import GeminiProvider, MockProvider, OllamaProvider, RecordingProvider, ReplayProvider
from app.llm.quota import QuotaGuard
from app.pdf.ocr import get_ocr
from app.tools.impl import ToolDeps

from .context import RunContext

SYNTH_DIR = ROOT / "eval" / "datasets" / "synthetic"
REPLAY_DIR = Path(os.environ.get("CSA_REPLAY_DIR", str(ROOT / "data" / "replay")))


def scripted_policy_handler(req: LlmRequest) -> dict:
    """Mock stand-in for the LLM policy: proposes what the fixed policy would. Test double only."""
    from .policy import FixedPolicy
    ctx = req.meta["ctx"]
    a = FixedPolicy().next(ctx, [])
    return {"tool": a.tool, "args": a.args, "purpose": "[mock] " + a.purpose} if a else {"tool": "none", "args": {}}


def mock_provider(truth_dir: Path = SYNTH_DIR, extra: Optional[dict] = None) -> MockProvider:
    reg = TruthRegistry(truth_dir)
    handlers = {"extract": mock_extract_handler(reg), "compat_scope": mock_scope_handler(reg),
                "policy": scripted_policy_handler, "decide": lambda req: {"option": "retry", "reason": "[mock]"}}
    handlers.update(extra or {})
    return MockProvider(handlers)


def _maybe_record(p):
    return RecordingProvider(p, REPLAY_DIR) if os.environ.get("CSA_RECORD_REPLAY") == "1" else p


def make_deps_factory(sm: sessionmaker, settings: Settings, upload_dir: Path, output_dir: Path,
                      budget=None, provider_override=None, quota: Optional[QuotaGuard] = None,
                      escalation_override=None) -> Callable:
    def factory(ctx: RunContext, trace: Callable) -> ToolDeps:
        escalation = None
        mode = "cloud" if ctx.mode == "live" else ctx.mode
        if provider_override is not None:
            primary, wf = provider_override, ("cloud" if mode == "cloud" else "local")
        elif mode == "mock":
            primary, wf = mock_provider(), "local"
        elif mode == "demo":
            primary, wf = ReplayProvider(REPLAY_DIR), "local"
        elif mode in ("local", "hybrid"):
            primary, wf = _maybe_record(OllamaProvider(model=os.environ.get("CSA_OLLAMA_MODEL", "qwen3.5:4b"))), "local"
        elif mode == "cloud":
            if not ctx.request.external_permitted():
                raise ProviderError("외부 전송 허용 없음", code="transmission_denied")
            primary, wf = _maybe_record(GeminiProvider(settings.gemini_model)), "cloud"   # raises unless enabled
        else:
            raise ProviderError(f"알 수 없는 모드 {ctx.mode}", code="unavailable")
        client = LlmClient(primary, quota=quota, workflow_key=wf, run_id=ctx.run_id, workspace_id=ctx.workspace_id,
                           allow_external=(mode == "cloud" and ctx.request.external_permitted()), trace=trace)
        if mode == "hybrid" and ctx.request.external_permitted():
            try:
                ep = escalation_override if escalation_override is not None else _maybe_record(GeminiProvider(settings.gemini_model))
                escalation = LlmClient(ep, quota=quota, workflow_key="hybrid_escalation", run_id=ctx.run_id,
                                       workspace_id=ctx.workspace_id, allow_external=True,
                                       trace=lambda k, p: trace(k, {**p, "escalation": True}))
            except ProviderError as e:
                trace("policy", {"purpose": "escalation_unavailable", "reason": str(e)})
        return ToolDeps(sm=sm, upload_dir=upload_dir, output_dir=output_dir, ocr=get_ocr(), llm=client,
                        escalation=escalation)
    return factory
