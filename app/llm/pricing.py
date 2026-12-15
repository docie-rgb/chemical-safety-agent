"""Effective-dated model price table (USD per 1M tokens).

Source: Google AI Studio pricing page, checked 2026-12-14 (docs/_research/model_pricing_and_assets_raw.md).
These are the app's ESTIMATES for its own budget guard. They do not guarantee the provider's
actual bill; the provider-side spend cap is the authoritative limit.
Thinking tokens are billed as output tokens (provider pricing note) — estimated as output.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional

PRICE_TABLE_VERSION = "2026-12-14"


@dataclass(frozen=True)
class Price:
    model: str
    effective_from: date
    input_per_m: Decimal
    output_per_m: Decimal


PRICES: list[Price] = [
    Price("gemini-3.6-flash", date(2026, 1, 1), Decimal("0.75"), Decimal("3.75")),
    Price("gemini-3.6-flash", date(2027, 1, 1), Decimal("1.50"), Decimal("7.50")),
    Price("gemini-3.8-flash", date(2026, 1, 1), Decimal("0.75"), Decimal("3.75")),
    Price("gemini-3.5-flash-lite", date(2026, 1, 1), Decimal("0.30"), Decimal("2.50")),
]

# local / mock / demo modes cost nothing at the provider
ZERO_COST_MODES = {"local", "mock", "demo"}


class UnknownModelPrice(KeyError):
    pass


def price_for(model: str, on: date) -> Price:
    cands = [p for p in PRICES if p.model == model and p.effective_from <= on]
    if not cands:
        raise UnknownModelPrice(f"no price for {model!r} on {on} — refuse to estimate")
    return max(cands, key=lambda p: p.effective_from)


def estimate_cost(model: str, on: date, input_tokens: int, output_tokens: int, thinking_tokens: int = 0,
                  mode: str = "live") -> Decimal:
    if mode in ZERO_COST_MODES:
        return Decimal(0)
    if min(input_tokens, output_tokens, thinking_tokens) < 0:
        raise ValueError("token counts must be >= 0")
    p = price_for(model, on)
    return (Decimal(input_tokens) * p.input_per_m + Decimal(output_tokens + thinking_tokens) * p.output_per_m) / Decimal(1_000_000)


def conservative_call_estimate(model: str, on: date, input_tokens: int, max_output_tokens: int,
                               thinking_budget: int, safety_factor: Decimal = Decimal("1.2")) -> Decimal:
    """Upper-bound estimate before a call: full max_output + full thinking budget, × safety factor."""
    return estimate_cost(model, on, input_tokens, max_output_tokens, thinking_budget) * safety_factor
