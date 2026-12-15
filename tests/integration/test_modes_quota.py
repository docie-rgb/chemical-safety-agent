"""Execution modes, external-transmission control, persistent quota and the gated policy.
All model responses here come from MOCK providers (test doubles) — not model performance."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import select

from app.agent.factory import make_deps_factory, mock_provider
from app.agent.runner import Runner, RunError
from app.config import Limits, Settings
from app.db.models import RunEvent
from app.db.seed import seed
from app.db.session import init_db, make_engine, make_sessionmaker
from app.llm.base import ProviderError
from app.llm.providers import MockProvider
from app.llm.quota import ModelLimits, QuotaConfig, QuotaExhausted, QuotaGuard, WorkflowLimits, _day_start_pt
from app.synth.cases import build_all

WS, REV, APR = "ws-demo-0001", "u-reviewer-01", "u-approver-01"
REQ = {"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"}
PERMIT = {"data_class": "fictional", "allow_external": True}


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


class FakeCloud(MockProvider):
    """Mock that *declares itself external* so the transmission/quota path is exercised. Not Gemini."""
    mode = "cloud"
    provider = "gemini"
    model = "gemini-test"


@pytest.fixture(scope="session")
def synth():
    return build_all(Path(__file__).resolve().parents[2] / "eval" / "datasets" / "synthetic")


@pytest.fixture
def env(tmp_path, synth):
    eng = make_engine(f"sqlite:///{(tmp_path / 't.db').as_posix()}")
    init_db(eng)
    sm = make_sessionmaker(eng)
    with sm() as s, s.begin():
        seed(s)
    up, out = tmp_path / "up", tmp_path / "out"
    up.mkdir()
    clock = Clock(datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc))

    def make(primary=None, escalation=None, models=None, workflow=None):
        cfg = QuotaConfig(models=models or {}, workflow=workflow or {"local": WorkflowLimits(200, 10**8),
                                                                       "cloud": WorkflowLimits(200, 10**8),
                                                                       "hybrid_escalation": WorkflowLimits(10, 10**8)})
        q = QuotaGuard(eng, sm, cfg, clock=clock)
        dep = make_deps_factory(sm, Settings(), up, out, provider_override=primary, quota=q,
                                escalation_override=escalation)
        return Runner(sm, Limits(max_loop_iterations=30), up, dep, clock=clock), q
    return {"sm": sm, "eng": eng, "make": make, "synth": synth, "clock": clock}


def events(sm, run_id, kind=None):
    with sm() as s:
        return [e for e in s.scalars(select(RunEvent).where(RunEvent.run_id == run_id).order_by(RunEvent.seq))
                if kind is None or e.kind == kind]


def fake_cloud(**extra):
    base = mock_provider(extra=extra)
    return FakeCloud(base.handlers)


# ------------------------------------------------------------------ quota guard unit
def test_quota_unknown_and_unverified_fail_closed(env):
    _, q = env["make"]()
    with pytest.raises(QuotaExhausted) as e:
        q.reserve(provider="gemini", model="m", workflow_key="cloud", run_id=None, est_input_tokens=10, est_output_tokens=10)
    assert e.value.kind == "quota_unknown"
    _, q = env["make"](models={("gemini", "m"): ModelLimits(rpm=5, tpm_input=1000, rpd=10, verified=False)})
    with pytest.raises(QuotaExhausted) as e:
        q.reserve(provider="gemini", model="m", workflow_key="cloud", run_id=None, est_input_tokens=10, est_output_tokens=10)
    assert e.value.kind == "quota_unverified"


def test_quota_rpm_tpm_rpd_tpd_and_reset(env):
    lim = {("gemini", "m"): ModelLimits(rpm=2, tpm_input=500, rpd=3, tpd=2000, verified=True)}
    _, q = env["make"](models=lim)
    r = lambda n=100: q.reserve(provider="gemini", model="m", workflow_key="cloud", run_id=None,  # noqa: E731
                                est_input_tokens=n, est_output_tokens=50)
    r(); r()
    with pytest.raises(QuotaExhausted) as e:
        r()
    assert e.value.kind == "rpm" and e.value.retry_after
    env["clock"].t += timedelta(seconds=61)
    with pytest.raises(QuotaExhausted) as e:
        r(600)
    assert e.value.kind == "tpm_input"
    r()
    env["clock"].t += timedelta(seconds=61)
    with pytest.raises(QuotaExhausted) as e:
        r()
    assert e.value.kind == "rpd"
    assert e.value.retry_after == _day_start_pt(env["clock"].t) + timedelta(days=1)
    env["clock"].t = e.value.retry_after + timedelta(seconds=1)      # after Pacific midnight
    r()


def test_quota_persists_across_instances(env):
    lim = {("gemini", "m"): ModelLimits(rpm=10, tpm_input=10000, rpd=2, verified=True)}
    _, q1 = env["make"](models=lim)
    q1.reserve(provider="gemini", model="m", workflow_key="cloud", run_id=None, est_input_tokens=1, est_output_tokens=1)
    _, q2 = env["make"](models=lim)                 # "restart": new guard, same DB
    q2.reserve(provider="gemini", model="m", workflow_key="cloud", run_id=None, est_input_tokens=1, est_output_tokens=1)
    with pytest.raises(QuotaExhausted):
        q2.reserve(provider="gemini", model="m", workflow_key="cloud", run_id=None, est_input_tokens=1, est_output_tokens=1)


def test_provider_429_respected(env):
    lim = {("gemini", "gemini-test"): ModelLimits(rpm=100, tpm_input=10**7, rpd=1000, verified=True)}
    cloud = fake_cloud(extract=lambda req: (_ for _ in ()).throw(ProviderError("429", code="rate_limited")))
    r, q = env["make"](primary=cloud, models=lim)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="cloud",
                  request={**REQ, **PERMIT}, policy="fixed")
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "waiting_for_quota" and ctx.quota_wait["kind"] == "provider_429"
    with pytest.raises(QuotaExhausted) as e:      # next minute blocked locally too — no hammering
        q.reserve(provider="gemini", model="gemini-test", workflow_key="cloud", run_id=None, est_input_tokens=1, est_output_tokens=1)
    assert e.value.kind == "provider_429"


# ------------------------------------------------------------------ transmission control
def test_cloud_mode_requires_permission_and_data_class(env):
    r, _ = env["make"]()
    for req in ({**REQ}, {**REQ, "allow_external": True}, {**REQ, "allow_external": True, "data_class": "confidential"}):
        with pytest.raises(RunError) as e:
            r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="cloud", request=req)
        assert e.value.code == "transmission_denied"


def test_cloud_disabled_blocks_without_call(env, monkeypatch):
    monkeypatch.delenv("CSA_ALLOW_CLOUD", raising=False)
    r, _ = env["make"]()                             # real factory path → GeminiProvider refuses
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="cloud", request={**REQ, **PERMIT})
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "blocked" and "CSA_ALLOW_CLOUD" in ctx.error
    assert not events(env["sm"], ctx.run_id, "llm_call")


def test_local_mode_never_falls_back_to_external(env, monkeypatch):
    monkeypatch.setenv("CSA_OLLAMA_URL", "http://127.0.0.1:9")      # nothing listening
    monkeypatch.setenv("CSA_ALLOW_CLOUD", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-not-used")
    r, _ = env["make"]()
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="local",
                  request={**REQ, **PERMIT}, policy="fixed")
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "failed"
    calls = [e.payload for e in events(env["sm"], ctx.run_id, "llm_call")]
    assert calls and all(c["provider"] == "ollama" and not c["external_transmission"] for c in calls)
    assert not ctx.escalation_available


# ------------------------------------------------------------------ quota pause / resume with state preserved
def test_cloud_quota_exhaustion_pauses_and_resumes_next_day(env):
    lim = {("gemini", "gemini-test"): ModelLimits(rpm=100, tpm_input=10**7, rpd=3, verified=True)}
    r, q = env["make"](primary=fake_cloud(), models=lim)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="cloud",
                  request={**REQ, **PERMIT}, policy="gated")
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "waiting_for_quota" and ctx.quota_wait["kind"] == "rpd"
    assert len(ctx.extracted_groups) == 3            # progress kept
    with pytest.raises(RunError) as e:
        r.resume_quota(ctx.run_id, WS)
    assert e.value.code == "too_early"
    env["clock"].t = datetime.fromisoformat(ctx.quota_wait["retry_after"]) + timedelta(seconds=5)
    done = r.resume_stale()
    assert ctx.run_id in done
    ctx = r.load(ctx.run_id, WS)
    assert ctx.state == "waiting_for_approval", ctx.error
    extract_calls = [e for e in events(env["sm"], ctx.run_id, "llm_call") if e.payload["purpose"].startswith("extract")]
    assert len(extract_calls) == 5                   # 3 before pause + 2 after — nothing repeated


def test_workflow_request_limit(env):
    lim = {("gemini", "gemini-test"): ModelLimits(rpm=100, tpm_input=10**7, rpd=1000, verified=True)}
    r, _ = env["make"](primary=fake_cloud(), models=lim, workflow={"cloud": WorkflowLimits(max_requests=2, max_tokens=10**6)})
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="cloud",
                  request={**REQ, **PERMIT}, policy="fixed")
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "waiting_for_quota" and ctx.quota_wait["kind"] == "workflow_requests"


# ------------------------------------------------------------------ hybrid escalation
def _bad_properties(req):
    if req.meta.get("group") == "properties":
        raise ProviderError("JSON 아님", code="schema")
    return None


def _local_failing_properties():
    base = mock_provider()
    ex = base.handlers["extract"]
    return mock_provider(extra={"extract": lambda req: _bad_properties(req) or ex(req)})


def test_hybrid_escalates_only_failed_group_with_permission(env):
    lim = {("gemini", "gemini-test"): ModelLimits(rpm=100, tpm_input=10**7, rpd=1000, verified=True)}
    r, _ = env["make"](primary=_local_failing_properties(), escalation=fake_cloud(), models=lim)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="hybrid",
                  request={**REQ, **PERMIT}, policy="gated")
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.state == "waiting_for_approval", ctx.error
    ext = [e.payload for e in events(env["sm"], ctx.run_id, "llm_call") if e.payload["external_transmission"]]
    assert ext and {p["purpose"] for p in ext if p["purpose"].startswith("extract")} == {"extract:properties:retry"}
    assert {p["purpose"] for p in ext} <= {"extract:properties:retry", "compat_scope"}   # scope: matched+unclear only
    assert "properties" in ctx.escalated


def test_hybrid_without_permission_stays_local_and_asks(env):
    r, _ = env["make"](primary=_local_failing_properties(), escalation=fake_cloud())
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="hybrid",
                  request={**REQ}, policy="gated")
    ctx = r.advance(ctx.run_id, WS)
    assert not ctx.escalation_available
    assert not [e for e in events(env["sm"], ctx.run_id, "llm_call") if e.payload["external_transmission"]]
    assert ctx.state == "waiting_for_input"
    assert "field:physical_state" in {q.qid for q in ctx.questions}


# ------------------------------------------------------------------ gated policy vs Phase 3 baseline
def _count(sm, run_id, prefix):
    return sum(1 for e in events(sm, run_id, "llm_call") if e.payload["purpose"].startswith(prefix))


def test_gated_policy_removes_routine_policy_calls_same_outcome(env):
    r, _ = env["make"](primary=mock_provider())
    out = {}
    for pol in ("agent", "gated"):
        ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="mock", request=REQ, policy=pol)
        ctx = r.advance(ctx.run_id, WS)
        out[pol] = ctx
    a, g = out["agent"], out["gated"]
    assert a.state == g.state == "waiting_for_approval"
    assert _count(env["sm"], a.run_id, "policy") >= 10
    assert _count(env["sm"], g.run_id, "policy") == 0 and _count(env["sm"], g.run_id, "decide") == 0
    def strip(p):   # run-specific identifiers differ; review content must not
        q = {k: v for k, v in p.items() if k != "run_id"}
        q["facts"] = {k: v for k, v in q["facts"].items() if k != "product_key"}
        return q
    assert strip(a.package) == strip(g.package)       # same review result, fewer calls


def test_gated_policy_consults_llm_only_at_evidence_mismatch(env):
    base = mock_provider()
    ex = base.handlers["extract"]

    def wrong_quote(req):
        d = ex(req)
        if req.meta.get("group") == "properties" and not req.purpose.endswith(":retry"):
            d["flash_point"]["quote"] = "인화점: -40 ℃"       # not on the page → evidence mismatch
        return d
    seen = []
    prov = mock_provider(extra={"extract": wrong_quote,
                                "decide": lambda req: seen.append(req.meta["point"]) or {"option": "retry", "reason": "x"}})
    r, _ = env["make"](primary=prov)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="mock", request=REQ, policy="gated")
    ctx = r.advance(ctx.run_id, WS)
    assert len(seen) == 1 and seen[0]["groups"] == ["properties"]
    assert ctx.llm_decisions[0]["llm"] and ctx.llm_decisions[0]["choice"] == "retry"
    assert ctx.state == "waiting_for_approval", ctx.error


def test_gated_decision_failure_falls_back_deterministically(env):
    base = mock_provider()
    ex = base.handlers["extract"]

    def wrong_quote(req):
        d = ex(req)
        if req.meta.get("group") == "properties" and not req.purpose.endswith(":retry"):
            d["flash_point"]["quote"] = "인화점: -40 ℃"
        return d
    prov = mock_provider(extra={"extract": wrong_quote, "decide": lambda req: {"option": "register_now"}})
    r, _ = env["make"](primary=prov)
    ctx = r.start(workspace_id=WS, user_id=REV, data=env["synth"]["S01"].read_bytes(), mode="mock", request=REQ, policy="gated")
    ctx = r.advance(ctx.run_id, WS)
    assert ctx.llm_decisions[0]["llm"] is False and "invalid option" in ctx.llm_decisions[0]["error"]
    assert ctx.state == "waiting_for_approval"
