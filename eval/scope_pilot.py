"""Storage-restriction scope interpretation with the REAL local model (Ollama, no external call).

1. Sends the 8 annotated restriction sentences of eval/compat_experiment.py to interpret_scopes
   (one batched call, repeated N times to check stability) and scores them against the annotator
   labels (annotator labels are a Claude draft, not independently reviewed).
2. Re-runs the A/B/C experiment with the model's scopes: arms B|local and C|local.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import compat_experiment as X  # noqa: E402
from app.extraction.extract import interpret_scopes  # noqa: E402
from app.llm.client import LlmClient  # noqa: E402
from app.llm.providers import OllamaProvider  # noqa: E402
from app.rules_engine.compatibility import review_pair, scope_is_validated  # noqa: E402
from typing import get_args  # noqa: E402

from app.rules_engine.facts import Evidence, RestrictionScope  # noqa: E402

VALID = set(get_args(RestrictionScope))
from app.rules_engine.loader import load_rules  # noqa: E402


def main(repeats: int = 3):
    os.environ.setdefault("CSA_OLLAMA_THINK", "0")
    client = LlmClient(OllamaProvider(num_ctx=4096))
    texts = list(X.ANNOTATOR_SCOPES)
    runs = []
    for i in range(repeats):
        t0 = time.time()
        items = interpret_scopes(client, [("제품", t) for t in texts])
        got = {it.index: (it.scope if it.scope in VALID else "unclear", it.scope_quote) for it in items}
        invalid = [it.scope for it in items if it.scope not in VALID]
        runs.append({"seconds": round(time.time() - t0, 1), "invalid_labels": invalid,
                     "scopes": {texts[k]: v for k, v in got.items() if 0 <= k < len(texts)}})
    first = runs[0]["scopes"]
    per_text = []
    for t in texts:
        ann_scope, ann_q = X.ANNOTATOR_SCOPES[t]
        preds = [r["scopes"].get(t, (None, None)) for r in runs]
        sc, q = preds[0]
        ev = Evidence(section=10, text=t, scope=sc, scope_quote=q)
        per_text.append({"text": t, "annotator": ann_scope, "model": [p[0] for p in preds], "model_quote": q,
                         "exact": sc == ann_scope, "quote_in_text": scope_is_validated(ev),
                         "stable": len({p[0] for p in preds}) == 1})
    # experiment arms with the model's scopes (first run)
    table = {t: first.get(t, ("unclear", None)) for t in texts}
    rules = load_rules()
    arms = {}
    rows = []
    for strategy in ("B_llm_scope", "C_llm_scope_validated"):
        agg = {"missed_hazard": 0, "hazard_not_conflict": 0, "unsupported_warning": 0, "benign_flagged": 0, "n": 0}
        for cid, new, ex, loc, truth, note in X.CASES:
            pr = review_pair(X.with_scopes(new, table, "llm"), X.with_scopes(ex, table, "llm"), X.LOC[loc], rules, strategy=strategy)
            s = X.score(truth, pr.result)
            for k, v in s.items():
                agg[k] += int(v)
            agg["n"] += 1
            rows.append({"arm": f"{strategy}|local_qwen", "case": cid, "truth": truth, "result": pr.result})
        arms[f"{strategy}|local_qwen"] = agg
    out = {"kind": "scope_pilot_local", "model": "qwen3.5:4b", "think": False, "date": datetime.now().isoformat(timespec="seconds"),
           "external_calls": 0, "llm_calls": client.totals["calls"], "tokens": client.totals,
           "accuracy_exact": round(sum(p["exact"] for p in per_text) / len(per_text), 3),
           "quote_validated_rate": round(sum(p["quote_in_text"] for p in per_text) / len(per_text), 3),
           "stable_rate": round(sum(p["stable"] for p in per_text) / len(per_text), 3),
           "per_text": per_text, "runs": runs, "experiment": arms, "rows": rows}
    dst = ROOT / "eval" / "results" / "scope_pilot_local.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("accuracy_exact", "quote_validated_rate", "stable_rate", "experiment", "llm_calls")},
                     ensure_ascii=False, indent=1))
    for p in per_text:
        print(p["annotator"], p["model"], p["model_quote"], "|", p["text"])


if __name__ == "__main__":
    main()
