# Real SDS answer key: DRAFT, NOT VERIFIED

Files `R01_draft.json` … `R08_draft.json` are **draft** answer keys for the 8 real manufacturer SDS PDFs listed in
`eval/datasets/real/MANIFEST.md`. Every file has `"status": "draft_unverified_annotator_claude"`.

## How they were made

- An AI assistant (Claude) wrote them on 2026-12-14. No LLM API was called. Text came from `pdfplumber`
  `extract_text()` run per page in the project `.venv` with `python -I`. The assistant then read the extracted text and
  copied values and quotes by hand.
- Each field records `value_as_written`, a 1-based `page`, a verbatim `quote` (≤ 200 chars) taken from the extracted
  text of that page, and a `note`.
- Notes that begin with `annotator interpretation (scope):` (section 10 / section 7 incompatibility scope) are the
  assistant's reading of the text. They are not facts stated by the SDS.
- Some `value_as_written` entries for long PPE or regulation lists are abridged summaries. The note says so when this
  applies. In those cases the quote is the evidence, not the value.
- A field the assistant could not find has `value_as_written: null` and a note starting `not found in extracted text`.
  No value was filled in from chemistry knowledge.
- Programmatic check (scratch script, run 2026-12-14): every non-null quote is a substring of its stated page's
  extracted text after collapsing whitespace (0 failures across 269 quotes), and each PDF's SHA-256 matches MANIFEST.

## Limits: read before use

- Quotes come from the **extracted text layer, not the rendered PDF**. Text from multi-column layouts and table cells
  can be interleaved, so some quotes contain text from adjacent columns (noted per field). R07 also encodes the °
  in °F as private-use character U+F0B0.
- R01: pdfplumber returned text in reading order. The raw text layer (pypdfium2) is out of order, as MANIFEST
  describes. Page numbers are physical pages.
- Field coverage follows the task list (identification, s2, s3, s7, s8, s9 subset, s10, s15). Other sections were
  not annotated.
- **Do not use these files on their own to finalize answer keys.** The user must check each field against the PDF
  (value, page, units, ranges, operators such as `>` / `<`, withheld flags, scope notes). Only after that check should
  the user write final keys to `eval/ground_truth/`, record their hash, and log any later change in
  `eval/ground_truth/CHANGELOG.md`.
- These files contain short excerpts of SDS documents that are `not_permitted` / `unresolved` for redistribution
  (see MANIFEST). Keep them local, the same as the PDFs, unless the user decides otherwise.
