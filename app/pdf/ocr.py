"""OCR adapter. Tesseract is optional; without it, image-only pages are marked
`manual_review_required` — no text is fabricated."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class OcrResult:
    page: int
    status: Literal["ok", "manual_review_required"]
    text: str
    engine: str
    reason: str = ""


class OcrEngine(Protocol):
    name: str

    def available(self) -> bool: ...
    def ocr_page(self, png_bytes: bytes, page: int) -> OcrResult: ...


class NullOcr:
    name = "none"

    def available(self) -> bool:
        return False

    def ocr_page(self, png_bytes: bytes, page: int) -> OcrResult:
        return OcrResult(page=page, status="manual_review_required", text="", engine=self.name,
                         reason="OCR 엔진 없음: 텍스트 레이어가 없는 페이지는 사람이 확인해야 함")


class TesseractOcr:
    """Uses the tesseract CLI if installed (kor+eng). Not bundled."""
    name = "tesseract"

    def available(self) -> bool:
        return shutil.which("tesseract") is not None

    def ocr_page(self, png_bytes: bytes, page: int) -> OcrResult:  # pragma: no cover - needs binary
        import subprocess
        if not self.available():
            return NullOcr().ocr_page(png_bytes, page)
        p = subprocess.run(["tesseract", "stdin", "stdout", "-l", "kor+eng"], input=png_bytes,
                           capture_output=True, timeout=60)
        if p.returncode != 0:
            return OcrResult(page=page, status="manual_review_required", text="", engine=self.name,
                             reason="OCR 실패")
        return OcrResult(page=page, status="ok", text=p.stdout.decode("utf-8", "replace"), engine=self.name,
                         reason="OCR 결과 — 원문 대조 신뢰도 낮음, 사용자 확인 필요")


def get_ocr() -> OcrEngine:
    t = TesseractOcr()
    return t if t.available() else NullOcr()
