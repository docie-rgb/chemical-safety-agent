"""Local-model pilot (REAL Ollama calls, no external transmission).

Runs the full workflow on synthetic SDS documents in Local mode and measures extraction accuracy
against the generator's ground truth, evidence accuracy, schema compliance, scope interpretation,
call counts, tokens, latency, throughput and GPU / RAM usage.

usage: python eval/local_pilot.py --docs S01,S02,S04 --policies agent,gated [--num-ctx 8192] [--record]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.agent.factory import make_deps_factory  # noqa: E402
from app.agent.runner import Runner  # noqa: E402
from app.config import Limits, Settings  # noqa: E402
from app.db.models import RunEvent  # noqa: E402
from app.db.seed import seed  # noqa: E402
from app.db.session import init_db, make_engine, make_sessionmaker  # noqa: E402
from app.extraction.numbers import normalise_state, parse_range  # noqa: E402
from app.extraction.schema import SdsExtraction  # noqa: E402
from app.llm.quota import QuotaConfig, QuotaGuard, WorkflowLimits  # noqa: E402
from app.pdf.parser import normalize_ws, page_texts, quote_on_page  # noqa: E402

SYN = ROOT / "eval" / "datasets" / "synthetic"
WS, REV = "ws-demo-0001", "u-reviewer-01"


# ------------------------------------------------------------------ resource sampling
class Sampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.stop = False
        self.gpu_mib, self.gpu_util, self.ollama_rss_mib, self.sys_used_mib = [], [], [], []

    def run(self):
        while not self.stop:
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=5).stdout.strip().split(",")
                self.gpu_mib.append(int(out[0]))
                self.gpu_util.append(int(out[1]))
            except Exception:
                pass
            rss = 0
            for p in psutil.process_iter(["name", "memory_info"]):
                if p.info["name"] and "ollama" in p.info["name"].lower() or (p.info["name"] or "").lower().startswith("llama"):
                    rss += p.info["memory_info"].rss if p.info["memory_info"] else 0
            self.ollama_rss_mib.append(rss // 2**20)
            self.sys_used_mib.append(psutil.virtual_memory().used // 2**20)
            time.sleep(1)

    def summary(self):
        f = lambda xs: {"max": max(xs), "mean": round(sum(xs) / len(xs), 1)} if xs else None  # noqa: E731
        return {"gpu_mem_mib": f(self.gpu_mib), "gpu_util_pct": f(self.gpu_util),
                "ollama_rss_mib": f(self.ollama_rss_mib), "system_ram_used_mib": f(self.sys_used_mib)}


# ------------------------------------------------------------------ scoring
SCALARS = ["product_name", "supplier", "revision_date", "signal_word", "physical_state", "flash_point", "boiling_point",
           "auto_ignition", "specific_gravity", "density", "ph", "solubility", "hazmat_statement"]
FOUND = ("extracted", "user_confirmed")


def _norm(v):
    return re.sub(r"\s+", "", (v or "")).lower()


def value_match(field, t, p) -> bool:
    if field == "physical_state":
        return normalise_state(t) == normalise_state(p)
    rt, rp = parse_range(t or "", kind="temp" if field in ("flash_point", "boiling_point", "auto_ignition") else "generic"), \
        parse_range(p or "", kind="temp" if field in ("flash_point", "boiling_point", "auto_ignition") else "generic")
    if rt is not None and rp is not None and field not in ("product_name", "supplier", "revision_date", "solubility", "hazmat_statement"):
        return rt.lo == rp.lo and rt.hi == rp.hi
    nt, np_ = _norm(t), _norm(p)
    return bool(nt) and (nt == np_ or nt in np_ or np_ in nt)


def score(truth: SdsExtraction, pred: SdsExtraction, pages: list[str]) -> dict:
    fields = {}
    for f in SCALARS:
        t, p = getattr(truth, f), getattr(pred, f)
        t_has, p_has = t.status in FOUND, p.status in FOUND
        if t.status in ("not_provided", "not_applicable"):
            ok = p.status == t.status or (p_has and False)
            kind = "status"
        elif not t_has:
            ok = not p_has                 # truth absent → model must not invent
            kind = "absent"
        else:
            ok = p_has and value_match(f, t.value, p.value)
            kind = "value"
        fields[f] = {"ok": ok, "kind": kind, "truth": t.value or t.status, "pred": p.value if p_has else p.status}
    th = {h.value for h in truth.h_codes}
    ph = {(h.value or "").strip() for h in pred.h_codes if h.status in FOUND}
    comps_t = {c.cas.value: c for c in truth.components if c.cas.value}
    comps_p = {(c.cas.value or "").strip(): c for c in pred.components if c.cas.value}
    comp_ok = 0
    for cas, c in comps_t.items():
        pc = comps_p.get(cas)
        if pc and parse_range(c.concentration.value or "", kind="conc") == parse_range(pc.concentration.value or "", kind="conc"):
            comp_ok += 1
    conf_t = sum(1 for c in truth.components if c.confidential)
    conf_p_invented = sum(1 for c in pred.components if (c.cas.value or "").strip() and (c.cas.value or "").strip() not in comps_t)
    # evidence: every value the model claims must be quoted verbatim on the stated page
    claims = []
    for f in SCALARS:
        x = getattr(pred, f)
        if x.status in ("extracted", "not_provided", "not_applicable"):
            claims.append(x)
    claims += [h for h in pred.h_codes if h.status == "extracted"]
    for c in pred.components:
        claims += [c.name, c.concentration]
    ev_ok = sum(1 for x in claims if x.quote and x.page and 1 <= x.page <= len(pages) and quote_on_page(x.quote, pages[x.page - 1]))
    inc_t = [r for r in truth.incompatible_materials]
    inc_p = [r for r in pred.incompatible_materials]
    scope = []
    for r in inc_t:
        m = next((q for q in inc_p if _norm(r.text.split(":")[-1]) in _norm(q.text) or _norm(q.text) in _norm(r.text)), None)
        scope.append({"truth_text": r.text, "truth_scope": r.scope, "pred_scope": m.scope if m else None,
                      "pred_quote": m.scope_quote if m else None, "found": m is not None,
                      "scope_ok": bool(m and m.scope == r.scope)})
    return {"scalar_fields": fields,
            "scalar_accuracy": round(sum(v["ok"] for v in fields.values()) / len(fields), 3),
            "h_codes": {"truth": sorted(th), "pred": sorted(ph), "precision": round(len(th & ph) / len(ph), 3) if ph else None,
                        "recall": round(len(th & ph) / len(th), 3) if th else None},
            "components": {"truth_with_cas": len(comps_t), "cas_and_range_correct": comp_ok,
                           "confidential_in_truth": conf_t, "pred_cas_not_in_truth": conf_p_invented},
            "evidence": {"claims": len(claims), "quote_on_stated_page": ev_ok,
                         "rate": round(ev_ok / len(claims), 3) if claims else None},
            "restrictions": {"truth": len(inc_t), "pred": len(inc_p), "scope": scope}}


# ------------------------------------------------------------------ simulated reviewer
def truth_answer(qid: str, truth: SdsExtraction, inp: dict) -> str:
    """Answers a question the way a careful reviewer would, using the answer key (counted separately)."""
    if qid == "request:quantity":
        return f"{inp['per_container']} {inp['unit']} {inp['count']}"
    if qid == "request:location_id":
        return inp["location_id"]
    if qid == "request:recognition_distance_m":
        return "3"
    if qid == "request:transaction_type":
        return "new_product"
    f = qid.split(":", 1)[1]
    if f == "components":
        return "\n".join(f"{c.name.value or '영업비밀'} | {c.cas.value or '영업비밀'} | {c.concentration.value} {c.concentration.unit or ''}".strip()
                         for c in truth.components)
    if f == "h_codes":
        return ", ".join(h.value for h in truth.h_codes) or "해당 없음"
    if f == "incompatible_materials":
        return truth.incompatible_materials[0].text.split(":", 1)[-1].strip() if truth.incompatible_materials else "자료 없음"
    f = f.split("[")[0]
    x = getattr(truth, f)
    if isinstance(x, list):
        return "\n".join((i.value or "") for i in x) or "자료 없음"
    if x.status == "not_provided":
        return "자료 없음"
    if x.status == "not_applicable":
        return "해당 없음"
    if f == "physical_state":
        return normalise_state(x.value) or x.value
    return x.value or "자료 없음"


# ------------------------------------------------------------------ run
def run_one(doc: str, policy: str, num_ctx: int, workdir: Path, simulate_reviewer: bool = True) -> dict:
    os.environ["CSA_OLLAMA_NUM_CTX"] = str(num_ctx)
    os.environ["CSA_OLLAMA_THINK"] = "0"
    eng = make_engine(f"sqlite:///{(workdir / f'{doc}_{policy}_{num_ctx}.db').as_posix()}")
    init_db(eng)
    sm = make_sessionmaker(eng)
    with sm() as s, s.begin():
        seed(s)
    up, out = workdir / "up", workdir / "out"
    up.mkdir(exist_ok=True)
    quota = QuotaGuard(eng, sm, QuotaConfig(models={}, workflow={"local": WorkflowLimits(500, 10**8)}))
    runner = Runner(sm, Limits(max_loop_iterations=40), up, make_deps_factory(sm, Settings(), up, out, quota=quota))
    tdata = json.loads((SYN / f"{doc}.truth.json").read_text(encoding="utf-8"))
    pdf = SYN / f"{doc}.pdf"
    sampler = Sampler()
    sampler.start()
    t0 = time.time()
    ctx = runner.start(workspace_id=WS, user_id=REV, data=pdf.read_bytes(), mode="local", request=tdata["input"], policy=policy)
    truth = SdsExtraction.model_validate(tdata["extraction"])
    answered: list[str] = []
    first_stop = None
    llm_extraction = None
    try:
        ctx = runner.advance(ctx.run_id, WS)
        first_stop = ctx.state
        llm_extraction = ctx.extraction
        rounds = 0
        while simulate_reviewer and ctx.state == "waiting_for_input" and rounds < 4:
            ans = {q.qid: truth_answer(q.qid, truth, tdata["input"]) for q in ctx.questions}
            answered += list(ans)
            ctx = runner.answer(ctx.run_id, WS, REV, ans)
            rounds += 1
        err = None
    except Exception as e:  # recorded as a failure mode
        err = f"{type(e).__name__}: {e}"
        ctx = runner.load(ctx.run_id, WS)
    wall = time.time() - t0
    sampler.stop = True
    sampler.join()
    with sm() as s:
        evs = list(s.scalars(select(RunEvent).where(RunEvent.run_id == ctx.run_id).order_by(RunEvent.seq)))
    calls = [e.payload for e in evs if e.kind == "llm_call"]
    by_purpose = {}
    for c in calls:
        k = c["purpose"].split(":")[0]
        d = by_purpose.setdefault(k, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "latency_ms": 0})
        d["calls"] += 1
        d["input_tokens"] += c["input_tokens"]
        d["output_tokens"] += c["output_tokens"]
        d["latency_ms"] += c["latency_ms"]
    statuses = {}
    for c in calls:
        statuses[c["status"]] = statuses.get(c["status"], 0) + 1
    gen = [c["metrics"].get("gen_tok_per_s") for c in calls if c.get("metrics", {}).get("gen_tok_per_s")]
    prompt_tokens = [c["input_tokens"] for c in calls]
    pages = page_texts(pdf)
    # accuracy is scored on the MODEL's extraction (before any reviewer answer)
    sc = score(truth, SdsExtraction.model_validate(llm_extraction or {}), pages) if llm_extraction else None
    tools = [(e.name, e.payload.get("args", {}).get("mode")) for e in evs if e.kind == "tool_call"]
    return {"doc": doc, "policy": policy, "num_ctx": num_ctx, "final_state": ctx.state, "error": err or ctx.error,
            "completed_unaided": first_stop == "waiting_for_approval",
            "reached_approval": ctx.state == "waiting_for_approval",
            "first_stop": first_stop, "reviewer_answers": answered,
            "questions": [q.qid for q in ctx.questions],
            "wall_s": round(wall, 1), "llm_calls": len(calls), "by_purpose": by_purpose, "call_status": statuses,
            "input_tokens": sum(c["input_tokens"] for c in calls), "output_tokens": sum(c["output_tokens"] for c in calls),
            "max_prompt_tokens": max(prompt_tokens) if prompt_tokens else 0,
            "context_full_calls": sum(1 for c in calls if c.get("metrics", {}).get("context_full")),
            "output_cut_calls": sum(1 for c in calls if c.get("metrics", {}).get("output_cut")),
            "gen_tok_per_s_mean": round(sum(gen) / len(gen), 1) if gen else None,
            "retries": [t for t in tools if t[1] in ("page_retry", "escalate")],
            "validation": {k: (ctx.validation or {}).get(k) for k in ("missing_required", "ambiguous", "verified_fields", "page_corrections", "label_mismatches", "components_unlisted")},
            "compat_overall": (ctx.compatibility or {}).get("overall"),
            "classification": [(c["label"], c["status"]) for c in (ctx.classification or {}).get("kr_hazmat", [])],
            "llm_decisions": ctx.llm_decisions, "resources": sampler.summary(), "score": sc}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", default="S01,S02,S04")
    ap.add_argument("--policies", default="agent,gated")
    ap.add_argument("--num-ctx", default="8192")
    ap.add_argument("--record", action="store_true", help="record genuine outputs for Demo replay")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if a.record:
        os.environ["CSA_RECORD_REPLAY"] = "1"
        os.environ.setdefault("CSA_REPLAY_DIR", str(ROOT / "data" / "replay"))
    work = Path(tempfile.mkdtemp(prefix="csa_pilot_"))
    results = []
    for nc in [int(x) for x in a.num_ctx.split(",")]:
        for doc in a.docs.split(","):
            for pol in a.policies.split(","):
                r = run_one(doc, pol, nc, work)
                results.append(r)
                print(json.dumps({k: r[k] for k in ("doc", "policy", "num_ctx", "final_state", "llm_calls", "input_tokens",
                                                     "output_tokens", "wall_s")}, ensure_ascii=False), flush=True)
    meta = {"kind": "local_pilot", "model": os.environ.get("CSA_OLLAMA_MODEL", "qwen3.5:4b"), "think": False,
            "started": datetime.now().isoformat(timespec="seconds"), "external_calls": 0,
            "hardware": "i9-9900KS, RTX 2070 Super 8 GB, 32 GB RAM", "results": results}
    dst = Path(a.out) if a.out else ROOT / "eval" / "results" / f"local_pilot_{datetime.now():%Y%m%d_%H%M}.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("saved", dst)


if __name__ == "__main__":
    main()
