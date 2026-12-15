"""Local import of 산업안전보건법 시행규칙 별표 6 pictograms (official law.go.kr PDF).

Writes raster images and an index to assets/private/annex6/ (git-ignored). Nothing here is
published. Mapping image -> sign number is done by grid position and must be confirmed visually;
the public manifest (assets/sign_asset_manifest.json) records the status of each sign.

Usage:
    .venv/Scripts/python scripts/import_annex6_assets.py "<path to 별표 6 PDF>"
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "private" / "annex6"


def main(pdf_path: str) -> int:
    pdf = pdfium.PdfDocument(pdf_path)
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for pno in range(len(pdf)):
        page = pdf[pno]
        ph = page.get_height()
        for k, obj in enumerate(page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE], max_depth=3)):
            l, b, r, t = obj.get_bounds()
            try:
                bmp = obj.get_bitmap(render=False)
                img = bmp.to_pil()
            except Exception as e:  # pragma: no cover
                index.append({"page": pno + 1, "obj": k, "error": str(e)})
                continue
            name = f"p{pno + 1}_o{k:02d}.png"
            img.save(OUT / name)
            data = (OUT / name).read_bytes()
            index.append({"file": name, "page": pno + 1, "obj": k,
                          "bbox_pt": [round(l, 1), round(ph - t, 1), round(r, 1), round(ph - b, 1)],  # x0, y0(top), x1, y1
                          "px": list(img.size), "sha256": hashlib.sha256(data).hexdigest()})
    index.sort(key=lambda x: (x.get("page", 0), round(x.get("bbox_pt", [0, 0])[1] / 20), x.get("bbox_pt", [0])[0]))
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(index)} images -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
