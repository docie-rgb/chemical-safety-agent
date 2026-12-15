"""Locks the offline A/B/C experiment invariants (rule behaviour, not model performance)."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("exp", Path(__file__).resolve().parents[2] / "eval" / "compat_experiment.py")
exp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exp)


def test_experiment_invariants():
    out = exp.run()
    s = out["summary"]
    assert out["model_calls"] == 0
    # baseline A over-warns on the sulfuric-acid/water keyword case
    a = {r["case"]: r["result"] for r in out["rows"] if r["arm"] == "A_keyword|none"}
    assert a["X01"] == a["X02"] == "conflict_detected"
    # C never misses a hazard and never issues an unsupported conflict, even with corrupted scopes
    for src in ("annotator", "sim_errors"):
        c = s[f"C_llm_scope_validated|{src}"]
        assert c["missed_hazard"] == 0 and c["unsupported_warning"] == 0
    # B trusts corrupted scopes: it can miss a hazard and over-warn
    b = s["B_llm_scope|sim_errors"]
    assert b["missed_hazard"] >= 1 and b["unsupported_warning"] >= 1
    # nothing is ever turned into a 'safe' verdict for hazard cases under C
    for r in out["rows"]:
        if r["arm"].startswith("C_") and r["truth"] == "hazard":
            assert r["result"] in ("conflict_detected", "conditional_review")
