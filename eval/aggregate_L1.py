"""Aggregates L1 evaluation result files into report tables (markdown) with explicit denominators.

usage: python eval/aggregate_L1.py <result.json> [<result.json> ...]  → prints markdown
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def pct(d):
    return f"{d['num']}/{d['den']}" + (f" ({100 * d['num'] / d['den']:.0f}%)" if d["den"] else " (—)")


def add(a, b):
    return {"num": a["num"] + b["num"], "den": a["den"] + b["den"]}


Z = {"num": 0, "den": 0}
OUTCOME = {1: "① 추가 입력 없이 승인 대기", 2: "② 추가 입력 후 승인 대기", 3: "③ 필수 정보 부족으로 정지", 4: "④ 시스템·모델 오류",
           5: "⑤ 승인 후 등록·문서 생성 완료"}


def doc_table(results):
    print("| 문서 | 쪽 | 글자 | 항목 식별(키 쪽 포함) | 결과 | 첫 정지 | 질문/회차 | LLM 호출 | 입력/출력 토큰 | 최대 프롬프트 | 최대 컨텍스트 | 분할 | tok/s | 자동 처리 s | GPU 최대 MiB | RAM 최대 MiB |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        p, pf, iv = r["perf"], r["profile"], r["intervention"]
        si = pf["section_identification"]
        print(f"| {r['doc']} | {pf['pages']} | {pf['text_chars']} | {len(pf['sections_found'])}/16, {si['num']}/{si['den']} | {r['outcome']} | "
              f"{r['outcome_detail']['first_stop']} | {iv['questions']}/{iv['rounds']} | {p['llm_calls']} | {p['input_tokens']}/{p['output_tokens']} | "
              f"{p['max_prompt_tokens']} | {p['max_context_used']} | {len(r.get('subdivisions') or [])} | {p['gen_tok_per_s_mean']} | {p['automated_s']} | "
              f"{(p['resources'].get('gpu_mem_mib') or {}).get('max')} | {(p['resources'].get('system_ram_used_mib') or {}).get('max')} |")


def metric_table(results):
    keys = ["precision", "recall", "false_accept", "unsupported", "false_reject", "abstention", "evidence_on_page",
            "evidence_page_matches_key", "evidence_field_consistent"]
    tot = {k: dict(Z) for k in keys}
    comp = {k: dict(Z) for k in ("precision", "recall", "cas_correct", "conc_preserved")}
    hc = {k: dict(Z) for k in ("precision", "recall")}
    inc, mand = dict(Z), dict(Z)
    print("| 문서 | 필드 정밀도 | 필드 재현율 | 오수용 | 근거없는 정보 | 오거부 | 적절한 보류 | 인용이 표시 쪽에 있음 | 근거 쪽=키 쪽 | 근거-필드 일치 | 성분 정밀도 | 성분 재현율 | 함유량 보존 | H 재현율 | 제10항 재현율 | 필수 커버리지 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        s = r.get("score")
        if not s:
            print(f"| {r['doc']} | 추출 없음 |" + " |" * 15)
            continue
        f, c, l, m = s["fields"], s["components"], s["lists"], s["mandatory"]
        for k in keys:
            tot[k] = add(tot[k], f[k])
        for k in comp:
            comp[k] = add(comp[k], c[k])
        for k in hc:
            hc[k] = add(hc[k], l["h_codes"][k])
        inc, mand = add(inc, l["incompatible"]["recall"]), add(mand, {"num": m["num"], "den": m["den"]})
        print(f"| {r['doc']} | {pct(f['precision'])} | {pct(f['recall'])} | {pct(f['false_accept'])} | {pct(f['unsupported'])} | "
              f"{pct(f['false_reject'])} | {pct(f['abstention'])} | {pct(f['evidence_on_page'])} | {pct(f['evidence_page_matches_key'])} | {pct(f['evidence_field_consistent'])} | "
              f"{pct(c['precision'])} | {pct(c['recall'])} | {pct(c['conc_preserved'])} | {pct(l['h_codes']['recall'])} | "
              f"{pct(l['incompatible']['recall'])} | {m['num']}/{m['den']} |")
    print(f"| **합계** | {pct(tot['precision'])} | {pct(tot['recall'])} | {pct(tot['false_accept'])} | {pct(tot['unsupported'])} | "
          f"{pct(tot['false_reject'])} | {pct(tot['abstention'])} | {pct(tot['evidence_on_page'])} | {pct(tot['evidence_page_matches_key'])} | {pct(tot['evidence_field_consistent'])} | "
          f"{pct(comp['precision'])} | {pct(comp['recall'])} | {pct(comp['conc_preserved'])} | {pct(hc['recall'])} | {pct(inc)} | {pct(mand)} |")
    return {"fields": tot, "components": comp, "h": hc, "inc": inc, "mand": mand}


def field_breakdown(results):
    from collections import Counter, defaultdict
    by = defaultdict(Counter)
    for r in results:
        for row in (r.get("score") or {}).get("fields", {}).get("rows", []):
            by[row["field"]][row["outcome"]] += 1
    print("| 필드 | " + " | ".join(["tp", "false_accept", "false_reject", "flagged_wrong", "flagged_status", "miss", "unsupported", "unsupported_status", "abstained"]) + " |")
    print("|---|" + "---|" * 9)
    for f, c in by.items():
        print(f"| {f} | " + " | ".join(str(c.get(k, 0)) for k in ["tp", "false_accept", "false_reject", "flagged_wrong", "flagged_status", "miss", "unsupported", "unsupported_status", "abstained"]) + " |")


def failures(results):
    for r in results:
        s = r.get("score") or {}
        bad = [x for x in s.get("fields", {}).get("rows", []) if x["outcome"] in ("false_accept", "miss", "unsupported", "unsupported_status", "flagged_wrong", "false_reject")]
        comp = s.get("components", {})
        print(f"- **{r['doc']}** (결과 {r['outcome']}, 오류: {r['outcome_detail']['error']})")
        for x in bad:
            print(f"  - {x['field']}: {x['outcome']} — 예측 {x['pred_status']} `{(x['pred_value'] or '')[:60]}` / 정답 {x['truth']}")
        if comp and comp.get("unmatched_truth"):
            print(f"  - 성분 누락: {comp['unmatched_truth']}")
        for cr in comp.get("rows", []):
            if cr["matched"] is None:
                print(f"  - 성분 근거 없음/불일치: {cr['pred_name']} {cr['pred_cas']} {cr['pred_conc']}")
            elif not cr["conc_ok"]:
                print(f"  - 함유량 불일치: {cr['pred_name']} `{cr['pred_conc']}`")
        h = s.get("lists", {}).get("h_codes", {})
        if h and (h.get("unsupported") or (h["recall"]["num"] < h["recall"]["den"])):
            print(f"  - H-code: 예측 {h['pred']} / 정답 {h['truth']}")
        iv = r["intervention"]
        for d in iv["detail"]:
            for q in d["questions"]:
                print(f"  - 질문 R{d['round']} {q['qid']} [{q.get('label')}] — {q['reason'][:70]}")
            if not d.get("accepted"):
                print(f"  - 답변 거부: {d.get('error')}")
        for sd in r.get("subdivisions") or []:
            print(f"  - 컨텍스트 분할: {sd}")


if __name__ == "__main__":
    res = []
    for p in sys.argv[1:]:
        res += json.loads(Path(p).read_text(encoding="utf-8"))["results"]
    print("### 문서별 실행\n")
    doc_table(res)
    print("\n### 정확도\n")
    metric_table(res)
    print("\n### 필드별 결과 분포\n")
    field_breakdown(res)
    print("\n### 실패 상세\n")
    failures(res)
