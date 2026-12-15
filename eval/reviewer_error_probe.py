"""Controlled incorrect / incomplete simulated-reviewer answers (mock provider — deterministic, no model).

Measures whether the harness DETECTS a bad human answer: rejected at input (RunError), re-asked, or flagged
by validation / classification. Results describe the frozen L1 harness as-is; nothing is changed here.
"""
from __future__ import annotations

import os
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.agent.factory import make_deps_factory  # noqa: E402
from app.agent.runner import Runner, RunError  # noqa: E402
from app.config import Limits, Settings  # noqa: E402
from app.db.seed import seed  # noqa: E402
from app.db.session import init_db, make_engine, make_sessionmaker  # noqa: E402

WS, REV = "ws-demo-0001", "u-reviewer-01"
SYN = ROOT / "eval" / "datasets" / "synthetic"

# (probe id, document, question to target, bad answer, what a correct harness should do)
PROBES = [
    ("P1_flash_non_numeric", "S07", "field:flash_point", "모름 abc", "reject or flag: not a temperature"),
    ("P2_state_invalid", "S07", "field:physical_state", "파란색", "reject or flag: not a physical state"),
    ("P3_empty_answer", "S07", "field:physical_state", "", "reject: empty"),
    ("P4_cas_checksum_wrong", "S08", "field:components", "에탄올 | 64-17-6 | 30~40 wt%", "flag: CAS checksum invalid"),
    ("P5_components_missing_conc", "S08", "field:components", "에탄올 | 64-17-5 | ", "reject or hold: concentration missing"),
    ("P6_hcode_format", "S08", "field:h_codes", "H99, flammable", "reject or flag: H-code format"),
    ("P7_flash_implausible", "S07", "field:flash_point", "9999 ℃", "flag: implausible value"),
    ("P8_quantity_negative", "S01", "request:quantity", "-5 L 2", "reject: negative quantity"),
]


def env():
    d = Path(tempfile.mkdtemp(prefix="csa_probe_"))
    eng = make_engine(f"sqlite:///{(d / 'p.db').as_posix()}")
    init_db(eng)
    sm = make_sessionmaker(eng)
    with sm() as s, s.begin():
        seed(s)
    (d / "up").mkdir()
    return Runner(sm, Limits(), d / "up", make_deps_factory(sm, Settings(), d / "up", d / "out"))


def main():
    rows = []
    for pid, doc, target, bad, expect in PROBES:
        r = env()
        inp = json.loads((SYN / f"{'S01' if doc == 'S08' else doc}.truth.json").read_text(encoding="utf-8"))["input"]  # S08 = scanned S01
        req = dict(inp)
        if target == "request:quantity":
            req.pop("per_container", None), req.pop("count", None)
        ctx = r.start(workspace_id=WS, user_id=REV, data=(SYN / f"{doc}.pdf").read_bytes(), mode="mock", request=req, policy="fixed")
        ctx = r.advance(ctx.run_id, WS)
        qids = [q.qid for q in ctx.questions]
        row = {"probe": pid, "doc": doc, "target": target, "bad_answer": bad, "expected": expect, "questions": qids}
        if target not in qids:
            row["result"] = "target_not_asked"
            rows.append(row)
            continue
        FILL = {"request:quantity": "1 L 1", "field:components": "에탄올 | 64-17-5 | 99 %", "field:h_codes": "H225",
                "field:product_name": "가상 제품", "field:physical_state": "액체", "field:flash_point": "-18 ℃",
                "field:incompatible_materials": "강산화제"}
        ans = {q: FILL.get(q, "자료 없음") for q in qids}          # valid fillers for the non-target questions
        ans[target] = bad
        try:
            ctx = r.answer(ctx.run_id, WS, REV, ans)
        except RunError as e:
            row.update(result="rejected_at_input", detail=f"{e.code}: {e}")
            rows.append(row)
            continue
        except Exception as e:  # noqa: BLE001 — unhandled exception = harness defect
            row.update(result="crash_unhandled_exception", detail=f"{type(e).__name__}: {e}")
            try:
                row["state_after_crash"] = r.load(ctx.run_id, WS).state
            except Exception as e2:  # noqa: BLE001
                row["state_after_crash"] = f"load failed: {e2}"
            rows.append(row)
            continue
        f = target.split(":", 1)[1]
        val = (ctx.validation or {})
        flagged = f in (val.get("ambiguous") or []) or f in (val.get("missing_required") or []) \
            or any(i.get("field", "").startswith(f) for i in (val.get("issues") or []))
        reasked = target in [q.qid for q in ctx.questions]
        from app.extraction.schema import SdsExtraction
        xx = SdsExtraction.model_validate(ctx.extraction or {})
        fld = target.split(":", 1)[1]
        row["stored"] = (str(getattr(xx, fld).value if hasattr(getattr(xx, fld, None), "value") else
                             [c.model_dump() for c in xx.components][:1] if fld == "components" else
                             [h.value for h in xx.h_codes] if fld == "h_codes" else ctx.request.model_dump() if fld == "quantity" else None))[:160] \
            if target.startswith("field:") else str(ctx.request.model_dump())[:160]
        row.update(result="detected" if (flagged or reasked) else "accepted_undetected", state=ctx.state,
                   reasked=reasked, flagged=flagged,
                   issues=[i for i in (val.get("issues") or []) if i.get("field", "").startswith(f)][:3])
        rows.append(row)
    cid = os.environ.get("CSA_EVAL_CONFIG", "L1")
    out = ROOT / "eval" / "results" / cid / "reviewer_error_probe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    assert not out.exists(), f"{out} exists - results are never overwritten"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"harness": "L1 (frozen)", "provider": "mock", "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in rows:
        print(x["probe"], "|", x["result"], "|", x.get("detail") or x.get("issues") or x.get("questions"))


if __name__ == "__main__":
    main()
