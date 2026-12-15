"""Provider-neutral LLM interface. Modes are never mixed or relabelled:
  live  – Gemini API (real model call, billed)      local – Ollama (real local model)
  demo  – ReplayProvider: recorded real outputs      mock  – deterministic test double (not a model)
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

MODE_LABELS = {
    "cloud": "Cloud · Gemini 무료 등급 호출 (외부 전송)",
    "local": "Local · 로컬 모델(Ollama)만 사용 — 외부 전송 없음",
    "hybrid": "Hybrid · 로컬 우선, 허용된 경우에만 Gemini로 보완 (외부 전송 가능)",
    "live": "Live(이전 명칭) — Cloud 모드 사용",
    "demo": "Recorded Demo — 기록된 실제 실행 재생(이번 실행에서 모델 호출 없음). 원 실행 공급자·모델은 실행 기록의 llm_call 항목에 표시",
    "mock": "Mock — 실제 모델 호출 아님(시험용 대역)",
}


@dataclass
class LlmRequest:
    purpose: str                    # e.g. "extract:properties", "policy", "compat_scope"
    system: str
    user: str
    schema: dict                    # JSON schema of the expected output
    max_output_tokens: int = 4096
    thinking_budget: int = 512
    meta: dict = field(default_factory=dict)   # e.g. {"doc_sha256": ...} (mock/replay lookup only)

    def key(self) -> str:
        h = hashlib.sha256()
        h.update(json.dumps([self.purpose, self.system, self.user, self.schema], ensure_ascii=False, sort_keys=True).encode())
        return h.hexdigest()


@dataclass
class LlmResponse:
    data: Any
    raw_text: str
    model: str
    mode: str
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    replayed: bool = False
    latency_ms: int = 0
    provider: str = ""
    metrics: dict = field(default_factory=dict)   # e.g. ollama eval durations, num_ctx, truncated


class Provider(Protocol):
    mode: str
    model: str

    def generate(self, req: LlmRequest) -> LlmResponse: ...


class ProviderError(RuntimeError):
    def __init__(self, msg: str, retryable: bool = False, code: str = "error"):
        super().__init__(msg)
        self.retryable = retryable
        self.code = code            # error | rate_limited | schema | context_overflow | unavailable
