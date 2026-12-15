"""Runtime limits and settings. Secrets come only from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Limits:
    # values approved by the user for Phase 2 (provisional where noted)
    max_cost_per_run_usd: Decimal = Decimal("0.10")
    max_global_daily_usd: Decimal = Decimal("0.50")
    max_global_monthly_usd: Decimal = Decimal("5.00")
    max_runs_per_user_per_day: int = 3
    max_loop_iterations: int = 15
    max_retries_per_tool: int = 2
    max_pdf_pages: int = 30
    max_pdf_bytes: int = 20 * 1024 * 1024  # provisional


@dataclass(frozen=True)
class Settings:
    db_url: str = field(default_factory=lambda: os.environ.get("CSA_DB_URL", f"sqlite:///{(ROOT / 'data' / 'csa.db').as_posix()}"))
    llm_mode: str = field(default_factory=lambda: os.environ.get("CSA_LLM_MODE", "mock"))  # live|local|demo|mock
    gemini_model: str = field(default_factory=lambda: os.environ.get("CSA_GEMINI_MODEL", "gemini-3.6-flash"))
    limits: Limits = field(default_factory=Limits)

    @property
    def gemini_api_key(self) -> str | None:  # never logged
        return os.environ.get("GEMINI_API_KEY")


def get_settings() -> Settings:
    return Settings()
