"""Persisted run context (checkpoint). Stored as JSON in review_runs.state_json after every step."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from pydantic import BaseModel, Field

CHECKLIST = ["inspect_document", "extract_sds", "validate_sds", "classify_hazards", "calculate_quantity",
             "query_inventory", "query_storage", "check_storage_compatibility", "review_ppe",
             "select_safety_signs", "calculate_sign_dimensions"]

# item -> items that become stale when it is redone / its input changes
DEPENDENTS = {
    "extract_sds": ["validate_sds", "classify_hazards", "calculate_quantity", "query_inventory",
                    "check_storage_compatibility", "review_ppe", "select_safety_signs", "calculate_sign_dimensions"],
    "validate_sds": ["classify_hazards", "calculate_quantity", "check_storage_compatibility", "review_ppe",
                     "select_safety_signs", "calculate_sign_dimensions"],
    "location": ["query_storage", "check_storage_compatibility", "calculate_sign_dimensions", "calculate_quantity"],
    "quantity": ["calculate_quantity"],
    "classify_hazards": ["check_storage_compatibility", "select_safety_signs", "calculate_sign_dimensions"],
    "review_ppe": ["select_safety_signs", "calculate_sign_dimensions"],
    "select_safety_signs": ["calculate_sign_dimensions"],
}

ACTIVE_STATES = {"created", "extracting", "validating", "reviewing", "approved", "registering", "generating_documents"}
PAUSE_STATES = {"waiting_for_input", "waiting_for_approval", "waiting_for_quota"}
TERMINAL_STATES = {"completed", "blocked", "failed", "cancelled"}


class Question(BaseModel):
    qid: str
    field: str
    prompt: str
    reason: str
    kind: str = "text"            # text | choice | number
    choices: list[str] = Field(default_factory=list)


class RunRequest(BaseModel):
    per_container: Optional[str] = None
    unit: Optional[str] = None
    count: Optional[int] = None
    location_id: Optional[str] = None
    transaction_type: Optional[str] = None     # new_product | additional_purchase | new_location | sds_revision
    existing_product_id: Optional[str] = None
    recognition_distance_m: Optional[str] = None
    skip_sign_dimensions: bool = False
    # data protection: external LLMs (Gemini free tier) only for fictional/public/authorised data
    data_class: str = "unspecified"            # fictional | public | authorized | confidential | unspecified
    allow_external: bool = False               # explicit permission for external transmission

    def external_permitted(self) -> bool:
        return self.allow_external and self.data_class in ("fictional", "public", "authorized")


class RunContext(BaseModel):
    run_id: str
    workspace_id: str
    user_id: str
    mode: str
    policy: str = "gated"                       # gated (LLM only at ambiguous points) | agent (Phase 3 baseline: LLM every step) | fixed
    compat_strategy: str = "C_llm_scope_validated"
    state: str = "created"
    resume_state: Optional[str] = None          # where to continue after waiting_for_input
    version: int = 0                            # increments on every state change (guard duplicate key)
    doc: dict = Field(default_factory=dict)     # sha256, document_id, storage_key, pages
    profile: Optional[dict] = None
    sections: Optional[dict] = None             # {found:[..], missing:[..], out_of_order, duplicates}
    extraction: Optional[dict] = None
    extraction_version: int = 0
    retried_groups: list[str] = Field(default_factory=list)
    subdivisions: list[dict] = Field(default_factory=list)   # transparent context-budget splits
    extracted_groups: list[str] = Field(default_factory=list)   # progress kept across quota pauses
    ocr_attempted: bool = False
    validation: Optional[dict] = None
    facts: Optional[dict] = None
    request: RunRequest = Field(default_factory=RunRequest)
    questions: list[Question] = Field(default_factory=list)
    answers: list[dict] = Field(default_factory=list)
    classification: Optional[dict] = None
    quantity: Optional[dict] = None
    inventory: Optional[dict] = None
    storage: Optional[dict] = None
    compatibility: Optional[dict] = None
    ppe: Optional[dict] = None
    signs: Optional[list] = None
    sign_dims: Optional[list] = None
    checklist: dict[str, str] = Field(default_factory=lambda: {k: "pending" for k in CHECKLIST})
    package: Optional[dict] = None
    package_hash: Optional[str] = None
    approval_id: Optional[str] = None
    registration: Optional[dict] = None
    documents: list[dict] = Field(default_factory=list)
    injection: list[dict] = Field(default_factory=list)
    observations: list[str] = Field(default_factory=list)   # short notes the policy sees
    segment_iterations: int = 0
    total_iterations: int = 0
    tool_failures: dict[str, int] = Field(default_factory=dict)
    recent_calls: list[str] = Field(default_factory=list)
    successful_calls: dict[str, Any] = Field(default_factory=dict)  # dup cache: sig -> summary
    error: Optional[str] = None
    llm_totals: dict = Field(default_factory=dict)
    escalation_available: bool = False
    escalated: list[str] = Field(default_factory=list)       # groups / 'compat_scope' sent to cloud
    quota_wait: Optional[dict] = None                         # {kind, detail, retry_after, resume_state}
    llm_decisions: list[dict] = Field(default_factory=list)   # gated-policy decisions (option chosen, fallback used)

    def mark_done(self, item: str) -> None:
        self.checklist[item] = "done"

    def invalidate(self, key: str) -> list[str]:
        changed = []
        for d in DEPENDENTS.get(key, []):
            if self.checklist.get(d) == "done":
                self.checklist[d] = "stale"
                changed.append(d)
        if changed or key in ("location", "quantity"):
            self.invalidate_approval()
        return changed

    def invalidate_approval(self) -> None:
        self.package, self.package_hash, self.approval_id = None, None, None

    def checklist_complete(self) -> bool:
        return all(v in ("done", "skipped") for v in self.checklist.values())

    def observe(self, msg: str) -> None:
        self.observations = (self.observations + [msg])[-12:]


def canonical_hash(obj: Any) -> str:
    s = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def build_package(ctx: RunContext) -> dict:
    """Everything the approver sees and approves. Hash covers this exact content."""
    x = ctx.extraction or {}
    cls = ctx.classification or {}
    comp = ctx.compatibility or {}
    return {
        "run_id": ctx.run_id, "workspace_id": ctx.workspace_id, "mode": ctx.mode,
        "document_sha256": ctx.doc.get("sha256"), "extraction_version": ctx.extraction_version,
        "transaction_type": ctx.request.transaction_type or "new_product",
        "existing_product_id": ctx.request.existing_product_id,
        "facts": ctx.facts,
        "request": ctx.request.model_dump(),
        "classification": {"ghs_h_codes": cls.get("ghs_h_codes"), "ghs_flags": cls.get("ghs_flags"),
                           "kr_hazmat": [(c.get("rule_id") or c.get("item_id"), c["label"], c["status"]) for c in cls.get("kr_hazmat", [])],
                           "kr_osh": [(c.get("rule_id") or c.get("category_id"), c["label"], c["status"]) for c in cls.get("kr_osh", [])]},
        "quantity": ctx.quantity,
        "compatibility": {"overall": comp.get("overall"), "strategy": comp.get("strategy"),
                          "pairs": [(p["existing_product"], p["result"]) for p in comp.get("pairs", [])],
                          "location_findings": [f["detail"] for f in comp.get("location_findings", [])]},
        "ppe": [(i["category"], i["status"]) for i in (ctx.ppe or {}).get("items", [])],
        "signs": [(s["sign_no"], s.get("candidate_type"), s.get("review_required")) for s in (ctx.signs or [])],
        "sign_dims": [(d.get("sign_no"), d.get("model"), d.get("status")) for d in (ctx.sign_dims or [])],
        "validation_open_issues": [i["field"] for i in (ctx.validation or {}).get("issues", []) if i["severity"] == "error"],
        "injection_flags": len(ctx.injection),
        "answers": ctx.answers,
    }
