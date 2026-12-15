"""Global budget guard backed by the persistent ledger.

Flow per run:
  reserve(run, user, max_run_cost)  -> checks user runs/day, global day/month remaining (counting
                                        active reservations at their reserved amount) inside a
                                        serialized write transaction (SQLite BEGIN IMMEDIATE), then
                                        inserts the reservation.
  authorize_call(res, est)          -> before each LLM call: est must fit in the reservation remainder
  record_call(res, ...actual)       -> appends ledger row, increments spent
  settle(res)                       -> releases the unused remainder (status settled)
Concurrent runs cannot both pass the check because the check+insert happens in one
IMMEDIATE transaction (writers are serialized by SQLite).

This is the application's own estimate. It does not guarantee the provider's bill.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable, Optional

from sqlalchemy import case, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Limits
from app.db.models import ApiUsageLedger, BudgetReservation

from .pricing import PRICE_TABLE_VERSION


class BudgetExceeded(RuntimeError):
    def __init__(self, reason: str, detail: dict):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


@dataclass
class Reservation:
    id: str
    run_id: str
    reserved_usd: Decimal


def _now() -> datetime:
    return datetime.now(timezone.utc)


class BudgetGuard:
    def __init__(self, engine: Engine, sm: sessionmaker, limits: Limits, clock: Callable[[], datetime] = _now):
        self.engine = engine
        self.sm = sm
        self.limits = limits
        self.clock = clock

    # committed spend + outstanding reservations (reserved amount for active, spent for settled)
    def _committed(self, s: Session, *, day: Optional[str] = None, month: Optional[str] = None) -> Decimal:
        q = select(func.coalesce(func.sum(
            # active: hold the larger of reserved and spent; settled/released: actual spent
            case((BudgetReservation.status == "active",
                  case((BudgetReservation.reserved_usd >= BudgetReservation.spent_usd, BudgetReservation.reserved_usd),
                       else_=BudgetReservation.spent_usd)),
                 else_=BudgetReservation.spent_usd)), 0))
        if day:
            q = q.where(BudgetReservation.day == day)
        if month:
            q = q.where(BudgetReservation.month == month)
        return Decimal(str(s.execute(q).scalar_one()))

    def snapshot(self) -> dict:
        now = self.clock()
        with self.sm() as s:
            return {"day": now.strftime("%Y-%m-%d"), "month": now.strftime("%Y-%m"),
                    "day_committed_usd": self._committed(s, day=now.strftime("%Y-%m-%d")),
                    "month_committed_usd": self._committed(s, month=now.strftime("%Y-%m")),
                    "limits": self.limits}

    def reserve(self, run_id: str, user_id: str, amount: Optional[Decimal] = None) -> Reservation:
        amount = Decimal(amount if amount is not None else self.limits.max_cost_per_run_usd)
        if amount <= 0:
            raise ValueError("reservation must be positive")
        if amount > self.limits.max_cost_per_run_usd:
            raise BudgetExceeded("per_run_limit", {"requested": amount, "limit": self.limits.max_cost_per_run_usd})
        now = self.clock()
        day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        with self.engine.connect() as conn:
            conn.info["begin_sql"] = "BEGIN IMMEDIATE"   # serialize concurrent reservers (SQLite)
            s = Session(bind=conn)
            with s.begin():
                runs_today = s.execute(select(func.count()).select_from(BudgetReservation)
                                       .where(BudgetReservation.user_id == user_id, BudgetReservation.day == day)).scalar_one()
                if runs_today >= self.limits.max_runs_per_user_per_day:
                    raise BudgetExceeded("user_daily_runs", {"runs_today": runs_today, "limit": self.limits.max_runs_per_user_per_day})
                d = self._committed(s, day=day)
                if d + amount > self.limits.max_global_daily_usd:
                    raise BudgetExceeded("global_daily", {"committed": d, "requested": amount, "limit": self.limits.max_global_daily_usd})
                m = self._committed(s, month=month)
                if m + amount > self.limits.max_global_monthly_usd:
                    raise BudgetExceeded("global_monthly", {"committed": m, "requested": amount, "limit": self.limits.max_global_monthly_usd})
                rid = str(uuid.uuid4())
                s.add(BudgetReservation(id=rid, run_id=run_id, user_id=user_id, reserved_usd=amount,
                                        spent_usd=Decimal(0), status="active", day=day, month=month, created_at=now))
            s.close()
        return Reservation(id=rid, run_id=run_id, reserved_usd=amount)

    def remaining(self, res: Reservation) -> Decimal:
        with self.sm() as s:
            r = s.get(BudgetReservation, res.id)
            if r is None or r.status != "active":
                return Decimal(0)
            return Decimal(r.reserved_usd) - Decimal(r.spent_usd)

    def authorize_call(self, res: Reservation, estimated_usd: Decimal) -> None:
        rem = self.remaining(res)
        if estimated_usd > rem:
            raise BudgetExceeded("run_budget", {"estimated": estimated_usd, "remaining": rem})

    def record_call(self, res: Optional[Reservation], *, run_id: Optional[str], workspace_id: Optional[str],
                    provider: str, model: str, mode: str, input_tokens: int, output_tokens: int,
                    thinking_tokens: int, cost_usd: Decimal, status: str = "ok") -> None:
        with self.sm() as s, s.begin():
            s.add(ApiUsageLedger(reservation_id=res.id if res else None, run_id=run_id, workspace_id=workspace_id,
                                 provider=provider, model=model, mode=mode, input_tokens=input_tokens,
                                 output_tokens=output_tokens, thinking_tokens=thinking_tokens,
                                 estimated_cost_usd=cost_usd, price_table_version=PRICE_TABLE_VERSION,
                                 status=status, created_at=self.clock()))
            if res:
                r = s.get(BudgetReservation, res.id)
                r.spent_usd = Decimal(r.spent_usd) + cost_usd

    def settle(self, res: Reservation) -> Decimal:
        with self.sm() as s, s.begin():
            r = s.get(BudgetReservation, res.id)
            if r.status == "active":
                r.status = "settled"
                r.settled_at = self.clock()
            return Decimal(r.spent_usd)
