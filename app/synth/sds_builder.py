"""Deterministic synthetic SDS generator (no LLM). Each case is written once as structured data;
the PDF text and the extraction ground truth are both produced from it, so every truth quote is a
line that really exists on the rendered page. All pages carry a FICTIONAL banner."""
from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.docgen.fonts import korean_font
from app.extraction.schema import SdsExtraction, XComponent, XField, XRestriction

BANNER = "가상 시험 문서 - 실제 제품 MSDS 아님 (FICTIONAL TEST DOCUMENT)"
TITLES_KO = {1: "화학제품과 회사에 관한 정보", 2: "유해성·위험성", 3: "구성성분의 명칭 및 함유량", 4: "응급조치 요령",
             5: "폭발·화재 시 대처방법", 6: "누출 사고 시 대처방법", 7: "취급 및 저장방법", 8: "노출방지 및 개인보호구",
             9: "물리화학적 특성", 10: "안정성 및 반응성", 11: "독성에 관한 정보", 12: "환경에 미치는 영향",
             13: "폐기 시 주의사항", 14: "운송에 필요한 정보", 15: "법적 규제현황", 16: "그 밖의 참고사항"}
TITLES_EN = {1: "Identification", 2: "Hazard(s) identification", 3: "Composition/information on ingredients",
             4: "First-aid measures", 5: "Fire-fighting measures", 6: "Accidental release measures",
             7: "Handling and storage", 8: "Exposure controls/personal protection", 9: "Physical and chemical properties",
             10: "Stability and reactivity", 11: "Toxicological information", 12: "Ecological information",
             13: "Disposal considerations", 14: "Transport information", 15: "Regulatory information",
             16: "Other information"}


@dataclass
class _Line:
    text: str
    target: Optional[tuple] = None   # (kind, key) → truth binding


@dataclass
class SdsCase:
    case_id: str
    lang: str = "ko"
    sections: dict[int, list[_Line]] = field(default_factory=dict)
    truth: SdsExtraction = field(default_factory=SdsExtraction)
    input: dict = field(default_factory=dict)
    annotations: dict = field(default_factory=dict)
    _cur: int = 0

    # ---- authoring helpers
    def sec(self, n: int) -> "SdsCase":
        self._cur = n
        self.sections.setdefault(n, [])
        return self

    def text(self, t: str) -> "SdsCase":
        self.sections[self._cur].append(_Line(t))
        return self

    def scalar(self, key: str, label: str, value: str, status: str = "extracted", unit: Optional[str] = None,
               norm_value: Optional[str] = None) -> "SdsCase":
        line = f"{label}: {value}"
        self.sections[self._cur].append(_Line(line, ("scalar", key)))
        setattr(self.truth, key, XField(value=norm_value or value if status == "extracted" else None, unit=unit,
                                        quote=line, status=status))
        return self

    def hcode(self, code: str, phrase: str) -> "SdsCase":
        line = f"{code} {phrase}"
        self.sections[self._cur].append(_Line(line, ("list", "h_codes", len(self.truth.h_codes))))
        self.truth.h_codes.append(XField(value=code, quote=line, status="extracted"))
        return self

    def listline(self, key: str, line: str) -> "SdsCase":
        lst = getattr(self.truth, key)
        self.sections[self._cur].append(_Line(line, ("list", key, len(lst))))
        lst.append(XField(value=line, quote=line, status="extracted"))
        return self

    def component(self, name: str, cas: Optional[str], conc: str, unit: str = "wt%", confidential: bool = False) -> "SdsCase":
        line = f"{name} | {cas or '영업비밀'} | {conc} {unit}"
        idx = len(self.truth.components)
        self.sections[self._cur].append(_Line(line, ("comp", idx)))
        self.truth.components.append(XComponent(
            name=XField(value=None if confidential else name, quote=line, status="confidential" if confidential else "extracted"),
            cas=XField(value=cas, quote=line, status="extracted") if cas else XField(status="confidential", quote=line),
            concentration=XField(value=conc, unit=unit, quote=line, status="extracted"),
            confidential=confidential))
        return self

    def incompatible(self, text: str, scope: Optional[str] = None, scope_quote: Optional[str] = None) -> "SdsCase":
        line = f"피해야 할 물질: {text}" if self.lang == "ko" else f"Incompatible materials: {text}"
        idx = len(self.truth.incompatible_materials)
        self.sections[self._cur].append(_Line(line, ("inc", idx)))
        self.truth.incompatible_materials.append(XRestriction(text=line, section=10, scope=scope, scope_quote=scope_quote))
        self.truth.section10_status = "extracted"
        return self


def render(case: SdsCase, path: Path) -> dict:
    """Write the PDF; fill truth page numbers from where each bound line was drawn."""
    font = korean_font()
    titles = TITLES_KO if case.lang == "ko" else TITLES_EN
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setTitle(f"Synthetic SDS {case.case_id} (FICTIONAL)")
    c.setAuthor("Chemical Safety Agent synthetic generator")
    w, h = A4
    page = 1
    y = h - 60

    def banner():
        c.setFont(font, 8)
        c.setFillGray(0.4)
        c.drawString(40, h - 30, BANNER)
        c.drawString(40, 25, f"{BANNER} | {case.case_id} | p.{page}")
        c.setFillGray(0)

    banner()
    for n in sorted(case.sections):
        lines = [(f"{n}. {titles[n]}", None, 12)] + [(ln.text, ln.target, 10) for ln in case.sections[n]]
        for text, target, size in lines:
            if y < 60:
                c.showPage()
                page += 1
                y = h - 60
                banner()
            c.setFont(font, size)
            c.drawString(50 if size == 12 else 62, y, text)
            y -= 18 if size == 12 else 15
            if target:
                _bind_page(case, target, page)
        y -= 6
    c.showPage()
    c.save()
    return {"pages": page}


def _bind_page(case: SdsCase, target: tuple, page: int) -> None:
    t = case.truth
    if target[0] == "scalar":
        getattr(t, target[1]).page = page
    elif target[0] == "list":
        getattr(t, target[1])[target[2]].page = page
    elif target[0] == "comp":
        comp = t.components[target[1]]
        for f in (comp.name, comp.cas, comp.concentration):
            if f.quote:
                f.page = page
    elif target[0] == "inc":
        t.incompatible_materials[target[1]].page = page


def rasterize(src_pdf: Path, dst_pdf: Path, scale: float = 1.5) -> None:
    """Image-only copy (simulated scan): no text layer."""
    import pypdfium2 as pdfium
    from reportlab.lib.utils import ImageReader
    doc = pdfium.PdfDocument(str(src_pdf))
    c = canvas.Canvas(str(dst_pdf), pagesize=A4)
    w, h = A4
    for i in range(len(doc)):
        img = doc[i].render(scale=scale).to_pil()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        c.drawImage(ImageReader(buf), 0, 0, width=w, height=h)
        c.showPage()
    c.save()


def write_case(case: SdsCase, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf = out_dir / f"{case.case_id}.pdf"
    render(case, pdf)
    truth = out_dir / f"{case.case_id}.truth.json"
    import hashlib
    sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
    truth.write_text(json.dumps({"case_id": case.case_id, "sha256": sha, "fictional": True, "input": case.input,
                                 "annotations": case.annotations, "extraction": json.loads(case.truth.model_dump_json())},
                                ensure_ascii=False, indent=1), encoding="utf-8")
    return pdf, truth
