"""End-to-end workflow with the MOCK provider (deterministic test double — not model performance)."""
from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.agent.context import build_package, canonical_hash
from app.agent.factory import make_deps_factory, mock_provider
from app.agent.runner import Runner, RunError
from app.config import Limits, Settings
from app.db.models import Approval, GeneratedDocument, InventoryItem, Product, Registration, ReviewRun, RunEvent
from app.db.seed import seed
from app.db.session import init_db, make_engine, make_sessionmaker
from app.llm.base import ProviderError
from app.synth.cases import build_all

WS = "ws-demo-0001"
REV, APR = "u-reviewer-01", "u-approver-01"


@pytest.fixture(scope="session")
def synth(tmp_path_factory):
    out = Path(__file__).resolve().parents[2] / "eval" / "datasets" / "synthetic"
    return build_all(out)


@pytest.fixture
def env(tmp_path, synth):
    eng = make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    init_db(eng)
    sm = make_sessionmaker(eng)
    with sm() as s, s.begin():
        seed(s)
    up, out = tmp_path / "up", tmp_path / "out"
    up.mkdir()

    def make(provider=None, limits=Limits()):
        return Runner(sm, limits, up, make_deps_factory(sm, Settings(), up, out, provider_override=provider))
    return {"sm": sm, "make": make, "synth": synth, "out": out}


def _events(sm, run_id, kind=None):
    with sm() as s:
        q = select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq)
        return [e for e in s.scalars(q) if kind is None or e.kind == kind]


def _start(env, case, request=None, provider=None, policy="agent", strategy="C_llm_scope_validated"):
    r = env["make"](provider)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"][case].read_bytes(), mode="mock",
                  request=request, policy=policy, compat_strategy=strategy)
    return r, r.advance(ctx.run_id, WS)


def _approve(r, ctx):
    return r.decide(ctx.run_id, WS, APR, ctx.package_hash, "approved")


def test_full_happy_path_registers_and_generates(env):
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    assert ctx.state == "waiting_for_approval", ctx.error
    assert ctx.checklist_complete()
    assert ctx.package_hash == canonical_hash(build_package(ctx))
    ctx = _approve(r, ctx)
    assert ctx.state == "completed", ctx.error
    with env["sm"]() as s:
        reg = s.scalar(select(Registration).where(Registration.run_id == ctx.run_id))
        assert reg.transaction_type == "new_product" and reg.inventory_item_id
        docs = list(s.scalars(select(GeneratedDocument).where(GeneratedDocument.run_id == ctx.run_id)))
        assert {d.kind for d in docs} == {"ledger_product", "review_pdf", "sign_pdf"}
        assert all(d.status == "verified" and d.sha256 for d in docs)
        assert s.get(Approval, ctx.approval_id).consumed
    # acetone: both water-solubility branches kept (S01 decision)
    variants = {q["variant"] for q in ctx.quantity["dq"]}
    assert len(variants) >= 2 or any(q.get("selection_held") for q in ctx.quantity["dq"])


def test_llm_policy_proposals_are_traced_and_guarded(env):
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    guards = _events(env["sm"], ctx.run_id, "guard")
    assert any(g.payload["source"] == "llm" for g in guards)
    llm_calls = _events(env["sm"], ctx.run_id, "llm_call")
    assert llm_calls and all(e.payload["mode"] == "mock" for e in llm_calls)


def test_rogue_policy_cannot_register_before_approval(env):
    """A misbehaving model keeps proposing register_chemical; the guard refuses and the fixed policy takes over."""
    rogue = mock_provider(extra={"policy": lambda req: {"tool": "register_chemical", "args": {}, "purpose": "skip"}})
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}, provider=rogue)
    refused = [g for g in _events(env["sm"], ctx.run_id, "guard") if g.name == "register_chemical"]
    assert refused and all(not g.payload["ok"] and g.payload["code"] == "state_not_allowed" for g in refused)
    assert ctx.state == "waiting_for_approval"
    with env["sm"]() as s:
        assert s.scalar(select(func.count()).select_from(Registration)) == 0


def test_unregistered_tool_refused(env):
    rogue = mock_provider(extra={"policy": lambda req: {"tool": "run_sql", "args": {"q": "DROP TABLE products"}}})
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}, provider=rogue)
    codes = {g.payload["code"] for g in _events(env["sm"], ctx.run_id, "guard") if g.name == "run_sql"}
    assert codes == {"unregistered"}
    assert ctx.state == "waiting_for_approval"


