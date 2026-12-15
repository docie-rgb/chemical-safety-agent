"""Load and validate rule JSON files.

Validation enforces the project's safety invariants on the rule data itself:
- every executable rule is `verified`
- every comparison operator is one of gte/lte/lt/gt/eq/in
- every rule has an article/op_text (traceable to the source wording)
- referenced source_ids exist in source_registry.json
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

RULES_DIR = Path(__file__).resolve().parents[2] / "rules"
RULE_FILES = [
    "source_registry", "dangerous_goods", "osh_hazards", "storage_compatibility",
    "transport_compatibility", "safety_signs", "sign_selection", "sign_dimensions",
    "ppe_review", "hazmat_markings",
]
VALID_OPS = {"gte", "lte", "lt", "gt", "eq", "in", "ne_field"}
VALID_VERIFICATION = {"verified", "partially_verified", "unverified", "reference_only", "implementation_assumption"}


class RuleDataError(ValueError):
    pass


def _read(name: str, rules_dir: Path) -> dict:
    p = rules_dir / f"{name}.json"
    with p.open(encoding="utf-8") as f:
        return json.load(f)


def _walk_conditions(cond: Any, where: str, errors: list[str]) -> None:
    if isinstance(cond, dict):
        if "all" in cond or "any" in cond:
            for c in cond.get("all", []) + cond.get("any", []):
                _walk_conditions(c, where, errors)
        elif "field" in cond:
            if cond.get("op") not in VALID_OPS:
                errors.append(f"{where}: invalid op {cond.get('op')!r}")
            if "value" not in cond:
                errors.append(f"{where}: condition without value")


def validate_rules(data: dict[str, dict]) -> list[str]:
    errors: list[str] = []
    src_ids = {s["source_id"] for s in data["source_registry"]["sources"]}
    for s in data["source_registry"]["sources"]:
        if s.get("verification") not in VALID_VERIFICATION:
            errors.append(f"source {s['source_id']}: bad verification")

    for fname in ("dangerous_goods", "osh_hazards"):
        d = data[fname]
        if d.get("source_id") not in src_ids:
            errors.append(f"{fname}: unknown source_id")
        for r in d["rules"]:
            where = f"{fname}:{r['rule_id']}"
            if r.get("verification") not in VALID_VERIFICATION:
                errors.append(f"{where}: bad verification")
            if r.get("executable") and r.get("verification") != "verified":
                errors.append(f"{where}: executable rule must be verified")
            if not r.get("op_text") or not r.get("article"):
                errors.append(f"{where}: missing op_text/article")
            _walk_conditions(r.get("conditions", {}), where, errors)
            for p in r.get("preconditions", []):
                _walk_conditions(p, where, errors)
        for ref in d.get("reference_only", []):
            if ref.get("executable"):
                errors.append(f"{fname}:{ref['ref_id']}: reference_only entry marked executable")

    dg = data["dangerous_goods"]
    item_ids = {i["item_id"] for i in dg["items"]}
    for r in dg["rules"]:
        if r["item_id"] not in item_ids:
            errors.append(f"dangerous_goods:{r['rule_id']}: unknown item_id")
    for it in dg["items"]:
        if "dq" not in it:
            errors.append(f"dangerous_goods:{it['item_id']}: missing dq")

    sc = data["storage_compatibility"]
    if sc["screening_rules"]["max_result"] != "conditional_review":
        errors.append("storage_compatibility: screening rules must be capped at conditional_review")
    for r in sc["statutory_rules"]:
        if r.get("executable") and r.get("verification") != "verified":
            errors.append(f"storage_compatibility:{r['rule_id']}: executable rule must be verified")
        if not r.get("applicability", {}).get("facility_types"):
            errors.append(f"storage_compatibility:{r['rule_id']}: statutory rule without facility applicability")

    tc = data["transport_compatibility"]
    if not (tc.get("transport_only") and tc.get("do_not_use_for_storage")):
        errors.append("transport_compatibility: must be flagged transport_only/do_not_use_for_storage")
    m = tc["matrix"]
    for a, row in m.items():
        for b, v in row.items():
            if m[b][a] != v:
                errors.append(f"transport matrix not symmetric at {a},{b}")

    signs = data["safety_signs"]["signs"]
    nos = [s["sign_no"] for s in signs]
    if len(nos) != len(set(nos)):
        errors.append("safety_signs: duplicate sign_no")
    for s in signs:
        if s.get("sign_system") != "osh_safety_sign":
            errors.append(f"safety_signs:{s['sign_no']}: wrong sign_system")
    sign_set = set(nos)
    for r in data["sign_selection"]["rules"]:
        if r["sign_no"] not in sign_set:
            errors.append(f"sign_selection:{r['rule_id']}: unknown sign {r['sign_no']}")
    for k, c in data["ppe_review"]["categories"].items():
        if c.get("sign_no") is not None and c["sign_no"] not in sign_set:
            errors.append(f"ppe_review:{k}: unknown sign")
    return errors


@lru_cache(maxsize=4)
def load_rules(rules_dir: str | None = None) -> dict[str, dict]:
    d = Path(rules_dir) if rules_dir else RULES_DIR
    data = {name: _read(name, d) for name in RULE_FILES}
    errors = validate_rules(data)
    if errors:
        raise RuleDataError("rule data invalid:\n" + "\n".join(errors))
    return data
