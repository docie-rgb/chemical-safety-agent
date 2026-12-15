"""Excel ledgers + PDF review report + sign previews. A file is 'verified' only after the DB
record exists, the file exists, its sha256 matches, and it re-opens with the expected content."""
from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Optional

from openpyxl import Workbook, load_workbook
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.config import ROOT
from app.db.models import GeneratedDocument
from app.llm.base import MODE_LABELS
from app.security.excel_safe import safe_cell

from .fonts import FontUnavailable, korean_font

ASSET_MANIFEST = ROOT / "assets" / "sign_asset_manifest.json"


def _sign_asset(sign_no: int) -> Optional[Path]:
    try:
        m = json.loads(ASSET_MANIFEST.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    for a in m.get("assets", []):
        if a.get("sign_no") == sign_no and a.get("private_file"):
            p = ROOT / a["private_file"]
            if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == a.get("sha256"):
                return p
    return None


def _ledger_product(ctx, path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "화학제품 대장"
    x = ctx.extraction or {}
    reg = ctx.registration or {}
    rows = [("항목", "값", "근거"),
            ("실행 모드", MODE_LABELS.get(ctx.mode, ctx.mode), ""),
            ("거래 유형", reg.get("transaction_type"), ""),
            ("제품 ID", reg.get("product_id"), ""),
            ("제품명", (x.get("product_name") or {}).get("value"), (x.get("product_name") or {}).get("quote")),
            ("공급자", (x.get("supplier") or {}).get("value"), ""),
            ("SDS 개정일", (x.get("revision_date") or {}).get("value"), ""),
            ("SDS sha256", ctx.doc.get("sha256"), ""),
            ("보관 장소", ctx.request.location_id, ""),
            ("수량", f"{ctx.request.per_container} {ctx.request.unit} × {ctx.request.count}", ""),
            ("H코드(GHS)", ", ".join((ctx.classification or {}).get("ghs_h_codes") or []), "SDS 제2항"),
            ]
    for c in (ctx.classification or {}).get("kr_hazmat", []):
        rows.append(("위험물안전관리법 후보", f"{c['label']} [{c['status']}]", "; ".join(c.get("basis", []))[:300]))
    for c in (ctx.classification or {}).get("kr_osh", []):
        rows.append(("안전보건규칙 별표 1 후보", f"{c['label']} [{c['status']}]", "; ".join(c.get("basis", []))[:300]))
    for q in (ctx.quantity or {}).get("dq", []):
        rows.append(("지정수량 배수", f"{q['variant'] or q['item_id']}: {q['multiple'] or '보류'}", q.get("held_reason") or ""))
    rows.append(("혼재 검토", (ctx.compatibility or {}).get("overall"), "no_conflict_detected는 '안전'을 뜻하지 않음"))
    rows.append(("승인 해시", ctx.package_hash, ""))
    for r in rows:
        ws.append([safe_cell(v) for v in r])
    wc = wb.create_sheet("구성성분")
    wc.append(["물질명", "CAS", "함유량", "단위", "영업비밀", "근거 쪽"])
    for c in x.get("components", []):
        wc.append([safe_cell(v) for v in (c["name"].get("value"), c["cas"].get("value"), c["concentration"].get("value"),
                                          c["concentration"].get("unit"), "예" if c.get("confidential") else "",
                                          c["concentration"].get("page"))])
    wb.save(path)


def _verify_xlsx(path: Path, ctx) -> bool:
    wb = load_workbook(path, read_only=True)
    ok = "화학제품 대장" in wb.sheetnames and "구성성분" in wb.sheetnames
    vals = [str(c.value) for row in wb["화학제품 대장"].iter_rows() for c in row if c.value is not None]
    wb.close()
    return ok and (ctx.package_hash or "") in vals


def _report_pdf(ctx, path: Path, font: str) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("화학제품 반입 검토 보고서")
    w, h = A4
    y = h - 50

    def line(t: str, size: int = 9, indent: int = 40) -> None:
        nonlocal y
        if y < 50:
            c.showPage()
            y = h - 50
        c.setFont(font, size)
        c.drawString(indent, y, t[:110])
        y -= size + 5

    line("화학제품 반입 검토 보고서", 14)
    line(f"실행 모드: {MODE_LABELS.get(ctx.mode, ctx.mode)}", 9)
    if ctx.mode in ("mock", "demo"):
        line("※ 이 보고서는 실제 모델 실행 결과가 아님(Mock/Demo). 성능 근거로 쓰지 말 것.", 9)
    line(f"실행 ID {ctx.run_id} / 승인 해시 {ctx.package_hash}", 8)
    x = ctx.extraction or {}
    line(f"제품: {(x.get('product_name') or {}).get('value')}  / 거래 유형: {(ctx.registration or {}).get('transaction_type')}", 10)
    line("1. 분류 후보 (법령 체계별 구분, 자동 확정 아님)", 11)
    cls = ctx.classification or {}
    line(f"GHS(SDS 제2항): {', '.join(cls.get('ghs_h_codes') or [])}", 9, 50)
    for cand in cls.get("kr_hazmat", []):
        line(f"위험물안전관리법: {cand['label']} [{cand['status']}]", 9, 50)
    for cand in cls.get("kr_osh", []):
        line(f"안전보건규칙 별표 1: {cand['label']} [{cand['status']}]", 9, 50)
    for n in cls.get("notes", [])[:6]:
        line(f"- {n}", 8, 60)
    line("2. 수량·지정수량 배수", 11)
    for q in (ctx.quantity or {}).get("dq", []):
        line(f"{q['variant'] or q['item_id']}: 지정수량 {q['dq']} → 배수 {q['multiple'] or '보류(' + str(q.get('held_reason')) + ')'}", 9, 50)
    if (ctx.quantity or {}).get("note"):
        line(ctx.quantity["note"], 8, 50)
    line("3. 보관 혼재 검토", 11)
    comp = ctx.compatibility or {}
    line(f"전체 결과: {comp.get('overall')} (전략 {comp.get('strategy')}) — 충돌 미발견은 '안전함'을 뜻하지 않음", 9, 50)
    for p in comp.get("pairs", []):
        line(f"{p['existing_product']}: {p['result']}", 9, 50)
        for f in p.get("findings", [])[:4]:
            line(f"· {f['result']}: {f['detail'][:90]}", 8, 60)
    for f in comp.get("location_findings", []):
        line(f"· 장소: {f['result']}: {f['detail'][:90]}", 8, 60)
    line("4. 보호구", 11)
    for i in (ctx.ppe or {}).get("items", []):
        if i["status"] != "not_provided":
            line(f"{i['category']}: {i['status']}", 9, 50)
    line("5. 안전보건표지 후보 (설치 목적·장소 확인 필요)", 11)
    for s in ctx.signs or []:
        line(f"{s['sign_no']} {s['official_name']} — {s.get('candidate_type')}" + (" [검토 필요]" if s.get("review_required") else ""), 9, 50)
    for d in ctx.sign_dims or []:
        line(f"표지 {d['sign_no']} 모형 {d['model']}: {d['minimum_mm']} ({d['status']}) — 최종 적합 판정 아님", 8, 60)
    line("6. 근거 검증·문서 내 지시문", 11)
    v = ctx.validation or {}
    line(f"근거 확인 필드 {v.get('verified_fields')} / 불일치 {len(v.get('ambiguous') or [])} / 지시문 의심 {len(ctx.injection)}건(따르지 않음)", 9, 50)
    line("본 보고서는 검토 보조 자료이며 법적 판정을 대신하지 않는다.", 8)
    c.showPage()
    c.save()


def _sign_preview_pdf(ctx, path: Path, font: str) -> int:
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle("안전보건표지 미리보기 (검토 필요)")
    w, h = A4
    n = 0
    dims = {d["sign_no"]: d for d in ctx.sign_dims or []}
    for s in ctx.signs or []:
        n += 1
        c.setFont(font, 16)
        c.drawString(40, h - 50, f"{s['sign_no']} {s['official_name']}")
        c.setFont(font, 10)
        c.setFillColorRGB(0.75, 0, 0)
        c.drawString(40, h - 70, "미리보기 — 검토 필요. 법정 규격 적합 최종 표지 아님.")
        c.setFillColorRGB(0, 0, 0)
        img = _sign_asset(s["sign_no"])
        if img:
            c.drawImage(ImageReader(str(img)), 40, h - 330, width=240, height=240, preserveAspectRatio=True, mask="auto")
            c.drawString(40, h - 345, "그림: 산업안전보건법 시행규칙 별표 6 (law.go.kr 공식 PDF에서 추출, 저해상도)")
        else:
            c.rect(40, h - 330, 240, 240)
            c.drawString(60, h - 210, "그림 파일 없음 — 공식 별표 6 이미지를 사용해야 함")
        d = dims.get(s["sign_no"])
        y = h - 380
        if d:
            c.drawString(40, y, f"기본모형 {d['model']}, L={d['L_m']} m, 최소 치수(mm, 올림): {d['minimum_mm']}")
            for u in d.get("unresolved", [])[:3]:
                y -= 14
                c.drawString(40, y, f"미해결 해석: {u[:90]}")
        if s.get("candidate_type") == "conditional_candidate":
            y -= 14
            c.drawString(40, y, "조건부 후보 — 설치 조건 확인 전 확정하지 않음: " + "; ".join(s.get("requires_conditions", []))[:80])
        c.showPage()
    if n == 0:
        c.setFont(font, 12)
        c.drawString(40, h - 50, "선택된 표지 후보 없음")
        c.showPage()
    c.save()
    return n


def _verify_pdf(path: Path, must: str) -> bool:
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        text = "".join((p.extract_text() or "") for p in pdf.pages)
    return must.replace(" ", "") in text.replace(" ", "")


def generate_all(ctx, d) -> list[dict]:
    out_dir: Path = d.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        font = korean_font()
    except FontUnavailable as e:
        return [{"kind": "all", "status": "failed", "filename": None, "error": f"한글 글꼴 없음: {e}"}]
    specs = [("ledger_product", "xlsx"), ("review_pdf", "pdf"), ("sign_pdf", "pdf")]
    results = []
    for kind, ext in specs:
        doc_id = str(uuid.uuid4())
        filename = f"{kind}_{ctx.run_id[:8]}.{ext}"
        key = f"{ctx.run_id}/{doc_id}.{ext}"
        path = out_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        with d.sm() as s, s.begin():
            existing = s.query(GeneratedDocument).filter_by(run_id=ctx.run_id, kind=kind, status="verified").one_or_none()
            if existing and (out_dir / existing.storage_key).exists():
                results.append({"kind": kind, "status": "verified", "filename": existing.filename, "document_id": existing.id,
                                "storage_key": existing.storage_key, "sha256": existing.sha256})
                continue
            s.add(GeneratedDocument(id=doc_id, workspace_id=ctx.workspace_id, run_id=ctx.run_id, kind=kind,
                                    filename=filename, storage_key=key, status="pending"))
        err = None
        try:
            if kind == "ledger_product":
                _ledger_product(ctx, path)
                ok = _verify_xlsx(path, ctx)
            elif kind == "review_pdf":
                _report_pdf(ctx, path, font)
                ok = _verify_pdf(path, "화학제품 반입 검토 보고서")
            else:
                _sign_preview_pdf(ctx, path, font)
                ok = _verify_pdf(path, "검토 필요") or not ctx.signs
        except Exception as e:  # recorded as failed, never as generated
            ok, err = False, f"{type(e).__name__}: {str(e)[:120]}"
        sha = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        status = "verified" if ok and sha else "failed"
        with d.sm() as s, s.begin():
            g = s.get(GeneratedDocument, doc_id)
            g.sha256, g.size_bytes, g.status = sha, path.stat().st_size if path.exists() else None, status
        results.append({"kind": kind, "status": status, "filename": filename, "document_id": doc_id, "storage_key": key,
                        "sha256": sha, "error": err or (None if ok else "내용 검증 실패")})
    return results


def verify_document(sm, out_dir: Path, document_id: str, workspace_id: str) -> Optional[Path]:
    """Download-time check: DB record verified + file exists + hash matches."""
    with sm() as s:
        g = s.get(GeneratedDocument, document_id)
        if g is None or g.workspace_id != workspace_id or g.status != "verified":
            return None
        p = out_dir / g.storage_key
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != g.sha256:
            return None
        return p
