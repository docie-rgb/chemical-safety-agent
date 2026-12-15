"""DB schema, workspace scoping, fictional seed scenarios, budget ledger (persistence + concurrency)."""
import threading
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.config import Limits
from app.db.models import ApiUsageLedger, BudgetReservation, Product, Workspace
from app.db.repository import WorkspaceRepository
from app.db.seed import load_seed_json, product_facts, seed
from app.db.session import init_db, make_engine, make_sessionmaker
from app.llm.budget import BudgetExceeded, BudgetGuard
from app.llm.pricing import UnknownModelPrice, conservative_call_estimate, estimate_cost
from app.pdf.ocr import NullOcr
from app.rules_engine.compatibility import LocationInfo, review_location


@pytest.fixture()
def db(tmp_path):
    eng = make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    init_db(eng)
    return eng, make_sessionmaker(eng)


# ---------------------------------------------------------------- seed + scoping
def test_seed_is_fictional_and_idempotent(db):
    _, sm = db
    with sm() as s:
        r = seed(s)
        assert r["status"] == "created" and r["locations"] == 7
        assert seed(s)["status"] == "exists"
        assert s.get(Workspace, "ws-demo-0001").fictional
        assert all(p.fictional for p in s.scalars(select(Product)))


def test_repository_scoping(db):
    _, sm = db
    with sm() as s:
        seed(s)
        s.add(Workspace(id="ws-other", name="other", fictional=True))
        s.commit()
        assert WorkspaceRepository(s, "ws-other").locations() == []
        repo = WorkspaceRepository(s, "ws-demo-0001")
        assert len(repo.locations()) == 7
        assert WorkspaceRepository(s, "ws-other").product("prd-f-acetone") is None
        with pytest.raises(ValueError):
            WorkspaceRepository(s, "")


def _facts_at(loc_id):
    d = load_seed_json()
    return [product_facts(e) for e in d["products"] if e["location"] == loc_id], d


def _loc(d, loc_id):
    l = next(x for x in d["locations"] if x["id"] == loc_id)
    return LocationInfo(location_id=l["id"], name=l["name"], facility_type=l["facility_type"],
                        licensed_hazmat_facility=l["licensed_hazmat_facility"])


def test_seed_intentional_issue_oxidizer_in_flammable_cabinet():
    prods, d = _facts_at("loc-flam")
    h2o2 = next(p for p in prods if p.product_key == "F-H2O2-35")
    others = [p for p in prods if p is not h2o2]
    r = review_location(h2o2, others, _loc(d, "loc-flam"))
    assert r.overall == "conflict_detected"
    assert all(p.result == "conflict_detected" for p in r.pairs)


def test_seed_intentional_issue_licensed_storage_mixed_classes():
    prods, d = _facts_at("loc-hz")
    hno3 = next(p for p in prods if p.product_key == "F-HNO3")
    kero = next(p for p in prods if p.product_key == "F-KEROSENE")
    r = review_location(hno3, [kero], _loc(d, "loc-hz"), hazmat_classes={"F-HNO3": {6}, "F-KEROSENE": {4}})
    st = [f for f in r.pairs[0].findings if f.kind == "statutory_rule"]
    assert st and st[0].result == "conflict_detected"


def test_seed_intentional_issue_missing_section10():
    prods, d = _facts_at("loc-gen")
    x = next(p for p in prods if p.product_key == "F-UNKNOWN10")
    nacl = next(p for p in prods if p.product_key == "F-NACL")
    assert review_location(nacl, [x], _loc(d, "loc-gen")).pairs[0].result == "insufficient_data"


def _acid_pair(strategy, scope=None, quote=None):
    prods, d = _facts_at("loc-acid")
    hcl = next(p for p in prods if p.product_key == "F-HCL35")
    h2so4 = next(p for p in prods if p.product_key == "F-H2SO4")
    if scope:
        ev = h2so4.incompatible_materials[0].model_copy(update={"scope": scope, "scope_quote": quote, "scope_source": "annotator"})
        h2so4 = h2so4.model_copy(update={"incompatible_materials": [ev]})
    return review_location(hcl, [h2so4], _loc(d, "loc-acid"), strategy=strategy).pairs[0]


