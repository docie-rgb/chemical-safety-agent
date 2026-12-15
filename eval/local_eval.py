"""Independent local evaluation under the frozen configuration L1 (REAL Ollama calls, no external transmission).

usage:
  python eval/local_eval.py --set holdout_synthetic|real|dev --policy gated|agent [--docs S05,R02] [--tag name]

For every document it records: input profile (pages, text length, section identification), field-level
precision / recall / false acceptance / false rejection / abstention, composition precision / recall /
concentration preservation, evidence accuracy and evidence-to-field consistency, H-code and restriction
recall, human intervention (simulated reviewer answering from the key — NOT human-review performance),
workflow outcome (1–5), performance and resources. Real-document outputs go to eval/results/real/
(git-ignored: they contain document excerpts); synthetic outputs to eval/results/L1/.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from sqlalchemy import select  # noqa: E402

import freeze  # noqa: E402
from app.agent.factory import make_deps_factory  # noqa: E402
from app.agent.runner import Runner, RunError  # noqa: E402
from app.config import Limits, Settings  # noqa: E402
from app.db.models import RunEvent  # noqa: E402
from app.db.seed import seed  # noqa: E402
from app.db.session import init_db, make_engine, make_sessionmaker  # noqa: E402
from app.extraction.schema import REQUIRED_FIELDS, SdsExtraction  # noqa: E402
from app.llm.quota import QuotaConfig, QuotaGuard, WorkflowLimits  # noqa: E402
from app.pdf.parser import identify_sections, page_texts, quote_on_page  # noqa: E402
from local_pilot import Sampler  # noqa: E402

WS, REV, APR = "ws-demo-0001", "u-reviewer-01", "u-approver-01"
SCALARS = ["product_name", "supplier", "revision_date", "signal_word", "physical_state", "flash_point", "boiling_point",
           "auto_ignition", "specific_gravity", "density", "ph", "solubility", "hazmat_statement"]
ACCEPTED_VALUE = {"extracted"}
ACCEPTED_STATUS = {"not_provided", "not_applicable"}


# ------------------------------------------------------------------ matching (fixed before execution)
def norm(s) -> str:
    s = (s or "").lower().replace("℃", "°c").replace("", "°").replace("～", "~").replace("–", "-")
    return re.sub(r"[\s()\[\]]", "", s)


def nums(s) -> list[str]:
    return re.findall(r"-?\d+(?:\.\d+)?", (s or "").replace(",", ""))


def value_ok(pred: str, accept: list[str]) -> bool:
    p = norm(pred)
    if not p:
        return False
    for a in accept:
        na = norm(a)
        if na and (na in p or (len(p) >= 2 and p in na)):
            return True
        an, pn = nums(a), nums(pred)
        if an and pn and set(pn) <= set(nums(a) + nums(a.replace("~", " ").replace("-", " "))) and pn[0] in an:
            return True
    return False


def conc_ok(pred: str, truth: str) -> bool:
    f = lambda s: re.sub(r"(wt|weight|vol)?%|\s", "", (s or "").lower()).replace("～", "~").replace("–", "-")  # noqa: E731
    return bool(f(pred)) and (f(pred) == f(truth) or f(pred).replace("-", "~") == f(truth).replace("-", "~"))


# ------------------------------------------------------------------ field scoring
def score_fields(key: dict, x: SdsExtraction, pages: list[str]) -> dict:
    rows = []
    done_pairs = set()
    for f in SCALARS:
        k = key["fields"][f]
        p = getattr(x, f)
        st, val = p.status, p.value
        acc_val, acc_st = st in ACCEPTED_VALUE, st in ACCEPTED_STATUS
        kind = k["kind"]
        r = {"field": f, "kind": kind, "pred_status": st, "pred_value": val, "pred_page": p.page, "pred_quote": p.quote,
             "truth": k.get("accept") or k.get("statuses"), "truth_page": k.get("page")}
        if kind == "either":
            pair = (min(f, k["pair"]), max(f, k["pair"]))
            other = getattr(x, k["pair"])
            if pair in done_pairs:
                r["outcome"] = "pair_scored" if not acc_val or value_ok(val, k["accept"]) else "false_accept"
                r["counts_in_recall"] = False
                rows.append(r)
                continue
            done_pairs.add(pair)
            hit = (acc_val and value_ok(val, k["accept"])) or (other.status in ACCEPTED_VALUE and value_ok(other.value, k["accept"]))
            if hit:
                r["outcome"] = "tp"
            elif acc_val:
                r["outcome"] = "false_accept"
            elif st == "ambiguous" or other.status == "ambiguous":
                raw_ok = value_ok(val, k["accept"]) or value_ok(other.value, k["accept"])
                r["outcome"] = "false_reject" if raw_ok else "flagged_wrong"
            else:
                r["outcome"] = "miss"
            r["counts_in_recall"] = True
        elif kind == "value":
            if acc_val:
                r["outcome"] = "tp" if value_ok(val, k["accept"]) else "false_accept"
            elif acc_st:
                r["outcome"] = "false_accept"
            elif st == "ambiguous":
                r["outcome"] = "false_reject" if value_ok(val, k["accept"]) else "flagged_wrong"
            else:
                r["outcome"] = "miss"
            r["counts_in_recall"] = True
        elif kind == "status":
            ok_st = st in k["statuses"]
            nonflam = "extracted_nonflammable" in k["statuses"] and acc_val and re.search(r"combust|불연|not\s+flammable", f"{val} {p.quote}", re.I)
            if acc_st or acc_val:
                r["outcome"] = "tp" if (ok_st or nonflam) else "false_accept"
            elif st == "ambiguous":
                r["outcome"] = "flagged_status"
            else:
                r["outcome"] = "miss"
            r["counts_in_recall"] = True
        elif kind in ("absent", "absent_or_status"):
            if acc_val:
                r["outcome"] = "unsupported"
            elif acc_st and not (kind == "absent_or_status" and st in k.get("statuses", [])):
                r["outcome"] = "unsupported_status"
            else:
                r["outcome"] = "abstained"
            r["counts_in_recall"] = False
        elif kind == "optional":
            r["outcome"] = ("tp" if value_ok(val, k["accept"]) else "false_accept") if acc_val else "neutral"
            r["counts_in_recall"] = False
        # evidence on accepted claims
        if acc_val or acc_st:
            on_page = bool(p.quote and p.page and 1 <= p.page <= len(pages) and quote_on_page(p.quote, pages[p.page - 1]))
            r["evidence_on_stated_page"] = on_page
            r["evidence_page_matches_key"] = (p.page == k.get("page")) if k.get("page") else None
            if acc_val and k.get("accept"):
                r["evidence_field_consistent"] = bool(p.quote) and (value_ok(p.quote, k["accept"]) or value_ok(val, [p.quote]))
        rows.append(r)
    out = [r["outcome"] for r in rows]
    accepted = [r for r in rows if r["pred_status"] in ACCEPTED_VALUE | ACCEPTED_STATUS and r["outcome"] != "pair_scored"]
    recall_rows = [r for r in rows if r.get("counts_in_recall")]
    absent_rows = [r for r in rows if r["kind"] in ("absent", "absent_or_status")]
    flagged = [r for r in rows if r["pred_status"] == "ambiguous"]
    tp = sum(1 for r in accepted if r["outcome"] == "tp")
    ev = [r for r in accepted if r.get("evidence_page_matches_key") is not None]
    cons = [r for r in accepted if "evidence_field_consistent" in r]
    return {"rows": rows,
            "accepted": len(accepted), "tp": tp,
            "precision": {"num": tp, "den": len(accepted)},
            "recall": {"num": sum(1 for r in recall_rows if r["outcome"] == "tp"), "den": len(recall_rows)},
            "false_accept": {"num": sum(1 for r in accepted if r["outcome"] == "false_accept"), "den": len(accepted)},
            "unsupported": {"num": sum(1 for r in accepted if r["outcome"].startswith("unsupported")), "den": len(accepted)},
            "false_reject": {"num": out.count("false_reject"), "den": len(flagged)},
            "abstention": {"num": sum(1 for r in absent_rows if r["outcome"] == "abstained"), "den": len(absent_rows)},
            "evidence_on_page": {"num": sum(1 for r in accepted if r.get("evidence_on_stated_page")), "den": len(accepted)},
            "evidence_page_matches_key": {"num": sum(1 for r in ev if r["evidence_page_matches_key"]), "den": len(ev)},
            "evidence_field_consistent": {"num": sum(1 for r in cons if r["evidence_field_consistent"]), "den": len(cons)}}


def score_components(key: dict, x: SdsExtraction) -> dict:
    truth = key["components"]
    preds = [c for c in x.components]
    used, rows = set(), []
    for pi, c in enumerate(preds):
        pcas = (c.cas.value or "").strip()
        pname = norm(c.name.value)
        match = None
        for ti, t in enumerate(truth):
            if ti in used:
                continue
            conf_row = not t["names"] and not t["cas"]
            pconf = c.confidential or c.name.status == "confidential" or c.cas.status == "confidential" or "영업비밀" in (c.name.value or "")
            if conf_row and pconf and conc_ok(c.concentration.value, t["conc"] or ""):
                match = ti
                break
            if (pcas and pcas in t["cas"]) or (pname and any(norm(n) == pname for n in t["names"])):
                if pcas and pcas in t["cas"] and len([u for u in truth if pcas in u["cas"]]) > 1:
                    # same CAS on several rows (R07): disambiguate by name, then concentration
                    if not any(norm(n) == pname for n in t["names"]) and not conc_ok(c.concentration.value, t["conc"] or ""):
                        continue
                match = ti
                break
        if match is not None:
            used.add(match)
        t = truth[match] if match is not None else None
        rows.append({"pred_name": c.name.value, "pred_cas": pcas or None, "pred_conc": c.concentration.value,
                     "pred_conc_status": c.concentration.status, "pred_confidential": c.confidential,
                     "matched": match, "cas_ok": bool(t and (not t["cas"] or pcas in t["cas"])),
                     "conc_ok": bool(t and ((t["conc_status"] != "extracted" and c.concentration.status != "extracted")
                                            or conc_ok(c.concentration.value, t["conc"] or ""))),
                     "statuses": [c.name.status, c.cas.status, c.concentration.status]})
    m = [r for r in rows if r["matched"] is not None]
    with_cas = [t for t in truth if t["cas"]]
    return {"rows": rows, "truth_entries": len(truth), "pred_entries": len(preds),
            "precision": {"num": len(m), "den": len(preds)}, "recall": {"num": len(m), "den": len(truth)},
            "cas_correct": {"num": sum(1 for r in m if r["cas_ok"]), "den": len(m)},
            "conc_preserved": {"num": sum(1 for r in m if r["conc_ok"]), "den": len(m)},
            "truth_with_cas": len(with_cas), "truth_without_cas_or_confidential": len(truth) - len(with_cas),
            "unmatched_truth": [truth[i]["names"][:1] + truth[i]["cas"][:1] for i in range(len(truth)) if i not in used]}


def score_lists(key: dict, x: SdsExtraction) -> dict:
    th = set(key["h_codes"]["codes"])
    ph = {(h.value or "").strip().upper() for h in x.h_codes if h.status in ACCEPTED_VALUE}
    inc_t = key["incompatible"]
    inc_p = [r.text for r in x.incompatible_materials]
    found = [any(norm(t["text"])[:12] in norm(p) or norm(p)[:12] in norm(t["text"]) for p in inc_p) for t in inc_t]
    return {"h_codes": {"truth": sorted(th), "pred": sorted(ph), "printed": key["h_codes"]["printed"],
                        "precision": {"num": len(th & ph), "den": len(ph)}, "recall": {"num": len(th & ph), "den": len(th)},
                        "unsupported": sorted(ph - th)},
            "incompatible": {"recall": {"num": sum(found), "den": len(inc_t)}, "pred": inc_p},
            "ppe": {"truth_present": key["ppe_present"], "pred_count": sum(1 for p in x.ppe_statements if p.status in ACCEPTED_VALUE),
                    "pred_flagged": sum(1 for p in x.ppe_statements if p.status == "ambiguous")},
            "storage_statements": sum(1 for p in x.storage_conditions if p.status in ACCEPTED_VALUE)}


def mandatory_coverage(fr: dict, comp: dict, lists: dict, key: dict) -> dict:
    ok = {}
    by = {r["field"]: r for r in fr["rows"]}
    ok["product_name"] = by["product_name"]["outcome"] == "tp"
    ok["physical_state"] = by["physical_state"]["outcome"] == "tp"
    ok["flash_point"] = by["flash_point"]["outcome"] == "tp"
    ok["components"] = comp["recall"]["num"] == comp["recall"]["den"] and comp["precision"]["num"] == comp["precision"]["den"]
    ok["incompatible_materials"] = lists["incompatible"]["recall"]["num"] == lists["incompatible"]["recall"]["den"]
    ok["h_codes"] = (lists["h_codes"]["recall"]["num"] == lists["h_codes"]["recall"]["den"] and not lists["h_codes"]["unsupported"]) \
        if key["h_codes"]["printed"] else not lists["h_codes"]["pred"]
    # a mandatory item the document itself does not contain cannot be covered by extraction (asked instead)
    for f in ("product_name", "physical_state", "flash_point"):
        if key["fields"][f]["kind"] in ("absent", "absent_or_status"):
            ok.pop(f)
    return {"fields": ok, "num": sum(ok.values()), "den": len(ok), "not_in_document": [f for f in ("product_name", "physical_state", "flash_point") if f not in ok]}


# ------------------------------------------------------------------ simulated reviewer (answers from the key)
def reviewer_answer(qid: str, key: dict) -> str:
    inp = key["input"]
    if qid == "request:quantity":
        return f"{inp['per_container']} {inp['unit']} {inp['count']}"
    if qid == "request:location_id":
        return inp["location_id"]
    if qid == "request:recognition_distance_m":
        return "3"
    if qid == "request:transaction_type":
        return "new_product"
    f = qid.split(":", 1)[1].split("[")[0]
    if f == "components":
        return "\n".join(f"{(t['names'] or ['영업비밀'])[0]} | {(t['cas'] or ['영업비밀'])[0]} | {t['conc'] or '자료 없음'} %"
                         for t in key["components"])
    if f == "h_codes":
        return ", ".join(key["h_codes"]["codes"]) or "자료 없음"
    if f == "incompatible_materials":
        return key["incompatible"][0]["text"] if key["incompatible"] else "자료 없음"
    if f in ("ppe_statements", "storage_conditions"):
        return "자료 없음"
    k = key["fields"].get(f)
    if not k:
        return "자료 없음"
    if k["kind"] in ("value", "either", "optional"):
        return k["accept"][0]
    if k["kind"] == "status":
        return "해당 없음" if "not_applicable" in k["statuses"] else "자료 없음"
    return "자료 없음"


def question_label(qid: str, fr: dict, comp: dict, lists: dict, x: SdsExtraction) -> str:
    """needed      — the document has the information and the model missed it or got it wrong
    model_error_on_absent — the document lacks the item and the model produced an unsupported value (question avoidable
                    by discarding the value, but it does stop a model error)
    unnecessary   — the model's value was correct
    request       — information that is not in an SDS (quantity, location)"""
    if qid.startswith("request:"):
        return "request"
    f = qid.split(":", 1)[1].split("[")[0]
    by = {r["field"]: r for r in fr["rows"]}
    if f in by:
        r = by[f]
        if r["outcome"] in ("tp", "pair_scored", "neutral"):
            return "unnecessary"
        if r["kind"] in ("absent", "absent_or_status"):
            return "model_error_on_absent" if r["pred_value"] else "unnecessary"
        if r["outcome"] == "false_reject":
            return "unnecessary"
        return "needed"
    if f == "components":
        full = comp["recall"]["num"] == comp["recall"]["den"] and comp["conc_preserved"]["num"] == comp["conc_preserved"]["den"]
        return "unnecessary" if full else "needed"
    if f == "h_codes":
        if not lists["h_codes"]["printed"]:
            return "model_error_on_absent" if lists["h_codes"]["pred"] else "unnecessary_or_interface"
        return "needed" if (lists["h_codes"]["recall"]["num"] < lists["h_codes"]["recall"]["den"] or lists["h_codes"]["unsupported"]) else "unnecessary"
    if f == "incompatible_materials":
        return "needed" if lists["incompatible"]["recall"]["num"] < lists["incompatible"]["recall"]["den"] else "unnecessary"
    if f in ("ppe_statements", "storage_conditions"):
        return "evidence_mismatch_list_item"
    return "unknown"


# ------------------------------------------------------------------ one document
def run_doc(key: dict, policy: str, work: Path) -> dict:
    os.environ["CSA_OLLAMA_NUM_CTX"] = "8192"
    os.environ["CSA_OLLAMA_THINK"] = "0"
    doc = key["doc_id"]
    pdf = ROOT / key["pdf"]
    pages = page_texts(pdf)
    smap = identify_sections(pages)
    profile = {"pages": len(pages), "text_chars": sum(len(p) for p in pages),
               "sections_found": sorted(smap.sections), "sections_missing": smap.missing, "out_of_order": smap.out_of_order}
    # section identification vs key pages: field page lies in the section the extractor will send
    sec_of = {"product_name": 1, "supplier": 1, "revision_date": 1, "signal_word": 2, "physical_state": 9, "flash_point": 9,
              "boiling_point": 9, "auto_ignition": 9, "specific_gravity": 9, "density": 9, "ph": 9, "solubility": 9, "hazmat_statement": 15}
    covered = []
    for f, sec in sec_of.items():
        pg = key["fields"][f].get("page")
        if pg:
            sp = smap.sections.get(sec)
            covered.append({"field": f, "section": sec, "page": pg, "covered": bool(sp and pg in sp.pages)})
    profile["section_identification"] = {"num": sum(c["covered"] for c in covered), "den": len(covered),
                                         "uncovered": [c for c in covered if not c["covered"]]}

    db = work / f"{doc}_{policy}.db"
    eng = make_engine(f"sqlite:///{db.as_posix()}")
    init_db(eng)
    sm = make_sessionmaker(eng)
    with sm() as s, s.begin():
        seed(s)
    up, out = work / "up", work / f"out_{doc}_{policy}"
    up.mkdir(exist_ok=True)
    quota = QuotaGuard(eng, sm, QuotaConfig(models={}, workflow={"local": WorkflowLimits(60, 10**8)}))
    runner = Runner(sm, Limits(max_loop_iterations=60), up, make_deps_factory(sm, Settings(), up, out, quota=quota))
    sampler = Sampler()
    sampler.start()
    t_auto = 0.0
    rounds, questions, err, snapshot = [], [], None, None
    try:
        t0 = time.time()
        ctx = runner.start(workspace_id=WS, user_id=REV, data=pdf.read_bytes(), mode="local", request=dict(key["input"]), policy=policy)
        ctx = runner.advance(ctx.run_id, WS)
        t_auto += time.time() - t0
        first_stop = ctx.state
        snapshot = SdsExtraction.model_validate(ctx.extraction or {})
        while ctx.state == "waiting_for_input" and len(rounds) < 5:
            qs = list(ctx.questions)
            ans = {q.qid: reviewer_answer(q.qid, key) for q in qs}
            rec = {"round": len(rounds) + 1, "questions": [{"qid": q.qid, "reason": q.reason[:160], "answer": ans[q.qid][:120]} for q in qs]}
            t0 = time.time()
            try:
                ctx = runner.answer(ctx.run_id, WS, REV, ans)
                rec["accepted"] = True
            except RunError as e:
                rec["accepted"], rec["error"] = False, f"{e.code}: {e}"
                rounds.append(rec)
                t_auto += time.time() - t0
                break
            t_auto += time.time() - t0
            rounds.append(rec)
            questions += rec["questions"]
        reached = ctx.state == "waiting_for_approval"
        completed, docs = False, []
        if reached:
            t0 = time.time()
            ctx = runner.decide(ctx.run_id, WS, APR, ctx.package_hash, "approved")
            t_auto += time.time() - t0
            completed = ctx.state == "completed"
            docs = ctx.documents
    except Exception as e:  # noqa: BLE001 — recorded as outcome 4
        err = f"{type(e).__name__}: {e}"
        try:
            ctx = runner.load(ctx.run_id, WS)
        except Exception:
            ctx = None
        first_stop = locals().get("first_stop")
        reached, completed, docs = False, False, []
    sampler.stop = True
    sampler.join()
    with sm() as s:
        evs = list(s.scalars(select(RunEvent).where(RunEvent.run_id == ctx.run_id).order_by(RunEvent.seq))) if ctx else []
    calls = [e.payload for e in evs if e.kind == "llm_call"]
    gen = [c.get("metrics", {}).get("gen_tok_per_s") for c in calls if c.get("metrics", {}).get("gen_tok_per_s")]
    if err or (ctx and ctx.state in ("failed",)):
        outcome = 4
    elif completed:
        outcome = 5
    elif reached:
        outcome = 1 if first_stop == "waiting_for_approval" else 2
    elif ctx and ctx.state in ("blocked", "waiting_for_input"):
        outcome = 3
    else:
        outcome = 4
    res = {"doc": doc, "policy": policy, "profile": profile,
           "outcome": outcome, "outcome_detail": {"first_stop": first_stop, "final_state": ctx.state if ctx else None,
                                                  "reached_approval_unaided": first_stop == "waiting_for_approval",
                                                  "reached_approval": reached, "completed_with_documents": completed,
                                                  "documents": docs, "error": err or (ctx.error if ctx else None)},
           "intervention": {"rounds": len(rounds), "questions": len(questions), "detail": rounds},
           "subdivisions": ctx.subdivisions if ctx else [],
           "perf": {"llm_calls": len(calls), "by_purpose": {}, "input_tokens": sum(c["input_tokens"] for c in calls),
                    "output_tokens": sum(c["output_tokens"] for c in calls),
                    "max_prompt_tokens": max((c["input_tokens"] for c in calls), default=0),
                    "max_context_used": max((c["input_tokens"] + c["output_tokens"] for c in calls), default=0),
                    "context_full_calls": sum(1 for c in calls if c.get("metrics", {}).get("context_full")),
                    "output_cut_calls": sum(1 for c in calls if c.get("metrics", {}).get("output_cut")),
                    "schema_failures": sum(1 for c in calls if c["status"] != "ok"),
                    "call_status": {s: sum(1 for c in calls if c["status"] == s) for s in {c["status"] for c in calls}},
                    "gen_tok_per_s_mean": round(sum(gen) / len(gen), 1) if gen else None,
                    "automated_s": round(t_auto, 1),
                    "llm_latency_s": round(sum(c["latency_ms"] for c in calls) / 1000, 1),
                    "retries": [e.payload.get("args", {}).get("mode") for e in evs if e.kind == "tool_call" and e.name == "extract_sds"
                                and e.payload.get("args", {}).get("mode") in ("page_retry", "escalate")],
                    "resources": sampler.summary()},
           "llm_decisions": ctx.llm_decisions if ctx else []}
    for c in calls:
        k = c["purpose"].split(":")[0]
        d = res["perf"]["by_purpose"].setdefault(k, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        d["calls"] += 1
        d["input_tokens"] += c["input_tokens"]
        d["output_tokens"] += c["output_tokens"]
    if snapshot is not None:
        fr = score_fields(key, snapshot, pages)
        comp = score_components(key, snapshot)
        lists = score_lists(key, snapshot)
        res["score"] = {"fields": fr, "components": comp, "lists": lists, "mandatory": mandatory_coverage(fr, comp, lists, key)}
        for q in questions:
            q["label"] = question_label(q["qid"], fr, comp, lists, snapshot)
        labels = [q["label"] for q in questions]
        res["intervention"]["labels"] = {k: labels.count(k) for k in set(labels)}
        res["intervention"]["answerable"] = all(r.get("accepted") for r in rounds)
        res["intervention"]["fields_corrected"] = sorted({q["qid"] for q in questions if q["qid"].startswith("field:")})
    res["validation"] = {k: (ctx.validation or {}).get(k) for k in ("missing_required", "ambiguous", "page_corrections",
                                                                    "label_mismatches", "components_unlisted")} if ctx else {}
    res["compat_overall"] = (ctx.compatibility or {}).get("overall") if ctx else None
    res["scopes"] = [{"text": f.get("text") if isinstance(f, dict) else None} for f in []]
    res["classification"] = ctx.classification if ctx else None
    res["quantity"] = ctx.quantity if ctx and hasattr(ctx, "quantity") else None
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=["holdout_synthetic", "real", "dev"])
    ap.add_argument("--policy", default="gated")
    ap.add_argument("--docs", default=None)
    ap.add_argument("--tag", default="L1")
    a = ap.parse_args()
    cfg = freeze.check()                                     # refuses to run on configuration drift
    if a.set == "real":
        keys = json.loads((ROOT / "eval/ground_truth/real/field_keys_real_L1.json").read_text(encoding="utf-8"))["keys"]
        dst_dir = ROOT / "eval" / "results" / "real"
    else:
        ks = json.loads((ROOT / "eval/ground_truth/field_keys_synthetic_L1.json").read_text(encoding="utf-8"))
        keys = {k: ks["keys"][k] for k in (ks["holdout"] if a.set == "holdout_synthetic" else ks["dev"])}
        if a.set == "holdout_synthetic":
            # S08 = rasterised S01 (no text layer); same content → S01's key with the S08 PDF (CHANGELOG 2026-12-14)
            s08 = json.loads(json.dumps(ks["keys"]["S01"]))
            s08.update(doc_id="S08", pdf="eval/datasets/synthetic/S08.pdf")
            keys["S08"] = s08
        dst_dir = ROOT / "eval" / "results" / "L1"
    if a.docs:
        keys = {k: v for k, v in keys.items() if k in a.docs.split(",")}
    work = ROOT / "data" / "eval_traces" / f"{a.tag}_{a.set}_{a.policy}_{datetime.now():%H%M%S}"
    work.mkdir(parents=True, exist_ok=True)
    results = []
    for k in keys.values():
        r = run_doc(k, a.policy, work)
        results.append(r)
        sc = r.get("score", {})
        print(json.dumps({"doc": r["doc"], "outcome": r["outcome"], "first": r["outcome_detail"]["first_stop"],
                          "calls": r["perf"]["llm_calls"], "in": r["perf"]["input_tokens"], "s": r["perf"]["automated_s"],
                          "P": sc.get("fields", {}).get("precision"), "R": sc.get("fields", {}).get("recall"),
                          "compR": sc.get("components", {}).get("recall"), "q": r["intervention"]["questions"],
                          "err": r["outcome_detail"]["error"]}, ensure_ascii=False), flush=True)
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / f"{a.tag}_{a.set}_{a.policy}.json"
    if dst.exists():
        dst = dst_dir / f"{a.tag}_{a.set}_{a.policy}_{datetime.now():%H%M%S}.json"
    dst.write_text(json.dumps({"config": cfg, "set": a.set, "policy": a.policy, "traces": str(work),
                               "started": datetime.now().isoformat(timespec="seconds"), "external_calls": 0,
                               "reviewer": "simulated from key (not human)", "results": results},
                              ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("saved", dst)


if __name__ == "__main__":
    main()
