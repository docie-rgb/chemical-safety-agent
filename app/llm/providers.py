"""Provider adapters. GeminiProvider and OllamaProvider perform real calls; they are not used by
the default test suite. MockProvider is a deterministic test double; ReplayProvider replays only
outputs recorded from earlier real runs."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Callable, Optional

from .base import LlmRequest, LlmResponse, Provider, ProviderError


class GeminiProvider:
    """Free-tier use only. Paid billing is not authorised; quota limits come from config/llm_quota.json."""
    mode = "cloud"
    provider = "gemini"

    def __init__(self, model: str, api_key: Optional[str] = None):
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if os.environ.get("CSA_ALLOW_CLOUD") != "1":
            raise ProviderError("Cloud 호출 비활성(CSA_ALLOW_CLOUD=1 필요)", code="unavailable")
        if not key:
            raise ProviderError("GEMINI_API_KEY 없음", code="unavailable")
        from google import genai  # imported lazily
        self._genai = genai
        self._client = genai.Client(api_key=key)
        self.model = model

    def generate(self, req: LlmRequest) -> LlmResponse:  # pragma: no cover - real network call
        from google.genai import types
        cfg = types.GenerateContentConfig(
            system_instruction=req.system, temperature=0, max_output_tokens=req.max_output_tokens,
            response_mime_type="application/json", response_json_schema=req.schema,
            thinking_config=types.ThinkingConfig(thinking_budget=req.thinking_budget))
        t0 = time.monotonic()
        try:
            r = self._client.models.generate_content(model=self.model, contents=req.user, config=cfg)
        except Exception as e:
            code = getattr(e, "code", None) or getattr(e, "status_code", None)
            if code == 429 or "RESOURCE_EXHAUSTED" in str(e):
                raise ProviderError("Gemini 한도 초과(429) — 공급자 한도를 우회하지 않음", code="rate_limited") from e
            raise ProviderError(f"Gemini 호출 실패: {type(e).__name__}", retryable=True) from e
        um = r.usage_metadata
        text = r.text or ""
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ProviderError("JSON 아님", retryable=True) from e
        return LlmResponse(data=data, raw_text=text, model=self.model, mode=self.mode, provider="gemini",
                           input_tokens=um.prompt_token_count or 0, output_tokens=um.candidates_token_count or 0,
                           thinking_tokens=getattr(um, "thoughts_token_count", 0) or 0,
                           latency_ms=int((time.monotonic() - t0) * 1000))


class OllamaProvider:
    """Local model. Never falls back to an external API."""
    mode = "local"
    provider = "ollama"

    def __init__(self, model: str = "qwen3.5:4b", url: Optional[str] = None, num_ctx: Optional[int] = None,
                 think: Optional[bool] = None, timeout_s: float = 600):
        self.model = model
        self.url = url or os.environ.get("CSA_OLLAMA_URL", "http://127.0.0.1:11434")
        self.num_ctx = num_ctx or int(os.environ.get("CSA_OLLAMA_NUM_CTX", "8192"))
        env_think = os.environ.get("CSA_OLLAMA_THINK")
        self.think = think if think is not None else (env_think == "1")
        self.timeout_s = timeout_s

    def generate(self, req: LlmRequest) -> LlmResponse:  # pragma: no cover - needs local server
        import httpx
        t0 = time.monotonic()
        try:
            r = httpx.post(f"{self.url}/api/chat", timeout=self.timeout_s, json={
                "model": self.model, "stream": False, "format": req.schema, "think": self.think,
                "keep_alive": "10m",
                "options": {"temperature": 0, "num_ctx": self.num_ctx, "num_predict": req.max_output_tokens},
                "messages": [{"role": "system", "content": req.system}, {"role": "user", "content": req.user}]})
            r.raise_for_status()
        except Exception as e:
            raise ProviderError(f"Ollama 호출 실패: {type(e).__name__}", retryable=True, code="unavailable") from e
        j = r.json()
        text = j.get("message", {}).get("content", "")
        pin, pout = j.get("prompt_eval_count", 0) or 0, j.get("eval_count", 0) or 0
        metrics = {"num_ctx": self.num_ctx, "think": self.think,
                   "load_ms": (j.get("load_duration") or 0) // 1_000_000,
                   "prompt_eval_ms": (j.get("prompt_eval_duration") or 0) // 1_000_000,
                   "eval_ms": (j.get("eval_duration") or 0) // 1_000_000,
                   "total_ms": (j.get("total_duration") or 0) // 1_000_000,
                   "done_reason": j.get("done_reason"),
                   # prompt filled the window → Ollama may have truncated the start of the prompt
                   "context_full": pin + pout >= self.num_ctx - 8,
                   "output_cut": j.get("done_reason") == "length"}
        if metrics["eval_ms"]:
            metrics["gen_tok_per_s"] = round(pout / (metrics["eval_ms"] / 1000), 1)
        if metrics["context_full"] and pin >= self.num_ctx - req.max_output_tokens:
            raise ProviderError(f"컨텍스트 초과 위험: 입력 {pin} 토큰 / num_ctx {self.num_ctx}", code="context_overflow")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            raise ProviderError("JSON 아님" + (" (출력 길이 한도에서 잘림)" if metrics["output_cut"] else ""),
                                retryable=True, code="schema") from e
        return LlmResponse(data=data, raw_text=text, model=self.model, mode=self.mode, provider="ollama",
                           input_tokens=pin, output_tokens=pout,
                           latency_ms=int((time.monotonic() - t0) * 1000), metrics=metrics)


class MockProvider:
    """Deterministic test double. `handlers` map purpose prefixes to functions(req) -> dict."""
    mode = "mock"
    model = "mock"
    provider = "mock"

    def __init__(self, handlers: dict[str, Callable[[LlmRequest], dict]]):
        self.handlers = handlers
        self.calls: list[LlmRequest] = []

    def generate(self, req: LlmRequest) -> LlmResponse:
        self.calls.append(req)
        for prefix, fn in self.handlers.items():
            if req.purpose.startswith(prefix):
                data = fn(req)
                if isinstance(data, Exception):
                    raise data
                return LlmResponse(data=data, raw_text=json.dumps(data, ensure_ascii=False), model=self.model, mode=self.mode)
        raise ProviderError(f"mock: no handler for {req.purpose}")


class ReplayProvider:
    """Replays outputs recorded from real runs (data/replay/<key>.json). Never fabricates."""
    mode = "demo"
    provider = "replay"

    def __init__(self, folder: Path):
        self.folder = folder
        self.model = "replay"

    def generate(self, req: LlmRequest) -> LlmResponse:
        p = self.folder / f"{req.key()}.json"
        if not p.exists():
            raise ProviderError("재생 기록 없음 — 이 입력은 Demo로 처리할 수 없음(직접 입력 필요)")
        rec = json.loads(p.read_text(encoding="utf-8"))
        return LlmResponse(data=rec["data"], raw_text=rec["raw_text"], model=f"{rec['model']} (recorded {rec.get('recorded_at', '?')}, {rec.get('source_mode')})",
                           mode=self.mode, provider="replay",
                           input_tokens=rec.get("input_tokens", 0), output_tokens=rec.get("output_tokens", 0),
                           thinking_tokens=rec.get("thinking_tokens", 0), replayed=True,
                           metrics={"recorded_metrics": rec.get("metrics", {})})


class RecordingProvider:
    """Wraps a real provider and stores its outputs for later Demo replay."""

    def __init__(self, inner: Provider, folder: Path):
        self.inner, self.folder = inner, folder
        self.mode, self.model = inner.mode, inner.model
        self.provider = getattr(inner, "provider", "")

    def generate(self, req: LlmRequest) -> LlmResponse:
        r = self.inner.generate(req)
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / f"{req.key()}.json").write_text(json.dumps({
            "data": r.data, "raw_text": r.raw_text, "model": r.model, "source_mode": r.mode,
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "metrics": r.metrics,
            "input_tokens": r.input_tokens, "output_tokens": r.output_tokens, "thinking_tokens": r.thinking_tokens},
            ensure_ascii=False), encoding="utf-8")
        return r