def test_acid_cabinet_baseline_A_keyword_flags_conflict():
    """Phase 2 baseline kept for evaluation: '물' keyword → conflict_detected."""
    pair = _acid_pair("A_keyword")
    f = [f for f in pair.findings if f.kind == "sds_evidence"][0]
    assert pair.result == "conflict_detected" and f.matched_term == "물"
    assert f.sds_evidence.text == "물, 염기, 유기물, 금속분"


def test_acid_cabinet_C_without_scope_is_conditional_not_safe():
    pair = _acid_pair("C_llm_scope_validated")
    assert pair.result == "conditional_review" and pair.human_review_required
    f = [f for f in pair.findings if f.kind == "sds_evidence"][0]
    assert f.scope == "unclear" and f.corroborated_by == []
    assert f.sds_evidence.text == "물, 염기, 유기물, 금속분"      # exact evidence preserved


def test_acid_cabinet_C_direct_contact_scope_not_storage_ban():
    pair = _acid_pair("C_llm_scope_validated", "direct_contact", "물")
    assert pair.result == "conditional_review"


def _acid_pair_text(strategy, text, scope, quote):
    prods, d = _facts_at("loc-acid")
    hcl = next(p for p in prods if p.product_key == "F-HCL35")
    h2so4 = next(p for p in prods if p.product_key == "F-H2SO4")
    ev = h2so4.incompatible_materials[0].model_copy(update={"text": text, "scope": scope, "scope_quote": quote,
                                                            "scope_source": "annotator"})
    h2so4 = h2so4.model_copy(update={"incompatible_materials": [ev]})
    return review_location(hcl, [h2so4], _loc(d, "loc-acid"), strategy=strategy).pairs[0]


def test_acid_cabinet_C_explicit_storage_scope_is_conflict():
    # if the SDS text itself states storage separation, C must still report conflict
    pair = _acid_pair_text("C_llm_scope_validated", "물, 염기와 분리하여 보관할 것", "storage_incompatibility", "분리하여 보관할 것")
    assert pair.result == "conflict_detected"


def test_C_bare_material_name_is_not_storage_scope():
    """F4: quoting the material itself ('물') does not establish a storage restriction → unclear, review."""
    pair = _acid_pair("C_llm_scope_validated", "storage_incompatibility", "물")
    f = [f for f in pair.findings if f.kind == "sds_evidence"][0]
    assert f.scope_validated is False and f.scope == "unclear"
    assert pair.result != "no_conflict_detected"


def test_C_rejects_scope_quote_not_in_sds_text():
    pair = _acid_pair("C_llm_scope_validated", "handling", "취급 시 주의")
    f = [f for f in pair.findings if f.kind == "sds_evidence"][0]
    assert f.scope_validated is False and f.scope == "unclear"


def test_B_takes_llm_scope_at_face_value():
    assert _acid_pair("B_llm_scope", "chemical_mixing", "물").result == "conflict_detected"
    assert _acid_pair("B_llm_scope", "direct_contact", "물").result == "conditional_review"


def test_C_still_catches_oxidizer_flammable_without_scope():
    prods, d = _facts_at("loc-flam")
    h2o2 = next(p for p in prods if p.product_key == "F-H2O2-35")
    ace = next(p for p in prods if p.product_key == "F-ACETONE")
    pair = review_location(h2o2, [ace], _loc(d, "loc-flam"), strategy="C_llm_scope_validated").pairs[0]
    assert pair.result == "conflict_detected"
    assert any("SCR-01" in f.corroborated_by for f in pair.findings if f.kind == "sds_evidence")


# ---------------------------------------------------------------- pricing
def test_pricing_effective_dates():
    c1 = estimate_cost("gemini-3.6-flash", date(2026, 12, 31), 1_000_000, 1_000_000)
    c2 = estimate_cost("gemini-3.6-flash", date(2027, 1, 1), 1_000_000, 1_000_000)
    assert c1 == Decimal("4.50") and c2 == Decimal("9.00")
    assert estimate_cost("gemini-3.6-flash", date(2026, 12, 31), 1000, 1000, mode="mock") == 0
    with pytest.raises(UnknownModelPrice):
        estimate_cost("unknown-model", date(2026, 12, 31), 1, 1)


def test_thinking_tokens_counted_as_output():
    a = estimate_cost("gemini-3.6-flash", date(2026, 12, 14), 0, 100, 900)
    assert a == Decimal(1000) * Decimal("3.75") / Decimal(1_000_000)
    assert conservative_call_estimate("gemini-3.6-flash", date(2026, 12, 14), 0, 100, 900) == a * Decimal("1.2")


