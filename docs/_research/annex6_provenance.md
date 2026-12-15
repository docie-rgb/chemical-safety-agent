# 산업안전보건법 시행규칙 [별표 6] — 출처 및 사용자 제공본 대조

Recorded 2026-12-14. Every fact below comes from commands run in this session. Inferences are marked.

## Official source

| Item | Value |
|---|---|
| Annex | [별표 6] 안전보건표지의 종류와 형태(제38조제1항 관련) |
| Law version | 산업안전보건법 시행규칙 [시행 2026. 12. 8.] [고용노동부령 제490호, 2026. 12. 8., 타법개정], lsiSeq=292611 (shown on law.go.kr `lsInfoP.do?lsiSeq=292611`) |
| Annex record | bylSeq=18679603. The law.go.kr annex list value is `18679603,0006,00,110201,20261208`, so the annex's effective date is 20261208 |
| Viewer URL | https://www.law.go.kr/LSW/lsBylInfoPLinkR.do?bylSeq=18679603&lsiSeq=292611&viewerPopYn=Y |
| PDF URL | https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172344541&bylClsCd=110201 (pdfFlSeq from `lsBylContentsInfoR.do`; HWP flSeq=172344539) |
| Downloaded | 2026-12-14T06:04:59Z (15:04:59 KST) |
| HTTP | 200, `Content-Type: application/pdf`, Content-Disposition filename = the annex title + "(산업안전보건법 시행규칙).pdf" |
| Size | 232,836 bytes. Starts with `%PDF-1.4` |
| Local copy | `sources/official/osh_rule_annex6.pdf` (git-ignored) |
| PDF header text | "■ 산업안전보건법 시행규칙 [별표 6]". No amendment marker in the extracted first lines |

## Comparison with the user-provided copy

Provided copy: `sources/provided/[별표 6] 안전보건표지의 종류와 형태(제38조제1항 관련)(산업안전보건법 시행규칙).pdf`

| Check | Official | Provided | Same? |
|---|---|---|---|
| SHA-256 | 216ae0cbac0603e44ebc9c67fb8ef4aeefe3ef9768da29a01674bd29f9480f48 | same | yes (byte-identical) |
| Size | 232,836 | 232,836 | yes |
| Pages | 2 (A4, 595x841 pt) | 2 | yes |
| Metadata | Creator "Hwp 2020 1.0.0.0", Producer "Hancom PDF 1.3.0.550", Created/Modified D:20261207111519+09'00' | same | yes. The Author field is not empty and is the same in both files. Its value is not recorded here |
| Text per page (pypdfium2) | p1 572 chars, p2 1006 chars | same | yes, both pages |
| Image objects | p1: 32, p2: 10 | same | yes. Raw-pixel SHA-256 of every image matches, in the same order |

Because the files are byte-identical, every other check follows from that. The per-page checks were run anyway and all matched.

Text extraction note: one character in the vertical label "금지표지" comes out as a garbled glyph ("ǥ"). This is a font-mapping artifact of the PDF and appears in both files.

## Image and vector structure (official file)

- All pictograms are embedded **RGB raster images**. pypdfium2 found no vector pictograms.
- Path objects: page 1 has 44 (23 lines, 21 rectangles). Page 2 has 102 (86 lines, 16 rectangles). Every path has 5 or fewer segments, which means table borders and boxes, not pictogram artwork.
- Page 1 pictograms (32): 80–104 px per side for most, one 188x144. Each is drawn about 55–60 pt wide, which is roughly 100 dpi for the 80 px ones.
- Page 2 (10): mostly 80x74–80, two 100x63, one 70x85, and one 102x480 strip (drawn 12x57 pt, probably a vertical label). The largest is **280x280 px**, drawn about 61x57 pt (about 330 dpi).
- Maximum pixel size in the document: 280x280 (page 2). For a pictogram on page 1: 188x144.
- Inference: these rasters are too low-resolution to reproduce at print-label sizes. Reproduced signs would need vector redrawing or a higher-resolution source, checked against this official raster.
