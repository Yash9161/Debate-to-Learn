"""Unit tests for the syllabus text parser and PDF service (no Flask)."""
import pytest

from backend.services import pdf_service
from backend.services.errors import ServiceError
from backend.services.syllabus_extract import (parse_syllabus_text, remove_repeated_lines, roman_to_int,
                                               split_topics, strip_hours)
from backend.tests.conftest import make_pdf

TYPICAL = """Course Code: CS301   Data Structures   Credits: 4
Course Objectives: To understand basic data structures.
UNIT - I  Introduction (8 Hours)
Arrays and linked lists, stacks; queues and their applications.
Time complexity (Big-O, Omega, Theta).
UNIT II: Trees  10 Hrs
• Binary trees
• Binary search trees, AVL trees
• Heaps and priority
  queues
MODULE 3 - Graphs
Graph representation, traversal (BFS, DFS), shortest paths e.g. Dijkstra's algorithm.
Unit 4
Text Books:
1. Some Author, Some Book, Publisher, 2010.
Course Outcomes:
CO1: Choose appropriate linear data structures
for a given problem.
CO2 - Apply tree and graph algorithms.
"""


def test_typical_layout():
    r = parse_syllabus_text(TYPICAL)
    assert [(u["unit_no"], u["unit_title"]) for u in r["units"]] == [(1, "Introduction"), (2, "Trees"), (3, "Graphs"), (4, None)]
    assert r["units"][0]["topics"] == ["Arrays and linked lists", "stacks", "queues and their applications",
                                       "Time complexity (Big-O, Omega, Theta)"]
    assert r["units"][1]["topics"] == ["Binary trees", "Binary search trees", "AVL trees", "Heaps and priority queues"]
    assert "traversal (BFS, DFS)" in r["units"][2]["topics"]
    assert "shortest paths e.g. Dijkstra's algorithm" in r["units"][2]["topics"]
    assert r["outcomes"] == [
        {"code": "CO1", "description": "Choose appropriate linear data structures for a given problem."},
        {"code": "CO2", "description": "Apply tree and graph algorithms."}]
    assert r["warnings"] == ["Unit 4 has no topics; add them manually."]


def test_text_book_section_is_not_topics():
    r = parse_syllabus_text(TYPICAL)
    all_topics = " ".join(t for u in r["units"] for t in u["topics"])
    assert "Publisher" not in all_topics and "Some Author" not in all_topics


def test_no_headings_gives_warning_and_no_units():
    r = parse_syllabus_text("This document has no structure at all, just prose about a course.")
    assert r["units"] == [] and "No 'Unit' or 'Module' headings" in r["warnings"][0]


def test_empty_text():
    r = parse_syllabus_text("")
    assert r["units"] == [] and r["outcomes"] == []


@pytest.mark.parametrize("line, no, title", [
    ("UNIT I", 1, None), ("Unit-IV: Sorting", 4, "Sorting"), ("MODULE 2 - Hashing (6 hrs)", 2, "Hashing"),
    ("Chapter 10. Advanced Topics", 10, "Advanced Topics"), ("unit 3 : Graphs L:8 T:2", 3, "Graphs"),
])
def test_heading_variants(line, no, title):
    r = parse_syllabus_text(line + "\nSome topic here")
    assert r["units"][0]["unit_no"] == no and r["units"][0]["unit_title"] == title


def test_prose_starting_with_part_word_is_not_a_heading():
    r = parse_syllabus_text("UNIT 1\nPartitioning methods, particle filters")
    assert len(r["units"]) == 1 and r["units"][0]["topics"] == ["Partitioning methods", "particle filters"]


def test_duplicate_unit_warning():
    r = parse_syllabus_text("UNIT 1\nA topic\nUNIT 1\nAnother topic")
    assert any("appears 2 times" in w for w in r["warnings"])


def test_duplicate_outcome_warning():
    r = parse_syllabus_text("CO1: First\nCO1: Again")
    assert len(r["outcomes"]) == 1 and any("CO1 appears more than once" in w for w in r["warnings"])


