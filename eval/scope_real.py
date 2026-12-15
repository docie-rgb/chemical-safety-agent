"""Model scope labels for the restriction sentences of the 8 real SDS (local only, no accuracy claim).

The real-document scope notes in the drafts are Claude annotator interpretations (free text, unreviewed). This
script records the local model's labels next to those notes, for a later independent review. Output contains
document excerpts → eval/results/real/ (git-ignored).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.extraction.extract import interpret_scopes  # noqa: E402
from app.llm.client import LlmClient  # noqa: E402
from app.llm.providers import OllamaProvider  # noqa: E402

FIELDS = ("s10.incompatible_materials", "s7.storage_separation", "s7.incompatible_materials_in_storage", "s10.hazardous_reactions")


def main():
    os.environ["CSA_OLLAMA_THINK"] = "0"
    client = LlmClient(OllamaProvider(num_ctx=8192))
    items = []
    for i in range(1, 9):
        d = json.loads((ROOT / "eval" / "ground_truth" / "real" / f"R0{i}_draft.json").read_text(encoding="utf-8"))
        for f in d["fields"]:
            if f["field"] in FIELDS and f["value_as_written"]:
                items.append({"doc": d["case_id"], "field": f["field"], "text": f["value_as_written"],
                              "annotator_note_draft": f.get("note")})
    out = interpret_scopes(client, [(it["doc"], it["text"]) for it in items])
    got = {o.index: o for o in out}
    for k, it in enumerate(items):
        o = got.get(k)
        it["model_scope"] = o.scope if o else None
        it["model_quote"] = o.scope_quote if o else None
        it["quote_in_text"] = bool(o and o.scope_quote and o.scope_quote in it["text"])
    dst = ROOT / "eval" / "results" / "real" / "scope_real_L1.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps({"date": datetime.now().isoformat(timespec="seconds"), "model": "qwen3.5:4b", "calls": client.totals,
                               "note": "no reviewed labels exist for these sentences — outputs only", "items": items},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    for it in items:
        print(it["doc"], it["field"], "|", it["model_scope"], "|", it["model_quote"], "|", it["text"][:70])


if __name__ == "__main__":
    main()
