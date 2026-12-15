"""Section-level subdivision instead of silent truncation (user requirement, 2026-12-14)."""
import pytest

from app.extraction.extract import ContextLimit, chunk_pages, combine_chunks, est_tokens, group_pages
from app.extraction.schema import SdsExtraction, XComponent, XField


def test_no_truncation_without_section_map():
    pages = ["가" * 20000, "B" * 50000]
    out = group_pages("properties", None, pages)
    assert sum(map(len, out.values())) == 70000          # nothing dropped


def test_chunks_cover_all_text_and_fit_budget():
    pages = {1: "\n".join(["가나다라마바사 " * 10] * 80), 2: "short", 3: "\n".join(["Flash point 12 C"] * 400)}
    chunks = chunk_pages(pages, 800)
    assert len(chunks) > 1 and all(est_tokens("".join(c.values())) <= 800 for c in chunks)
    joined = {p: "" for p in pages}
    for c in chunks:
        for p, t in c.items():
            joined[p] += t
    for p, t in pages.items():
        assert joined[p].replace("\n", "") == t.replace("\n", "")


def test_fits_returns_single_chunk_and_none_budget_unlimited():
    pages = {1: "abc", 2: "def"}
    assert chunk_pages(pages, 1000) == [pages] and chunk_pages(pages, None) == [pages]


def test_single_line_over_budget_goes_to_manual_review():
    with pytest.raises(ContextLimit):
        chunk_pages({1: "가" * 5000}, 300)


def test_combine_chunks_keeps_first_scalar_and_unions_components():
    def comp(n, c):
        return XComponent(name=XField(value=n, status="extracted"), cas=XField(value=c, status="extracted"),
                          concentration=XField(value="1~5", status="extracted"))
    a = SdsExtraction(product_name=XField(value="A", status="extracted"), components=[comp("x", "64-17-5")])
    b = SdsExtraction(product_name=XField(value="B", status="extracted"), components=[comp("x", "64-17-5"), comp("y", "67-63-0")])
    m = combine_chunks(a, b, "identity_hazard_composition")
    assert m.product_name.value == "A" and [c.cas.value for c in m.components] == ["64-17-5", "67-63-0"]
