"""SQLAlchemy 2 models. Every business table carries workspace_id; access goes through
app.db.repository.WorkspaceRepository which fixes the workspace scope."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    fictional: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    display_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(30), default="reviewer")  # reviewer|approver|admin


class Location(Base):
    __tablename__ = "locations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(200))
    facility_type: Mapped[str] = mapped_column(String(50))
    licensed_hazmat_facility: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    recognition_distance_m: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 3), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    __table_args__ = (UniqueConstraint("workspace_id", "code"),)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    product_key: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(300))
    supplier: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    sds_revision_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    facts_json: Mapped[dict] = mapped_column(JSON)          # ProductFacts (with evidence)
    classification_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    fictional: Mapped[bool] = mapped_column(Boolean, default=False)
    registered_by_run_id: Mapped[Optional[str]] = mapped_column(ForeignKey("review_runs.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    components: Mapped[list["ProductComponent"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("workspace_id", "product_key"),)


class ProductComponent(Base):
    __tablename__ = "product_components"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    name: Mapped[str] = mapped_column(String(300))
    cas: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    conc_min: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 4), nullable=True)
    conc_max: Mapped[Optional[Decimal]] = mapped_column(Numeric(9, 4), nullable=True)
    conc_unit: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    confidential: Mapped[bool] = mapped_column(Boolean, default=False)
    product: Mapped[Product] = relationship(back_populates="components")


class SdsDocument(Base):
    """One uploaded SDS file. Deduplicated by file hash within a workspace (document dedup only —
    a duplicate file does NOT imply a duplicate inventory transaction)."""
    __tablename__ = "sds_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(80))          # server-generated, never user filename
    size_bytes: Mapped[int] = mapped_column(Integer)
    pages: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    product_id: Mapped[Optional[str]] = mapped_column(ForeignKey("products.id"), nullable=True, index=True)
    revision_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    supersedes_id: Mapped[Optional[str]] = mapped_column(ForeignKey("sds_documents.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("workspace_id", "sha256"),)


class InventoryItem(Base):
    __tablename__ = "inventory_items"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    location_id: Mapped[str] = mapped_column(ForeignKey("locations.id"), index=True)
    per_container: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    unit: Mapped[str] = mapped_column(String(8))
    container_count: Mapped[int] = mapped_column(Integer)
    hazmat_item_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)   # user-confirmed 위험물 품명
    hazmat_dq_variant: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    __table_args__ = (CheckConstraint("container_count >= 1"), CheckConstraint("per_container > 0"))


class ReviewRun(Base):
    __tablename__ = "review_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    mode: Mapped[str] = mapped_column(String(10))           # live|local|demo|mock
    state: Mapped[str] = mapped_column(String(30), default="created")
    sds_document_id: Mapped[Optional[str]] = mapped_column(ForeignKey("sds_documents.id"), nullable=True)
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    target_location_id: Mapped[Optional[str]] = mapped_column(ForeignKey("locations.id"), nullable=True)
    state_json: Mapped[dict] = mapped_column(JSON, default=dict)     # checkpoint for resume
    iterations: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RunEvent(Base):
    """Trace: tool calls, guard decisions, state transitions, LLM calls (no raw SDS text, no keys)."""
    __tablename__ = "run_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("review_runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(30))           # transition|tool_call|guard|llm_call|error
    name: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("run_id", "seq"),)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("review_runs.id"), index=True)
    package_sha256: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(20))       # approved|rejected|changes_requested
    approver_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Registration(Base):
    """Request-level idempotency for register_chemical: one row per approved package.
    transaction_type: new_product | additional_purchase | new_location | sds_revision."""
    __tablename__ = "registrations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("review_runs.id"))
    package_sha256: Mapped[str] = mapped_column(String(64))
    approval_id: Mapped[str] = mapped_column(ForeignKey("approvals.id"))
    transaction_type: Mapped[str] = mapped_column(String(30))
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"))
    inventory_item_id: Mapped[Optional[str]] = mapped_column(ForeignKey("inventory_items.id"), nullable=True)
    sds_document_id: Mapped[Optional[str]] = mapped_column(ForeignKey("sds_documents.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint("workspace_id", "package_sha256"), UniqueConstraint("approval_id"))


class GeneratedDocument(Base):
    __tablename__ = "generated_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("review_runs.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))           # ledger_product|ledger_component|review_pdf|sign_pdf
    filename: Mapped[str] = mapped_column(String(120))      # server-generated
    storage_key: Mapped[str] = mapped_column(String(160))
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|verified|failed


# ------------------------------------------------------------------ API usage / budget (global, persistent)

class ApiUsageLedger(Base):
    """Persistent, append-only record of every provider call (survives restarts).

    Not workspace-scoped on purpose: the budget is global for the deployment.
    """
    __tablename__ = "api_usage_ledger"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reservation_id: Mapped[Optional[str]] = mapped_column(ForeignKey("budget_reservations.id"), nullable=True, index=True)
    run_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    workspace_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    provider: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(60))
    mode: Mapped[str] = mapped_column(String(10))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    thinking_tokens: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    price_table_version: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))         # ok|error|blocked_budget
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class BudgetReservation(Base):
    __tablename__ = "budget_reservations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(36), index=True)
    user_id: Mapped[str] = mapped_column(String(36), index=True)
    reserved_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    spent_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=Decimal(0))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|settled|released
    day: Mapped[str] = mapped_column(String(10), index=True)    # UTC YYYY-MM-DD
    month: Mapped[str] = mapped_column(String(7), index=True)   # UTC YYYY-MM
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    settled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


Index("ix_res_user_day", BudgetReservation.user_id, BudgetReservation.day)