# ---------------------------------------------------------------- budget guard
NOW = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)


def guard(db, **lim):
    eng, sm = db
    return BudgetGuard(eng, sm, Limits(**lim), clock=lambda: NOW)


def test_reserve_record_settle(db):
    g = guard(db)
    r = g.reserve("run1", "u1")
    assert r.reserved_usd == Decimal("0.10")
    g.authorize_call(r, Decimal("0.03"))
    g.record_call(r, run_id="run1", workspace_id="w", provider="gemini", model="gemini-3.6-flash", mode="live",
                  input_tokens=1000, output_tokens=200, thinking_tokens=300, cost_usd=Decimal("0.03"))
    assert g.remaining(r) == Decimal("0.07")
    with pytest.raises(BudgetExceeded):
        g.authorize_call(r, Decimal("0.08"))
    assert g.settle(r) == Decimal("0.03")
    assert g.remaining(r) == 0


def test_per_run_limit(db):
    with pytest.raises(BudgetExceeded) as e:
        guard(db).reserve("r", "u", Decimal("0.11"))
    assert e.value.reason == "per_run_limit"


def test_user_daily_run_limit(db):
    g = guard(db, max_global_daily_usd=Decimal("10"))
    for i in range(3):
        g.reserve(f"r{i}", "u1", Decimal("0.01"))
    with pytest.raises(BudgetExceeded) as e:
        g.reserve("r4", "u1", Decimal("0.01"))
    assert e.value.reason == "user_daily_runs"
    g.reserve("r5", "u2", Decimal("0.01"))


def test_global_daily_limit_counts_active_reservations(db):
    g = guard(db, max_runs_per_user_per_day=100)
    for i in range(5):
        g.reserve(f"r{i}", f"u{i}")            # 5 × 0.10 = 0.50 reserved (limit 0.50)
    with pytest.raises(BudgetExceeded) as e:
        g.reserve("r6", "u6", Decimal("0.01"))
    assert e.value.reason == "global_daily"


def test_settled_runs_release_unused(db):
    g = guard(db, max_runs_per_user_per_day=100)
    rs = [g.reserve(f"r{i}", f"u{i}") for i in range(5)]
    for r in rs:
        g.settle(r)                            # spent 0 → released
    g.reserve("r6", "u6")


def test_global_monthly_limit(db):
    g = guard(db, max_runs_per_user_per_day=100, max_global_daily_usd=Decimal("100"), max_global_monthly_usd=Decimal("0.25"))
    g.reserve("a", "u1"); g.reserve("b", "u2")
    with pytest.raises(BudgetExceeded) as e:
        g.reserve("c", "u3")
    assert e.value.reason == "global_monthly"


def test_ledger_persists_across_restart(tmp_path):
    url = f"sqlite:///{(tmp_path / 'p.db').as_posix()}"
    eng = make_engine(url); init_db(eng)
    g = BudgetGuard(eng, make_sessionmaker(eng), Limits(max_runs_per_user_per_day=100), clock=lambda: NOW)
    for i in range(5):
        g.reserve(f"r{i}", f"u{i}")
    eng.dispose()
    eng2 = make_engine(url)
    g2 = BudgetGuard(eng2, make_sessionmaker(eng2), Limits(max_runs_per_user_per_day=100), clock=lambda: NOW)
    with pytest.raises(BudgetExceeded):
        g2.reserve("again", "ux", Decimal("0.01"))


def test_concurrent_reservations_cannot_overspend(db):
    g = guard(db, max_runs_per_user_per_day=100)
    ok, fail = [], []
    barrier = threading.Barrier(12)

    def worker(i):
        barrier.wait()
        try:
            g.reserve(f"c{i}", f"u{i}")
            ok.append(i)
        except BudgetExceeded:
            fail.append(i)

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(ok) == 5 and len(fail) == 7
    eng, sm = db
    with sm() as s:
        total = s.execute(select(func.sum(BudgetReservation.reserved_usd))).scalar_one()
        assert Decimal(str(total)) <= Decimal("0.50")


def test_ocr_absent_requires_manual_review():
    r = NullOcr().ocr_page(b"", 3)
    assert r.status == "manual_review_required" and r.text == ""
