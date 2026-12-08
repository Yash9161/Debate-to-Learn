"""Turn syllabus text into DRAFT units, topics and course outcomes.

Heuristics only (no AI). Output is a draft that faculty must review and approve
(CLAUDE.md rule 3). Nothing is invented: every topic is a fragment of the text.

Recognised layout:
  * Unit headings: "UNIT I", "Unit-2: Title", "MODULE 3 - Title", "Chapter 4. Title"
  * Topics: the text under a heading, split on commas, semicolons, sentence ends and
    bullets (but not inside parentheses). Hour annotations such as "(8 Hours)" are removed.
  * Course outcomes: lines starting "CO1", "CO 2:", "CO-3." (continuation lines joined).
  * Sections such as Text Books, References, Assessment end the unit content.
"""
from __future__ import annotations

import re
from collections import Counter

UNIT_RE = re.compile(
    r"^\s*(?:unit|module|chapter|part)\s*[-–—:.]?\s*(?P<num>[ivxlcIVXLC]+|\d{1,2})\b\s*[-–—:.)]*\s*(?P<title>.*)$",
    re.IGNORECASE)
CO_RE = re.compile(r"^\s*(?P<code>CO\s*[-.]?\s*\d{1,2})\s*[:.)\-–—]?\s*(?P<text>.*)$", re.IGNORECASE)
STOP_RE = re.compile(
    r"^\s*(?:text\s*books?|reference(?:s|\s*books?)?|suggested\s+readings?|additional\s+readings?|"
    r"course\s+outcomes?|learning\s+outcomes?|assessment|evaluation|e-?resources|web\s*(?:links|resources)|"
    r"mooc|question\s+paper|scheme\s+of\s+(?:examination|evaluation)|course\s+objectives?|"
    r"pre-?requisites?|mapping\s+of|co-?po\s+mapping)\b", re.IGNORECASE)
