"""Builds the field-level evaluation keys used by eval/local_eval.py (run once BEFORE the evaluation).

- Synthetic: from eval/datasets/synthetic/*.truth.json (generator ground truth, exact by construction).
- Real: from eval/ground_truth/real/R0*_draft.json + rendered-page review corrections
  (eval/ground_truth/real/rendered_review/). Status stays draft: annotator = Claude, rendered-page check = Claude
  subagents; no independent human review yet. Real keys are written under eval/ground_truth/real/ (git-ignored).

Field truth kinds:
  value   — the SDS states a value; accept = acceptable written forms
  status  — the SDS explicitly says 'no data' / 'not applicable'; statuses = acceptable model statuses
  absent  — the SDS has no such item; correct behaviour = no accepted value
  either  — combined label (e.g. 'Density / Specific Gravity'): either field may carry it; scored once
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYN = ROOT / "eval" / "datasets" / "synthetic"
OUT_SYN = ROOT / "eval" / "ground_truth" / "field_keys_synthetic_L1.json"
OUT_REAL = ROOT / "eval" / "ground_truth" / "real" / "field_keys_real_L1.json"

SCALARS = ["product_name", "supplier", "revision_date", "signal_word", "physical_state", "flash_point", "boiling_point",
           "auto_ignition", "specific_gravity", "density", "ph", "solubility", "hazmat_statement"]

DEV = ["S01", "S02", "S04"]                       # used to tune the pilot — never reported as holdout
HOLDOUT_SYN = ["S01-WS", "S03a", "S03b", "S04-B", "S04-C", "S05", "S06", "S07", "S09", "S10R", "S11", "S12"]
REAL = ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08"]


def syn_key(cid: str) -> dict:
    t = json.loads((SYN / f"{cid}.truth.json").read_text(encoding="utf-8"))
    x = t["extraction"]
    fields = {}
    for f in SCALARS:
        v = x[f]
        if v["status"] == "extracted":
            fields[f] = {"kind": "value", "accept": [v["value"]], "quote": v.get("quote")}
        elif v["status"] in ("not_provided", "not_applicable"):
            fields[f] = {"kind": "status", "statuses": [v["status"]], "quote": v.get("quote")}
        else:
            fields[f] = {"kind": "absent"}
    comps = [{"names": [c["name"]["value"]] if c["name"]["value"] else [], "cas": [c["cas"]["value"]] if c["cas"]["value"] else [],
              "conc": c["concentration"]["value"], "conc_status": c["concentration"]["status"],
              "confidential": bool(c.get("confidential")), "quote": c["name"].get("quote")} for c in x["components"]]
    return {"doc_id": cid, "pdf": f"eval/datasets/synthetic/{cid}.pdf", "input": t["input"], "fields": fields,
            "h_codes": {"codes": [h["value"] for h in x["h_codes"]], "printed": bool(x["h_codes"])},
            "components": comps,
            "incompatible": [{"text": r["text"], "scope_label_draft": r.get("scope")} for r in x["incompatible_materials"]],
            "ppe_present": bool(x["ppe_statements"]), "source": "generator_truth"}


def V(*accept, page=None):
    return {"kind": "value", "accept": list(accept), "page": page}


def S(*statuses, page=None):
    return {"kind": "status", "statuses": list(statuses), "page": page}


A = {"kind": "absent"}
NA = ("not_applicable",)
NP = ("not_provided",)


def C(names, cas, conc, conf=False):
    return {"names": names, "cas": cas if isinstance(cas, list) else [cas], "conc": conc, "conc_status": "extracted", "confidential": conf}


# Real-document keys. Values copied from the verified drafts; corrections from the rendered-page review applied.
REAL_KEYS = {
    "R01": dict(input={"per_container": "20", "unit": "L", "count": 1, "location_id": "loc-acid"},
                fields=dict(product_name=V("KZ-A-S004_황산(Sulfuric Acid)", "KZ-A-S004", page=1), supplier=V("고려아연", page=1),
                            revision_date=V("2022-06-29", page=1), signal_word=V("위험", page=1), physical_state=V("액체", page=4),
                            flash_point=S(*NA, page=4), boiling_point=V("340℃", page=4), auto_ignition=S(*NA, page=5),
                            specific_gravity=V("1.8", page=5), density=A, ph=V("0.3(1N)", "0.3", page=4),
                            solubility=V("100 g / 100ml", page=5), hazmat_statement=S(*NA, page=9)),
                h=["H290", "H314", "H318", "H330", "H350", "H370", "H412"],
                comps=[C(["황산", "Sulfuric acid"], "7664-93-9", "93 ~ 98"), C(["물", "Water"], "7732-18-5", "2 ~ 7")],
                inc=["강산화제 및 강환원제의 접촉을 피하시오."]),
    "R02": dict(input={"per_container": "18", "unit": "L", "count": 2, "location_id": "loc-flam"},
                fields=dict(product_name=V("Mixed-Xylene", page=1), supplier=V("지에스칼텍스", page=1), revision_date=V("2025-12-31", page=1),
                            signal_word=V("위험", page=1), physical_state=V("액체", page=6), flash_point=V("28 °C", page=6),
                            boiling_point=V("137 ~ 143 °C", page=6), auto_ignition=V("463", page=6),
                            specific_gravity=V("0.865~0.875", page=6), density=A, ph=S(*NP, page=6), solubility=V("178 mg/l", page=6),
                            hazmat_statement=V("제4류 인화성액체제2석유류 비수용성액체", "제4류", page=13)),
                h=["H226", "H303", "H304", "H315", "H319", "H333", "H336", "H351", "H373"],
                comps=[C(["Xylene", "자일렌", "크실렌"], "1330-20-7", "80 ~ 90"), C(["Ethylbenzene", "에틸벤젠"], "100-41-4", "10 ~ 20"),
                       C(["Toluene", "톨루엔"], "108-88-3", "0.1 ~ 0.2")],
                inc=["가연성 물질"]),
    "R03": dict(input={"per_container": "20", "unit": "kg", "count": 1, "location_id": "loc-gas"},
                fields=dict(product_name=V("Propylene", page=1), supplier=V("지에스칼텍스", page=1), revision_date=V("2025-12-31", page=1),
                            signal_word=V("위험", page=1), physical_state=V("기체", page=5), flash_point=V("-108 °C", page=5),
                            boiling_point=S(*NP, page=5), auto_ignition=V("455", page=5),
                            specific_gravity={"kind": "either", "pair": "density", "accept": ["0.0018", "0.5139"], "page": 5},
                            density={"kind": "either", "pair": "specific_gravity", "accept": ["0.0018", "0.5139"], "page": 5},
                            ph=S(*NP, page=5), solubility=S(*NP, page=5), hazmat_statement=S(*NA, page=8)),
                h=["H220", "H280", "H412"], comps=[C(["1-Propene", "Propylene", "프로필렌", "1-프로필렌"], "115-07-1", "100")],
                inc=["가연성 물질"]),
    "R04": dict(input={"per_container": "4", "unit": "L", "count": 2, "location_id": "loc-flam"},
                fields=dict(product_name=V("Acetone", page=1), supplier=V("Fisher Scientific", page=1), revision_date=V("18-Dec-2025", page=1),
                            signal_word=V("Danger", page=2), physical_state=V("Liquid", page=5), flash_point=V("-20 °C", page=5),
                            boiling_point=V("56 °C", page=5), auto_ignition=V("465 °C", page=5),
                            specific_gravity={"kind": "either", "pair": "density", "accept": ["0.790"], "page": 5},
                            density={"kind": "either", "pair": "specific_gravity", "accept": ["0.790"], "page": 5},
                            ph=V("7", page=5), solubility=V("Soluble", page=5), hazmat_statement=A),
                h=[], comps=[C(["Acetone"], "67-64-1", ">95")],
                inc=["Strong oxidizing agents, Strong reducing agents, Strong bases, Peroxides, Halogenated compounds, Alkali metals, Amines"]),
    "R05": dict(input={"per_container": "0.5", "unit": "L", "count": 4, "location_id": "loc-ox"},
                fields=dict(product_name=V("Hydrogen peroxide, 30%", "Hydrogen peroxide", page=1), supplier=V("Fisher Scientific", page=1),
                            revision_date=V("18-Dec-2025", page=1), signal_word=V("Danger", page=1), physical_state=V("Liquid", page=4),
                            flash_point=S(*NA, page=5), boiling_point=V("108 °C", page=5), auto_ignition=S(*NP, page=5),
                            specific_gravity={"kind": "either", "pair": "density", "accept": ["1.11"], "page": 5},
                            density={"kind": "either", "pair": "specific_gravity", "accept": ["1.11"], "page": 5},
                            ph=V("3.3", page=5), solubility=V("Miscible", page=5), hazmat_statement=A),
                h=[], comps=[C(["Water"], "7732-18-5", "65 - 80"), C(["Hydrogen peroxide"], "7722-84-1", "20 - 35")],
                inc=["Finely powdered metals, copper, Reducing Agent, Strong bases, Combustible material, Organic materials"]),
    "R06": dict(input={"per_container": "47", "unit": "L", "count": 1, "location_id": "loc-gas"},
                fields=dict(product_name=V("Nitrogen", page=1), supplier=V("Airgas", page=1), revision_date=V("3/28/2025", page=1),
                            signal_word=V("Warning", page=1), physical_state=V("Gas", page=5),
                            flash_point={"kind": "status", "statuses": ["not_applicable", "extracted_nonflammable"], "page": 5},
                            boiling_point=V("-196°C", page=5), auto_ignition=S(*NP, page=5), specific_gravity=S(*NA, page=5),
                            density={"kind": "optional", "accept": ["0.072"], "page": 5}, ph=S(*NA, page=5), solubility=S(*NP, page=5),
                            hazmat_statement=A),
                h=["H280"], comps=[C(["Nitrogen"], "7727-37-9", "100")], inc=["No specific data."]),
    "R07": dict(input={"per_container": "0.333", "unit": "L", "count": 12, "location_id": "loc-flam"},
                fields=dict(product_name=V("WD-40 Multi-Use Product Aerosol", "WD-40", page=1), supplier=V("WD-40 Company", page=1),
                            revision_date=V("November 13, 2024", page=1), signal_word=V("DANGER", page=1),
                            physical_state=V("Liquid packaged as aerosol", "aerosol", page=3), flash_point=V("59°C", "138°F", page=3),
                            boiling_point=V("183 - 187°C", "361 - 369", page=3), auto_ignition=S(*NP, page=3),
                            specific_gravity={"kind": "absent_or_status", "statuses": ["not_provided"], "page": 3}, density=A,
                            ph=S(*NA, page=3), solubility=V("Insoluble in water", "Insoluble", page=3), hazmat_statement=A),
                h=[], comps=[C(["LVP Aliphatic Hydrocarbon"], "64742-47-8", "45-50"),
                             C(["Petroleum Base Oil"], ["64742-56-9", "64742-65-0", "64742-53-6", "64742-54-7", "64742-71-8"], "<35"),
                             C(["Aliphatic Hydrocarbon"], "64742-47-8", "10 - <25"), C(["Carbon Dioxide"], "124-38-9", "2-3")],
                inc=["Strong oxidizing agents."]),
    "R08": dict(input={"per_container": "20", "unit": "kg", "count": 1, "location_id": "loc-gen"},
                fields=dict(product_name=V("EM-6432", page=1), supplier=V("Nippon Ketjen", "지에스칼텍스", page=1), revision_date=V("2024-04-05", page=1),
                            signal_word=V("위험", page=1), physical_state=V("고체", page=5), flash_point=S(*NP, page=6), boiling_point=S(*NP, page=6),
                            auto_ignition=S(*NP, page=6), specific_gravity=S(*NP, page=6), density=A, ph=S(*NP, page=6),
                            solubility=S(*NP, page=6), hazmat_statement=S(*NA, page=13)),
                h=["H317", "H350", "H373", "H412"],
                comps=[C(["Zeolites", "제올라이트"], "1318-02-1", "45 ~ 50"), C(["Aluminium oxide", "Aluminum oxide", "산화알루미늄"], "1344-28-1", "25 ~ 30"),
                       C(["Tungsten trioxide", "삼산화텅스텐"], "1314-35-8", "25 ~ 30"), C(["Nickel monoxide", "산화니켈"], "1313-99-1", "1 ~ 5")],
                inc=["가연성 물질"]),
}


def real_key(rid: str) -> dict:
    d = json.loads((ROOT / "eval" / "ground_truth" / "real" / f"{rid}_draft.json").read_text(encoding="utf-8"))
    k = REAL_KEYS[rid]
    pdf = Path(d["source_file"])
    return {"doc_id": rid, "pdf": str(pdf).replace("\\", "/"), "input": k["input"], "fields": k["fields"],
            "h_codes": {"codes": k["h"], "printed": bool(k["h"])}, "components": k["comps"],
            "incompatible": [{"text": t, "scope_label_draft": None} for t in k["inc"]], "ppe_present": True,
            "source": "draft_unverified_annotator_claude + rendered_page_check_claude (no independent human review)",
            "source_sha256": d["source_sha256"]}


def main():
    syn = {"status": "final_before_execution", "date": "2026-12-14", "dev": DEV, "holdout": HOLDOUT_SYN,
           "keys": {c: syn_key(c) for c in DEV + HOLDOUT_SYN}}
    real = {"status": "draft_verified_against_rendered_pages_by_claude__not_independently_reviewed", "date": "2026-12-14",
            "keys": {r: real_key(r) for r in REAL}}
    for path, obj in ((OUT_SYN, syn), (OUT_REAL, real)):
        if path.exists():
            raise SystemExit(f"{path} exists — keys are frozen; changes go through CHANGELOG with a new version")
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
        print(path.name, hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
