"""Upload validation, document inspection and SDS section identification (deterministic).

The SDS text is untrusted data. This module never executes or follows anything in it; it only
measures it and splits it into the 16 standard sections by header patterns.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pdfplumber
import pypdfium2 as pdfium

from app.config import Limits

SECTION_TITLES: dict[int, list[str]] = {
    1: ["화학제품과 회사", "제품명", "identification", "product and company"],
    2: ["유해성", "위험성", "hazard"],
    3: ["구성성분", "composition", "ingredient"],
    4: ["응급조치", "first aid", "first-aid"],
    5: ["폭발", "화재", "fire"],
    6: ["누출", "accidental release"],
    7: ["취급 및 저장", "취급및저장", "취급", "handling"],
    8: ["노출방지", "개인보호구", "exposure control"],
    9: ["물리화학", "physical and chemical", "physical & chemical"],
    10: ["안정성", "반응성", "stability", "reactivity"],
    11: ["독성", "toxicolog"],
    12: ["환경", "ecolog"],
    13: ["폐기", "disposal"],
    14: ["운송", "transport"],
    15: ["법적 규제", "법적규제", "규제", "regulatory"],
    16: ["그 밖의", "그밖의", "기타", "other information"],
}
_HDR = re.compile(r"^\s*(?:section|SECTION|Section|제)?\s*(\d{1,2})\s*(?:항)?\s*[.:)\-–]?\s*(.{0,60})$")
_DANGEROUS_MARKERS = [b"/JavaScript", b"/JS ", b"/Launch", b"/EmbeddedFile", b"/OpenAction", b"/RichMedia"]


class UploadRejected(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class DocProfile:
    sha256: str
    size_bytes: int
    pages: int
    page_chars: list[int]
    text_layer_ratio: float          # pages with ≥ 50 text chars / pages
    image_only_pages: list[int]
    active_content_markers: list[str]
    hangul_ratio: float
    language: str


@dataclass
class SectionSpan:
    number: int
    header: str
    start_page: int
    end_page: int
    text: str
    pages: dict[int, str] = field(default_factory=dict)  # page -> text of this section on that page


@dataclass
class SectionMap:
    sections: dict[int, SectionSpan]
    missing: list[int]
    out_of_order: bool
    duplicates: list[int]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_upload(data: bytes, limits: Limits) -> int:
    """Return page count or raise UploadRejected. Does not trust the client filename or MIME type."""
    if len(data) == 0:
        raise UploadRejected("empty", "빈 파일")
    if len(data) > limits.max_pdf_bytes:
        raise UploadRejected("too_large", f"파일 크기 {len(data)} B > 한도 {limits.max_pdf_bytes} B")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise UploadRejected("not_pdf", "PDF 형식이 아님")
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        msg = str(e).lower()
        if "password" in msg:
            raise UploadRejected("encrypted", "암호화된 PDF") from e
        raise UploadRejected("unreadable", "PDF를 열 수 없음") from e
    n = len(doc)
    doc.close()
    if n == 0:
        raise UploadRejected("no_pages", "페이지 없음")
    if n > limits.max_pdf_pages:
        raise UploadRejected("too_many_pages", f"{n}쪽 > 한도 {limits.max_pdf_pages}쪽")
    return n


def page_texts(path: Path | str) -> list[str]:
    out = []
    with pdfplumber.open(str(path)) as pdf:
        for pg in pdf.pages:
            out.append(pg.extract_text(x_tolerance=1.5, y_tolerance=3) or "")
    return out


def inspect(path: Path | str, texts: Optional[list[str]] = None) -> DocProfile:
    data = Path(path).read_bytes()
    texts = texts if texts is not None else page_texts(path)
    chars = [len(re.sub(r"\s", "", t)) for t in texts]
    image_only = [i + 1 for i, c in enumerate(chars) if c < 50]
    allt = "".join(texts)
    hangul = len(re.findall(r"[가-힣]", allt))
    letters = len(re.findall(r"[A-Za-z가-힣]", allt)) or 1
    hr = hangul / letters
    return DocProfile(
        sha256=sha256_bytes(data), size_bytes=len(data), pages=len(texts), page_chars=chars,
        text_layer_ratio=(len(texts) - len(image_only)) / max(len(texts), 1), image_only_pages=image_only,
        active_content_markers=[m.decode().strip() for m in _DANGEROUS_MARKERS if m in data],
        hangul_ratio=round(hr, 3), language="ko" if hr > 0.3 else ("en" if allt.strip() else "unknown"),
    )


def _title_matches(n: int, title: str) -> bool:
    t = title.lower()
    return any(k in t for k in SECTION_TITLES.get(n, []))


def identify_sections(texts: list[str]) -> SectionMap:
    """Split page texts into SDS sections by '<n>. <title>' headers whose title matches the number."""
    marks: list[tuple[int, int, int, str]] = []  # (page, line_idx, number, header)
    lines_by_page = [t.splitlines() for t in texts]
    for p, lines in enumerate(lines_by_page, start=1):
        for i, line in enumerate(lines):
            m = _HDR.match(line.strip())
            if not m:
                continue
            n = int(m.group(1))
            if 1 <= n <= 16 and _title_matches(n, m.group(2) or line):
                marks.append((p, i, n, line.strip()))
    seen: dict[int, tuple] = {}
    dups = []
    for mk in marks:
        if mk[2] in seen:
            dups.append(mk[2])
            continue
        seen[mk[2]] = mk
    ordered = sorted(seen.values(), key=lambda x: (x[0], x[1]))
    nums = [x[2] for x in ordered]
    out_of_order = nums != sorted(nums)
    sections: dict[int, SectionSpan] = {}
    for idx, (p, i, n, hdr) in enumerate(ordered):
        end = ordered[idx + 1] if idx + 1 < len(ordered) else (len(texts), None, None, None)
        pages: dict[int, str] = {}
        for pg in range(p, end[0] + 1):
            lines = lines_by_page[pg - 1]
            a = i if pg == p else 0
            b = end[1] if (pg == end[0] and end[1] is not None) else len(lines)
            chunk = "\n".join(lines[a:b]).strip()
            if chunk:
                pages[pg] = chunk
        last_page = max(pages) if pages else p
        sections[n] = SectionSpan(number=n, header=hdr, start_page=p, end_page=last_page,
                                  text="\n".join(pages.values()), pages=pages)
    missing = [n for n in range(1, 17) if n not in sections]
    return SectionMap(sections=sections, missing=missing, out_of_order=out_of_order, duplicates=sorted(set(dups)))


def normalize_ws(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def quote_on_page(quote: str, page_text: str) -> bool:
    """Evidence check: the quote must occur in the page text after whitespace normalisation.
    Also accepts a match with all whitespace removed (PDF text layers often drop or add spaces)."""
    if not quote or not quote.strip():
        return False
    q, t = normalize_ws(quote), normalize_ws(page_text)
    if q in t:
        return True
    return re.sub(r"\s", "", q) in re.sub(r"\s", "", t)
