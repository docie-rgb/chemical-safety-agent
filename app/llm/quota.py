"""Persistent request/token quota tracking per (provider, model), plus per-workflow limits.

Free-tier limits differ per project and per model, and Google may change them. The owner copies
the project's actual values from https://aistudio.google.com/rate-limit into
config/llm_quota.json. A provider/model with no entry, or a required limit left null, is
treated as UNKNOWN: cloud calls are refused (fail closed). Provider 429 responses are recorded
and respected (no retries that would circumvent them).

Windows: RPM/TPM = rolling 60 s; RPD/TPD = since midnight America/Los_Angeles (Gemini reset).
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

from sqlalchemy import DateTime, Integer, String, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, Session, mapped_column, sessionmaker

from app.config import ROOT
from app.db.models import Base

QUOTA_FILE = ROOT / "config" / "llm_quota.json"
EXTERNAL_PROVIDERS = {"gemini"}          # limits are mandatory (fail closed) only for these


class QuotaEvent(Base):
    __tablename__ = "quota_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), index=True)
    model: Mapped[str] = mapped_column(String(60), index=True)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), index=True, nullable=True)
    status: Mapped[str] = mapped_column(String(20))          # reserved|done|failed|provider_429
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


@dataclass(frozen=True)
class ModelLimits:
    rpm: Optional[int] = None
    tpm_input: Optional[int] = None
    rpd: Optional[int] = None
    tpd: Optional[int] = None
    verified: bool = False            # owner confirmed against AI Studio
    source: str = ""


@dataclass(frozen=True)
class WorkflowLimits:
    max_requests: int = 12
    max_tokens: int = 60000           # input + output (+ thinking reported as output)


class QuotaExhausted(RuntimeError):
    def __init__(self, kind: str, detail: str, retry_after: Optional[datetime] = None):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail, self.retry_after = kind, detail, retry_after


@dataclass
class QuotaConfig:
    models: dict[tuple[str, str], ModelLimits]
    workflow: dict[str, WorkflowLimits]          # by mode: local / cloud / hybrid
    cloud_requires_verified: bool = True

    @classmethod
    def load(cls, path: Path = QUOTA_FILE) -> "QuotaConfig":
        if not path.exists():
            return cls(models={}, workflow={})
        d = json.loads(path.read_text(encoding="utf-8"))
        models = {}
        for m in d.get("models", []):
            models[(m["provider"], m["model"])] = ModelLimits(
                rpm=m.get("rpm"), tpm_input=m.get("tpm_input"), rpd=m.get("rpd"), tpd=m.get("tpd"),
                verified=bool(m.get("verified_by_owner")), source=m.get("source", ""))
        wf = {k: WorkflowLimits(**v) for k, v in d.get("workflow", {}).items()}
        return cls(models=models, workflow=wf, cloud_requires_verified=d.get("cloud_requires_verified", True))


def _nth_sunday(year: int, month: int, n: int) -> datetime:
    d = datetime(year, month, 1, tzinfo=timezone.utc)
    first = d + timedelta(days=(6 - d.weekday()) % 7)
    return first + timedelta(weeks=n - 1)


def pt_offset(now: datetime) -> timedelta:
    """US Pacific offset (no tz database on Windows): PDT from 2nd Sun Mar 10:00 UTC to 1st Sun Nov 09:00 UTC."""
    y = now.year
    start = _nth_sunday(y, 3, 2) + timedelta(hours=10)
    end = _nth_sunday(y, 11, 1) + timedelta(hours=9)
    return timedelta(hours=-7) if start <= now < end else timedelta(hours=-8)


def _day_start_pt(now: datetime) -> datetime:
    now = now.astimezone(timezone.utc)
    off = pt_offset(now)
    local = now + off
    midnight_local = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return (midnight_local - off).replace(tzinfo=timezone.utc)


class QuotaGuard:
    def __init__(self, engine: Engine, sm: sessionmaker, config: QuotaConfig,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.engine, self.sm, self.config, self.clock = engine, sm, config, clock
        QuotaEvent.__table__.create(engine, checkfirst=True)

    # ---------------------------------------------------------------- usage queries
    def _sum(self, s: Session, provider: str, model: Optional[str], since: datetime, run_id: Optional[str] = None):
        q = select(func.count(), func.coalesce(func.sum(QuotaEvent.input_tokens), 0),
                   func.coalesce(func.sum(QuotaEvent.output_tokens), 0)).where(
            QuotaEvent.created_at >= since, QuotaEvent.status.in_(("reserved", "done", "failed")))
        if run_id:
            q = q.where(QuotaEvent.run_id == run_id)
            if provider:
                q = q.where(QuotaEvent.provider == provider)
        else:
            q = q.where(QuotaEvent.provider == provider, QuotaEvent.model == model)
        n, i, o = s.execute(q).one()
        return int(n), int(i), int(o)

    def usage(self, provider: str, model: str) -> dict:
        now = self.clock()
        with self.sm() as s:
            m = self._sum(s, provider, model, now - timedelta(seconds=60))
            d = self._sum(s, provider, model, _day_start_pt(now))
        lim = self.config.models.get((provider, model), ModelLimits())
        return {"provider": provider, "model": model, "minute_requests": m[0], "minute_input_tokens": m[1],
                "day_requests": d[0], "day_tokens": d[1] + d[2], "limits": lim.__dict__,
                "day_resets_at": (_day_start_pt(now) + timedelta(days=1)).isoformat()}

    def run_usage(self, run_id: str) -> dict:
        with self.sm() as s:
            n, i, o = self._sum(s, "", None, datetime(2000, 1, 1, tzinfo=timezone.utc), run_id=run_id)
        return {"requests": n, "input_tokens": i, "output_tokens": o}

    # ---------------------------------------------------------------- reserve / settle
    def reserve(self, *, provider: str, model: str, workflow_key: str, run_id: Optional[str], est_input_tokens: int,
                est_output_tokens: int) -> str:
        """workflow_key: 'local' | 'cloud' | 'hybrid_escalation' — per-run limits count only this provider's calls."""
        now = self.clock()
        wf = self.config.workflow.get(workflow_key, WorkflowLimits())
        lim = self.config.models.get((provider, model))
        if provider in EXTERNAL_PROVIDERS:
            if lim is None:
                raise QuotaExhausted("quota_unknown", f"{provider}/{model} 한도 미설정 — config/llm_quota.json에 AI Studio 값을 입력")
            if self.config.cloud_requires_verified and not lim.verified:
                raise QuotaExhausted("quota_unverified", f"{provider}/{model} 한도를 소유자가 AI Studio에서 확인하지 않음")
            if None in (lim.rpm, lim.tpm_input, lim.rpd):
                raise QuotaExhausted("quota_unknown", "RPM·TPM·RPD 중 미설정 값 있음")
        with self.engine.connect() as conn:
            conn.info["begin_sql"] = "BEGIN IMMEDIATE"
            s = Session(bind=conn)
            with s.begin():
                if run_id:
                    n, i, o = self._sum(s, provider, None, datetime(2000, 1, 1, tzinfo=timezone.utc), run_id=run_id)
                    if n + 1 > wf.max_requests:
                        raise QuotaExhausted("workflow_requests", f"실행당 요청 한도 {wf.max_requests}")
                    if i + o + est_input_tokens + est_output_tokens > wf.max_tokens:
                        raise QuotaExhausted("workflow_tokens", f"실행당 토큰 한도 {wf.max_tokens}")
                if lim is not None:
                    mn, mi, _ = self._sum(s, provider, model, now - timedelta(seconds=60))
                    if lim.rpm is not None and mn + 1 > lim.rpm:
                        raise QuotaExhausted("rpm", f"분당 요청 {lim.rpm}", now + timedelta(seconds=60))
                    if lim.tpm_input is not None and mi + est_input_tokens > lim.tpm_input:
                        raise QuotaExhausted("tpm_input", f"분당 입력 토큰 {lim.tpm_input}", now + timedelta(seconds=60))
                    ds = _day_start_pt(now)
                    dn, di, do = self._sum(s, provider, model, ds)
                    if lim.rpd is not None and dn + 1 > lim.rpd:
                        raise QuotaExhausted("rpd", f"일일 요청 {lim.rpd}", ds + timedelta(days=1))
                    if lim.tpd is not None and di + do + est_input_tokens + est_output_tokens > lim.tpd:
                        raise QuotaExhausted("tpd", f"일일 토큰 {lim.tpd}", ds + timedelta(days=1))
                    # provider said 429 recently → respect it for a minute
                    recent429 = s.scalar(select(func.count()).select_from(QuotaEvent).where(
                        QuotaEvent.provider == provider, QuotaEvent.model == model, QuotaEvent.status == "provider_429",
                        QuotaEvent.created_at >= now - timedelta(seconds=60)))
                    if recent429:
                        raise QuotaExhausted("provider_429", "공급자가 최근 한도 초과를 알림", now + timedelta(seconds=60))
                eid = str(uuid.uuid4())
                s.add(QuotaEvent(id=eid, provider=provider, model=model, run_id=run_id, status="reserved",
                                 input_tokens=est_input_tokens, output_tokens=0, created_at=now))
            s.close()
        return eid

    def settle(self, event_id: str, *, input_tokens: int, output_tokens: int, status: str = "done") -> None:
        with self.sm() as s, s.begin():
            e = s.get(QuotaEvent, event_id)
            e.input_tokens, e.output_tokens, e.status = input_tokens, output_tokens, status

    def provider_429(self, event_id: str) -> None:
        with self.sm() as s, s.begin():
            e = s.get(QuotaEvent, event_id)
            e.status = "provider_429"