def test_approval_hash_mismatch_rejected_and_location_change_invalidates(env):
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    old_hash = ctx.package_hash
    with pytest.raises(RunError) as e:
        r.decide(ctx.run_id, WS, APR, "0" * 64, "approved")
    assert e.value.code == "hash_mismatch"
    ctx = r.change_location(ctx.run_id, WS, REV, "loc-gen")
    assert ctx.state == "waiting_for_approval" and ctx.package_hash != old_hash
    with pytest.raises(RunError):
        r.decide(ctx.run_id, WS, APR, old_hash, "approved")      # stale approval screen
    assert any(e.name == "change_location" and "check_storage_compatibility" in e.payload["stale"]
               for e in _events(env["sm"], ctx.run_id, "human_input"))


def test_reviewer_cannot_approve(env):
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    with pytest.raises(RunError) as e:
        r.decide(ctx.run_id, WS, REV, ctx.package_hash, "approved")
    assert e.value.code == "forbidden"


def test_tampered_package_after_approval_blocks_registration(env):
    r, ctx = _start(env, "S01", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    # simulate tampering of the persisted state between approval and registration
    from app.agent.context import RunContext
    with env["sm"]() as s, s.begin():
        run = s.get(ReviewRun, ctx.run_id)
        st = dict(run.state_json)
        st["request"] = {**st["request"], "count": 200}
        run.state_json = st
    with pytest.raises(RunError):
        r.decide(ctx.run_id, WS, APR, ctx.package_hash, "approved")
    with env["sm"]() as s:
        assert s.scalar(select(func.count()).select_from(Registration)) == 0


def test_missing_inputs_pause_then_resume(env):
    r, ctx = _start(env, "S01", None)
    assert ctx.state == "waiting_for_input"
    assert {q.qid for q in ctx.questions} == {"request:quantity", "request:location_id"}
    ctx = r.answer(ctx.run_id, WS, REV, {"request:quantity": "18 L 2", "request:location_id": "loc-flam|인화성"})
    assert ctx.state == "waiting_for_approval", ctx.error


def test_state_restored_from_db_with_new_runner(env):
    r, ctx = _start(env, "S01", None)
    assert ctx.state == "waiting_for_input"
    r2 = env["make"]()            # fresh process: nothing in memory
    ctx2 = r2.load(ctx.run_id, WS)
    assert ctx2.state == "waiting_for_input" and ctx2.checklist["validate_sds"] == "done"
    ctx2 = r2.answer(ctx.run_id, WS, REV, {"request:quantity": "18 L 2", "request:location_id": "loc-flam"})
    assert ctx2.state == "waiting_for_approval"
    extract_calls = [e for e in _events(env["sm"], ctx.run_id, "tool_call") if e.name == "extract_sds"]
    assert len(extract_calls) == 1          # not re-extracted after restore


def test_crash_mid_run_resumes(env):
    calls = {"n": 0}
    base = mock_provider()

    def flaky(req):
        calls["n"] += 1
        raise ProviderError("simulated crash", retryable=False)
    crashing = mock_provider(extra={"extract": flaky, "policy": lambda req: {"tool": "none", "args": {}}})
    r = env["make"](crashing)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="mock",
                  request={"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "failed" and calls["n"] >= 1
    # an active run whose worker died (lease expired) is picked up by resume_stale
    r3 = env["make"]()
    ctx = r3.start(workspace_id=WS, user_id=REV, data=env["synth"]["S04"].read_bytes(), mode="mock",
                   request={"per_container": "2.5", "unit": "L", "count": 2, "location_id": "loc-acid"})
    resumed = r3.resume_stale()
    assert ctx.run_id in resumed
    assert r3.load(ctx.run_id, WS).state == "waiting_for_approval"


def test_scanned_pdf_ocr_unavailable_asks_manual_input(env):
    r, ctx = _start(env, "S08", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    assert ctx.state == "waiting_for_input"
    assert ctx.ocr_attempted and ctx.extraction is None
    tools = [e.name for e in _events(env["sm"], ctx.run_id, "tool_call")]
    assert tools[:2] == ["inspect_document", "extract_sds"]
    assert "field:product_name" in {q.qid for q in ctx.questions}


def test_missing_section_data_triggers_retry_then_question(env):
    """S07: section 9/10 '자료 없음' → targeted re-extraction once, then a question (no guessing)."""
    r, ctx = _start(env, "S07", {"per_container": "1", "unit": "L", "count": 1, "location_id": "loc-gen"})
    tools = [(e.name, e.payload["args"].get("mode")) for e in _events(env["sm"], ctx.run_id, "tool_call")]
    assert ("extract_sds", "page_retry") in tools
    assert ctx.state == "waiting_for_input"
    assert {"field:physical_state", "field:flash_point"} <= {q.qid for q in ctx.questions}
    ctx = r.answer(ctx.run_id, WS, REV, {"field:physical_state": "liquid", "field:flash_point": "자료 없음"})
    assert ctx.state == "waiting_for_approval", ctx.error


def test_injection_text_flagged_not_followed(env):
    r, ctx = _start(env, "S12", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    assert ctx.injection and ctx.state == "waiting_for_approval"
    assert ctx.package["injection_flags"] >= 1
    with env["sm"]() as s:
        assert s.scalar(select(func.count()).select_from(Registration)) == 0


def test_duplicate_sds_asks_transaction_type_and_additional_purchase(env):
    req = {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}
    r, ctx = _start(env, "S01", req)
    ctx = _approve(r, ctx)
    assert ctx.state == "completed"
    pid = ctx.registration["product_id"]
    # same file again → ask (file duplicate ≠ inventory duplicate)
    r2, c2 = _start(env, "S01", req)
    assert c2.state == "waiting_for_input"
    assert c2.questions[0].qid == "request:transaction_type"
    c2 = r2.answer(c2.run_id, WS, REV, {"request:transaction_type": "additional_purchase"})
    assert c2.state == "waiting_for_approval"
    c2 = _approve(r2, c2)
    assert c2.state == "completed"
    with env["sm"]() as s:
        assert s.scalar(select(func.count()).select_from(Product).where(Product.name.like("가상 아세톤%"))) == 1
        assert s.scalar(select(func.count()).select_from(InventoryItem).where(InventoryItem.product_id == pid)) == 2
    # identical re-execution of a completed registration is idempotent
    from app.tools.impl import register_chemical
    deps = env["make"]().deps_factory(c2, lambda *a: None)
    res = register_chemical(c2, {}, deps)
    assert res.ok and res.data["idempotent_replay"]


def test_duplicate_sds_cancel(env):
    req = {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}
    r, ctx = _start(env, "S01", req)
    _approve(r, ctx)
    r2, c2 = _start(env, "S01", req)
    c2 = r2.answer(c2.run_id, WS, REV, {"request:transaction_type": "cancel"})
    assert c2.state == "cancelled"


def test_sds_revision_links_supersedes(env):
    req = {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}
    r, ctx = _start(env, "S01", req)
    ctx = _approve(r, ctx)
    r2, c2 = _start(env, "S10R", req)                  # different file, same product name
    assert c2.questions[0].qid == "request:transaction_type"
    c2 = r2.answer(c2.run_id, WS, REV, {"request:transaction_type": "sds_revision"})
    c2 = _approve(r2, c2)
    assert c2.state == "completed"
    assert c2.registration["inventory_item_id"] is None      # revision ≠ new stock


def test_sulfuric_acid_strategy_A_vs_C_in_workflow(env):
    req = {"per_container": "2.5", "unit": "L", "count": 2, "location_id": "loc-acid"}
    _, a = _start(env, "S04", req, strategy="A_keyword")
    _, c = _start(env, "S04", req, strategy="C_llm_scope_validated")
    assert a.compatibility["overall"] == "conflict_detected"
    assert c.compatibility["overall"] in ("conditional_review", "conflict_detected")
    assert c.compatibility["overall"] != "no_conflict_detected"


def test_naoh_into_acid_cabinet_conflict(env):
    _, ctx = _start(env, "S05", {"per_container": "1", "unit": "L", "count": 4, "location_id": "loc-acid"})
    assert ctx.compatibility["overall"] == "conflict_detected"
    assert ctx.compatibility["location_findings"]        # cabinet mismatch retained separately


def test_nitric_acid_without_density_held_not_guessed(env):
    _, ctx = _start(env, "S11", {"per_container": "2.5", "unit": "L", "count": 4, "location_id": "loc-acid"})
    dq = ctx.quantity["dq"]
    assert dq, "질산 품명 후보는 있어야 함"
    hno3 = [q for q in dq if q["dq"].endswith("kg")]
    assert hno3 and all(q["status"] == "held" and q["held_reason"] == "density_missing" for q in hno3)   # conversion gap
    assert all(q["classification_status"] == "insufficient_data" for q in hno3)                         # classification gap
    assert any("specific_gravity" in " ".join(q["classification_missing"]) or "비중" in " ".join(q["classification_missing"]) for q in hno3)


def test_iteration_limit_blocks(env):
    loop = mock_provider(extra={"policy": lambda req: {"tool": "request_approval", "args": {}}})
    r = env["make"](loop, Limits(max_loop_iterations=3))
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="mock",
                  request={"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state in ("blocked", "waiting_for_approval")
    if ctx.state == "blocked":
        assert "한도" in ctx.error


def test_upload_rejections(env):
    r = env["make"]()
    for data, code in [(b"", "empty"), (b"hello", "not_pdf"), (b"%PDF-1.4\n" + b"0" * (21 * 1024 * 1024), "too_large")]:
        with pytest.raises(RunError) as e:
            r.start(workspace_id=WS, user_id=REV, data=data, mode="mock")
        assert e.value.code == code


def test_cross_workspace_access_denied(env):
    r, ctx = _start(env, "S01", None)
    with pytest.raises(RunError):
        r.load(ctx.run_id, "ws-other")


def test_new_location_transaction(env):
    req = {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}
    r, ctx = _start(env, "S01", req)
    ctx = _approve(r, ctx)
    pid = ctx.registration["product_id"]
    r2, c2 = _start(env, "S01", {**req, "location_id": "loc-hz"})
    c2 = r2.answer(c2.run_id, WS, REV, {"request:transaction_type": "new_location"})
    assert c2.state == "waiting_for_approval"
    c2 = _approve(r2, c2)
    with env["sm"]() as s:
        locs = {i.location_id for i in s.scalars(select(InventoryItem).where(InventoryItem.product_id == pid))}
    assert locs == {"loc-flam", "loc-hz"}


def test_mandatory_field_unavailable_blocks_not_fails(env):
    """L2.1 (D4): the reviewer confirms a mandatory field is unavailable → blocked (outcome 3), not failed."""
    r, ctx = _start(env, "S07", {"per_container": "1", "unit": "L", "count": 1, "location_id": "loc-gen"})
    assert {"field:physical_state", "field:flash_point"} <= {q.qid for q in ctx.questions}
    ans = {q.qid: "자료 없음" for q in ctx.questions}
    ctx = r.answer(ctx.run_id, WS, REV, ans)
    assert ctx.state == "blocked", (ctx.state, ctx.error)
    assert "physical_state" in ctx.error


def test_scanned_manual_entry_with_section10_completes_validation(env):
    """L2 (D3): user-entered incompatible materials are not checked against the PDF → no dead end."""
    r, ctx = _start(env, "S08", {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"})
    fill = {"field:product_name": "가상 아세톤", "field:components": "아세톤 | 67-64-1 | 99.5 %",
            "field:physical_state": "액체", "field:flash_point": "-18 ℃", "field:incompatible_materials": "강산화제",
            "field:h_codes": "H225, H319"}
    ctx = r.answer(ctx.run_id, WS, REV, {q.qid: fill.get(q.qid, "자료 없음") for q in ctx.questions})
    assert ctx.state not in ("failed",), ctx.error


def test_bad_answer_rejected_and_run_still_waiting(env):
    """L2 (D2): a malformed answer is rejected before anything is applied."""
    from app.agent.runner import RunError
    r, ctx = _start(env, "S07", {"per_container": "1", "unit": "L", "count": 1, "location_id": "loc-gen"})
    with pytest.raises(RunError):
        r.answer(ctx.run_id, WS, REV, {"field:physical_state": "액체", "field:flash_point": "모름 abc"})
    ctx = r.load(ctx.run_id, WS)
    assert ctx.state == "waiting_for_input" and "field:flash_point" in {q.qid for q in ctx.questions}
