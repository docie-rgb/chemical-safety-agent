"""Frozen local evaluation configuration (baseline L1).

`python eval/freeze.py write` records the configuration once; `check()` is called by the evaluator and refuses
to run when any recorded component changed (model digest, Ollama version, inference options, prompts, schema,
rules, harness code). A change after the freeze must be a new configuration id, never a silent edit.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import os  # noqa: E402
CONFIG_ID = os.environ.get("CSA_EVAL_CONFIG", "L1")
FROZEN = ROOT / "eval" / "config" / f"local_baseline_{CONFIG_ID}.json"

CODE_GROUPS = {
    "prompts_and_extraction": ["app/extraction/extract.py"],
    "extraction_schema": ["app/extraction/schema.py"],
    "validation": ["app/extraction/validate.py", "app/extraction/numbers.py", "app/pdf/parser.py", "app/pdf/sections.py"],
    "rules_engine_code": sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "app" / "rules_engine").glob("*.py")),
    "agent_harness": sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "app" / "agent").glob("*.py"))
                     + ["app/tools/registry.py", "app/tools/impl.py", "app/llm/client.py", "app/llm/providers.py", "app/llm/base.py"],
    "rules_data": sorted(str(p.relative_to(ROOT)).replace("\\", "/") for p in (ROOT / "rules").glob("*.json")),
}


def _h(paths: list[str]) -> str:
    h = hashlib.sha256()
    for p in paths:
        fp = ROOT / p
        if fp.exists():
            h.update(p.encode() + b"\0" + fp.read_bytes() + b"\0")
    return h.hexdigest()


def current() -> dict:
    from app.extraction.extract import GROUPS, SYSTEM_EXTRACT, SYSTEM_SCOPE, llm_schema, group_model
    from app.extraction.schema import SdsExtraction
    tags = httpx.get("http://127.0.0.1:11434/api/tags", timeout=10).json()["models"]
    m = next(t for t in tags if t["name"] == "qwen3.5:4b")
    ver = httpx.get("http://127.0.0.1:11434/api/version", timeout=10).json()["version"]
    schemas = json.dumps({g: llm_schema(group_model(g)) for g in GROUPS}, sort_keys=True, ensure_ascii=False)
    return {
        "config_id": CONFIG_ID,
        "model": {"name": "qwen3.5:4b", "digest": m["digest"], "size_bytes": m["size"], "quantization": m["details"]["quantization_level"],
                  "parameter_size": m["details"]["parameter_size"]},
        "runtime": {"provider": "ollama", "ollama_version": ver},
        "inference": {"num_ctx": 8192, "think": False, "temperature": 0, "num_predict_extract": 3072, "keep_alive": "10m",
                      "policy": "gated", "mode": "local"},
        "prompt_version": hashlib.sha256((SYSTEM_EXTRACT + "\n" + SYSTEM_SCOPE).encode()).hexdigest(),
        "llm_schema_version": hashlib.sha256(schemas.encode()).hexdigest(),
        "extraction_schema_fields": sorted(SdsExtraction.model_fields),
        "code": {k: _h(v) for k, v in CODE_GROUPS.items()},
    }


def check(allow_drift: bool = False) -> dict:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    cur = current()
    drift = [k for k in ("model", "runtime", "inference", "prompt_version", "llm_schema_version")
             if frozen[k] != cur[k]] + [f"code.{k}" for k in frozen["code"] if frozen["code"][k] != cur["code"].get(k)]
    if drift and not allow_drift:
        raise SystemExit(f"configuration drift from frozen {CONFIG_ID}: {drift} — record a new configuration id instead of editing")
    return {"config_id": frozen["config_id"], "drift": drift, "frozen_at": frozen.get("frozen_at")}


if __name__ == "__main__":
    if sys.argv[1:] == ["write"]:
        if FROZEN.exists():
            raise SystemExit(f"{FROZEN} exists — frozen configurations are never overwritten")
        FROZEN.parent.mkdir(parents=True, exist_ok=True)
        c = current()
        c["frozen_at"] = "2026-12-14"
        c["note"] = {"L1": ("Frozen before the independent evaluation. Pre-freeze changes after the pilot: context-budget "
                            "subdivision (no truncation), all evidence fixes from the pilot."),
                     "L2": ("L1 + post-L1 fixes after L1 results were preserved: D1 empty concentration, D2 answer validation, "
                            "D3 user-entered section 10, F1 [PAGE n] marker in quotes, F2 status phrase given as value, "
                            "F3 signal-word closed set. Prompts, schema, model, rules unchanged."),
                     "L2.1": ("L2 + D4: a mandatory field the reviewer confirms unavailable ends the run blocked "
                              "(outcome 3) instead of failed. Only agent/runner.py changed.")}.get(CONFIG_ID, "")
        FROZEN.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
        print("frozen", FROZEN)
    else:
        print(json.dumps(check(allow_drift=True), ensure_ascii=False))