OUTCOME_HEADER_RE = re.compile(r"^\s*(?:course|learning)\s+outcomes?\b", re.IGNORECASE)
HOURS_RE = re.compile(
    r"\(?\s*\b(?:teaching\s+|contact\s+)?(?:hours?|hrs?)\s*[:\-]\s*\d{1,3}\b\s*\)?"
    r"|\(?\s*(?:teaching\s+hours?\s*[:\-]?\s*)?\b\d{1,3}\s*(?:hours?|hrs?\.?|periods?|lectures?|sessions?)\b\s*\)?"
    r"|\(?\s*\bL\s*[:\-]?\s*\d+\s*(?:,?\s*[TP]\s*[:\-]?\s*\d+)*\s*\)?",
    re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*(?:[•●▪◦‣\-*–]|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+", re.IGNORECASE)
PAGE_NO_RE = re.compile(r"^\s*(?:page\s*)?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?\s*$", re.IGNORECASE)
ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}

MIN_TOPIC_CHARS = 3
LONG_TOPIC_CHARS = 160
MAX_TOPIC_CHARS = 500


def roman_to_int(s: str) -> int | None:
    s = s.lower()
    if not s or any(ch not in ROMAN for ch in s):
        return None
    total = 0
    for i, ch in enumerate(s):
        v = ROMAN[ch]
        total += -v if i + 1 < len(s) and ROMAN[s[i + 1]] > v else v
    return total


def _unit_number(raw: str) -> int | None:
    return int(raw) if raw.isdigit() else roman_to_int(raw)


def strip_hours(text: str) -> str:
    return re.sub(r"\s{2,}", " ", HOURS_RE.sub(" ", text)).strip(" -–—:;,.")


def remove_repeated_lines(pages: list[str]) -> str:
    """Drop page numbers and headers/footers repeated on more than half of the pages."""
    page_lines = [[ln.strip() for ln in p.splitlines()] for p in pages]
    counts: Counter = Counter()
    for lines in page_lines:
        counts.update({ln for ln in lines if ln})
    threshold = len(pages) / 2 if len(pages) >= 3 else None
    out = []
    for lines in page_lines:
        for ln in lines:
            if PAGE_NO_RE.match(ln):
                continue
            if threshold is not None and ln and counts[ln] > threshold:
                continue
            out.append(ln)
    return "\n".join(out)


def split_topics(text: str) -> list[str]:
    """Split on , ; and sentence ends outside parentheses."""
    parts, buf, depth = [], [], 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        boundary = depth == 0 and (ch in ",;" or (ch == "." and (i + 1 == len(text) or text[i + 1] == " ")
                                                 and not re.search(r"\b(?:e\.g|i\.e|etc|vs|viz)$", "".join(buf), re.I)))
        if boundary:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    parts.append("".join(buf))
    cleaned = []
    for p in parts:
        p = re.sub(r"\s+", " ", p).strip(" -–—:•●▪*\t")
        p = re.sub(r"^(?:and|&)\s+", "", p, flags=re.I)
        p = re.sub(r"(?:^|\s+)etc\.?$", "", p, flags=re.I).strip()
        if len(p) >= MIN_TOPIC_CHARS and not re.fullmatch(r"[\divxlcIVXLC.\s]+", p):
            cleaned.append(p)
    return cleaned


def parse_syllabus_text(text: str) -> dict:
    units: list[dict] = []
    outcomes: list[dict] = []
    warnings: list[str] = []
    current: dict | None = None
    segments: list[str] = []      # bullet-separated segments of the current unit
    in_outcomes = False
    current_co: dict | None = None

    def flush_unit():
        nonlocal segments
        if current is not None:
            topics = []
            for seg in segments:
                for t in split_topics(strip_hours(seg)):
                    if t.lower() not in {x.lower() for x in topics}:
                        topics.append(t)
            current["topics"] = topics
        segments = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            current_co = None
            continue

        co = CO_RE.match(line)
        if co and (in_outcomes or co.group("text")):
            code = re.sub(r"[\s.\-]", "", co.group("code")).upper()
            current_co = {"code": code, "description": co.group("text").strip()}
            if code not in {o["code"] for o in outcomes}:
                outcomes.append(current_co)
            else:
                warnings.append(f"Outcome {code} appears more than once; the first one was kept.")
                current_co = None
            continue

        unit = UNIT_RE.match(line)
        if unit and _unit_number(unit.group("num")) is not None:
            flush_unit()
            in_outcomes = False
            current_co = None
            title = strip_hours(unit.group("title")) or None
            current = {"unit_no": _unit_number(unit.group("num")), "unit_title": title, "topics": []}
            units.append(current)
            continue

        if STOP_RE.match(line):
            flush_unit()
            current = None
            current_co = None
            in_outcomes = bool(OUTCOME_HEADER_RE.match(line))
            continue

        if current_co is not None:
            current_co["description"] = (current_co["description"] + " " + line).strip()
            continue

        if current is not None:
            if BULLET_RE.match(line) or not segments:
                segments.append(BULLET_RE.sub("", line))
            else:
                # A line that ends a phrase (punctuation) starts a new segment; otherwise it wraps.
                if re.search(r"[.;:]$", segments[-1]):
                    segments.append(line)
                else:
                    segments[-1] += " " + line
    flush_unit()

    outcomes = [o for o in outcomes if o["description"]]
    if not units:
        warnings.append("No 'Unit' or 'Module' headings were found.")
    seen = Counter(u["unit_no"] for u in units)
    for no, n in seen.items():
        if n > 1:
            warnings.append(f"Unit {no} heading appears {n} times; check for repeated headers.")
    for u in units:
        if not u["topics"]:
            warnings.append(f"Unit {u['unit_no']} has no topics; add them manually.")
        for t in u["topics"]:
            if len(t) > LONG_TOPIC_CHARS:
                warnings.append(f"Unit {u['unit_no']}: a topic is very long ({len(t)} characters); consider splitting it.")
        u["topics"] = [t[:MAX_TOPIC_CHARS] for t in u["topics"]]
    return {"units": units, "outcomes": outcomes, "warnings": warnings}
