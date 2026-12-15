"""Korean font for generated PDFs. Fonts are not bundled; the app looks for an installed
Noto Sans KR (SIL OFL) or a path given by CSA_FONT_PATH."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

CANDIDATES = [
    os.environ.get("CSA_FONT_PATH", ""),
    "C:/Windows/Fonts/NotoSansKR-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansKR-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/malgun.ttf",
]


class FontUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def korean_font() -> str:
    for c in CANDIDATES:
        if c and Path(c).exists():
            try:
                pdfmetrics.registerFont(TTFont("KR", c))
                return "KR"
            except Exception:  # pragma: no cover - unsupported font file
                continue
    raise FontUnavailable("한글 글꼴을 찾을 수 없음 — CSA_FONT_PATH에 Noto Sans KR TTF 경로를 지정")