def test_long_topic_warning_and_truncation():
    long = "word " * 150
    r = parse_syllabus_text("UNIT 1\n" + long)
    assert any("very long" in w for w in r["warnings"])
    assert all(len(t) <= 500 for t in r["units"][0]["topics"])


def test_duplicate_topics_in_unit_removed():
    r = parse_syllabus_text("UNIT 1\nStacks, queues, Stacks")
    assert r["units"][0]["topics"] == ["Stacks", "queues"]


@pytest.mark.parametrize("raw, expected", [
    ("Introduction (8 Hours)", "Introduction"), ("Trees 10 Hrs", "Trees"), ("Graphs - 6 periods", "Graphs"),
    ("Teaching Hours: 9", ""), ("Sorting (L: 8, T: 2)", "Sorting"),
])
def test_strip_hours(raw, expected):
    assert strip_hours(raw) == expected


def test_split_topics_keeps_parentheses_and_abbreviations():
    assert split_topics("Alpha, Beta (x, y); Gamma. Delta i.e. Eps, etc.") == ["Alpha", "Beta (x, y)", "Gamma",
                                                                                "Delta i.e. Eps"]


def test_split_drops_numbers_and_tiny_fragments():
    assert split_topics("1, IV, ab, Real topic") == ["Real topic"]


def test_roman():
    assert [roman_to_int(s) for s in ["i", "iv", "IX", "xii", "q"]] == [1, 4, 9, 12, None]


def test_repeated_headers_and_page_numbers_removed():
    pages = [f"ABC Institute of Technology\nUNIT {i}\nTopic {i}\nPage {i} of 3" for i in (1, 2, 3)]
    text = remove_repeated_lines(pages)
    assert "ABC Institute" not in text and "Page" not in text and "Topic 2" in text


# ---------------------------------------------------------------- PDF service
@pytest.mark.parametrize("name, data, needle", [
    (None, b"%PDF-1.4", "Choose a PDF"),
    ("notes.docx", b"%PDF-1.4", ".pdf files"),
    ("empty.pdf", b"", "empty"),
    ("fake.pdf", b"Hello, I am a text file renamed to pdf", "not a PDF"),
    ("late.pdf", b"x" * 2000 + b"%PDF-1.4", "not a PDF"),
])
def test_validate_rejects(name, data, needle):
    with pytest.raises(ServiceError) as exc:
        pdf_service.validate_pdf_upload(name, data)
    assert needle in exc.value.message


def test_validate_accepts_small_prefix():
    pdf_service.validate_pdf_upload("ok.PDF", b"\n\n%PDF-1.7 rest")


def test_extract_text_from_real_pdf():
    data = make_pdf(["UNIT I Basics\nArrays, lists", "UNIT II Trees\nBinary trees"])
    text, pages = pdf_service.extract_text(data, max_pages=10, min_chars=10)
    assert pages == 2 and "Arrays" in text and "Binary trees" in text


@pytest.mark.parametrize("data_fn, needle", [
    (lambda: make_pdf(["", ""]), "scanned"),
    (lambda: make_pdf(["UNIT 1 topic text here"], encrypt=True), "password"),
    (lambda: b"%PDF-1.4\nthis is not really a pdf body", "damaged"),
    (lambda: make_pdf(["page"] * 4), "limit is 3"),
])
def test_extract_text_failures(data_fn, needle):
    with pytest.raises(pdf_service.ExtractionError) as exc:
        pdf_service.extract_text(data_fn(), max_pages=3, min_chars=10)
    assert needle in str(exc.value)


def test_store_and_resolve(tmp_path):
    stored = pdf_service.store_pdf(tmp_path, "../../evil name.pdf", b"%PDF-1.4 x")
    assert stored.relative_path.startswith("syllabi/") and stored.relative_path.endswith(".pdf")
    assert ".." not in stored.original_filename and "/" not in stored.original_filename
    assert pdf_service.resolve_stored(tmp_path, stored.relative_path).read_bytes() == b"%PDF-1.4 x"
    with pytest.raises(ServiceError):
        pdf_service.resolve_stored(tmp_path, "../secret.txt")
    pdf_service.delete_stored(tmp_path, stored.relative_path)
    assert not (tmp_path / stored.relative_path).exists()
