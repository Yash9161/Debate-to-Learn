"""Parsers for official course-catalogue pages (pure functions, no network).

Every parser takes the page text and returns plain dicts. Only fields whose meaning is
stated by the site itself are kept; anything unlabelled is ignored, never guessed. If a
page no longer has the expected structure, FormatChanged is raised so the collector
stops instead of storing wrong data.
"""
from __future__ import annotations

import calendar
import html as html_lib
import json
import re
from datetime import date


class FormatChanged(Exception):
    """The page no longer has the structure the parser was written for."""


def _text(fragment: str) -> str:
    fragment = re.sub(r"<br\s*/?>", "\n", fragment, flags=re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"[ \t\r\f\v ]+", " ", html_lib.unescape(fragment)).replace(" \n", "\n").strip()


# ---------------------------------------------------------------- NPTEL catalogue (nptel.ac.in/courses)
NPTEL_BASE = "https://nptel.ac.in"
NPTEL_ENROL_BASE = "https://onlinecourses.nptel.ac.in/e-learning/preview"
NOC_CODE = re.compile(r"noc\d{2}_[a-z]{2,6}\d{1,4}")


def _astro_decode(v):
    """Astro island props are [type, value] pairs: 0 = plain value / object, 1 = array."""
    if not (isinstance(v, list) and len(v) == 2 and isinstance(v[0], int)):
        return v
    t, x = v
    if t == 0:
        return {k: _astro_decode(w) for k, w in x.items()} if isinstance(x, dict) else x
    if t == 1:
        return [_astro_decode(w) for w in x]
    return x


def parse_nptel_catalogue(page: str) -> list[dict]:
    """All courses listed on nptel.ac.in/courses.

    The list is the page's embedded JSON (script#catalogue-data). Each entry is an array;
    the page's own filter definitions (island props) name the fields used here:
    0 course id, 1 title, 2 instructors, 3 institute id (props.instNames),
    4 discipline id (props.discNames), 6 duration in weeks (props.durations), 7 level.
    The remaining positions are not labelled anywhere and are ignored.
    A course that is new in the coming semester has no course number yet: its id is its run code (e.g. noc27_ae01) and,
    as on the site itself, its link is the run's enrolment page, because nptel.ac.in has no course page for it yet."""
    m = re.search(r'<script type="application/json" id="catalogue-data">(.*?)</script>', page, re.S)
    p = re.search(r'<astro-island[^>]*component-url="/_astro/Catalogue[^"]*"[^>]*props="([^"]*)"', page)
    if not m or not p:
        raise FormatChanged("NPTEL catalogue data or filter definitions not found")
    try:
        rows = json.loads(m.group(1))
        props = {k: _astro_decode(v) for k, v in json.loads(html_lib.unescape(p.group(1))).items()}
    except ValueError as exc:
        raise FormatChanged(f"NPTEL catalogue JSON could not be read: {exc}") from None
    disc, inst = props.get("discNames"), props.get("instNames")
    weeks = {d.get("id") for d in props.get("durations") or []}
    if not isinstance(rows, list) or not isinstance(disc, dict) or not isinstance(inst, dict) or not weeks:
        raise FormatChanged("NPTEL catalogue filter definitions changed")
    out = []
    for r in rows:
        if not (isinstance(r, list) and len(r) >= 8 and isinstance(r[0], str)
                and (r[0].isdigit() or NOC_CODE.fullmatch(r[0])) and isinstance(r[1], str) and r[1].strip()):
            raise FormatChanged(f"unexpected NPTEL catalogue entry: {str(r)[:80]}")
        w = r[6] if isinstance(r[6], int) and r[6] in weeks else None
        out.append({
            "external_id": r[0], "title": r[1].strip(), "instructor": (r[2] or "").strip() or None,
            "institute": inst.get(str(r[3])) if isinstance(r[3], int) else None,
            "discipline": disc.get(str(r[4])) if isinstance(r[4], int) else None,
            "duration_weeks": w, "level": (r[7] or "").strip() or None if isinstance(r[7], str) else None,
            "url": f"{NPTEL_BASE}/courses/{r[0]}" if r[0].isdigit() else f"{NPTEL_ENROL_BASE}/{r[0]}",
        })
    if not out:
        raise FormatChanged("NPTEL catalogue is empty")
    return out


_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}


def nptel_run_dates(label: str) -> tuple[str | None, str | None]:
    """'Jul-Oct 2026' -> ('2026-07-01', '2026-10-31'): month precision, as stated on the page.
    'Nov 2026-Jan 2027' style labels with two years are also read. Unreadable -> (None, None)."""
    m = re.fullmatch(r"\s*([A-Za-z]{3})[a-z]*\s*(\d{4})?\s*[-–]\s*([A-Za-z]{3})[a-z]*\s*(\d{4})\s*", label or "")
    if not m:
        return None, None
    m1, y1, m2, y2 = m.group(1).lower(), m.group(2), m.group(3).lower(), int(m.group(4))
    if m1 not in _MONTHS or m2 not in _MONTHS:
        return None, None
    a, b = _MONTHS[m1], _MONTHS[m2]
    y1 = int(y1) if y1 else (y2 if a <= b else y2 - 1)
    start = date(y1, a, 1)
    end = date(y2, b, calendar.monthrange(y2, b)[1])
    return (start.isoformat(), end.isoformat()) if start <= end else (None, None)


def _parse_day(text: str) -> str | None:
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})", text or "")
    if not m or m.group(2).lower() not in _MONTHS:
        return None
    try:
        return date(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    except ValueError:
        return None


def parse_nptel_course(page: str) -> dict:
    """One nptel.ac.in/courses/<id> page: description, prerequisites (as text), details,
    the current run and the weekly outline."""
    about = re.search(r'<h2 id="about">.*?<div class="prose rich">(.*?)</div>\s*<div class="panel facts"', page, re.S)
    details = dict(re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", page, re.S))
    out: dict = {"description": None, "prerequisites_text": None, "level": None, "language": None,
                 "duration_weeks": None, "run": None, "next_run": None, "modules": [], "not_published": False}
    if not about and not details:
        # NPTEL marks course pages it has not filled in yet; that is a valid page with no data, not a new layout.
        if re.search(r'<h2 id="about">.*?<span class="na"[^>]*>[^<]*not available yet', page, re.S):
            out["not_published"] = True
            return out
        raise FormatChanged("NPTEL course page: neither description nor details found")
    if about:
        body = about.group(1)
        labelled = dict((_text(k).strip(" :").upper(), _text(v).lstrip("  :").strip())
                        for k, v in re.findall(r"<div><span>(?:<br\s*/?>)?\s*([A-Z ]+)</span>(.*?)</div>", body, re.S))
        desc = _text(re.split(r"<div><span>", body, maxsplit=1)[0])
        out["description"] = desc or None
        out["prerequisites_text"] = labelled.get("PREREQUISITES") or None
    d = {_text(k): _text(v) for k, v in details.items()}
    out["level"] = d.get("Level") or None
    out["language"] = d.get("Language") or None
    m = re.match(r"(\d+)\s*weeks?", d.get("Duration", ""))
    out["duration_weeks"] = int(m.group(1)) if m and 1 <= int(m.group(1)) <= 52 else None
    run = re.search(r'<p class="cdl-run">(.*?)</p>', page, re.S)
    if run:
        parts = [x.strip() for x in re.split(r"·", _text(run.group(1))) if x.strip()]
        label = parts[0] if parts else None
        start, end = nptel_run_dates(label or "")
        exam = re.search(r'<span class="lbl">Exam window</span>\s*<b class="num">(.*?)</b>', page, re.S)
        if label:
            out["run"] = {"run_period": label, "start_date": start, "end_date": end,
                          "exam_date": _parse_day(_text(exam.group(1))) if exam else None,
                          "code": parts[1] if len(parts) > 1 else None}
    out["next_run"] = _nptel_next_run(page, out["run"])
    if out["next_run"] and out["run"]:
        out["run"]["exam_date"] = None   # the exam window shown belongs to the upcoming run, not the past one
    for wk in re.finditer(r'<details class="wk"[^>]*>(.*?)</details>', page, re.S):
        block = wk.group(1)
        no = re.search(r'<span class="wn">(\d+)</span>', block)
        title = re.search(r'<span class="wt"><b>(.*?)</b>', block, re.S)
        lectures = [_text(x) for x in re.findall(r'<a class="lec"[^>]*>.*?<span>(.*?)</span>', block, re.S)]
        if no and title and _text(title.group(1)):
            n = int(no.group(1))
            out["modules"].append({"week_no": n if 1 <= n <= 52 else None, "title": _text(title.group(1))[:300],
                                   "topics_text": "; ".join(lectures)[:4000] or None})
    return out


def _nptel_next_run(page: str, current: dict | None) -> dict | None:
    """The upcoming run an NPTEL course page announces in its facts panel: "Enrolment window 14 Dec 2026 - 25 Jan 2027",
    "Exam window 16 Apr 2027" and the enrol link (.../preview/noc27_cs74).

    Only a window that closes after the current run ends is an upcoming run. NPTEL states the month the run opens for
    enrolment, not its exact first lecture day, so the run is stored at month precision (like the current run): it
    starts on the 1st of the month the enrolment window closes in and ends on the exam day. Without an exam day the
    end stays unknown. Returns None when the page announces no upcoming run."""
    win = re.search(r'<span class="lbl">Enrolment window</span>\s*<b class="num">(.*?)</b>', page, re.S)
    if not win:
        return None
    days = re.findall(r"\d{1,2}\s+[A-Za-z]{3}[a-z]*\s+\d{4}", _text(win.group(1)))
    closes = _parse_day(days[-1]) if days else None
    if not closes or (current and current.get("end_date") and closes <= current["end_date"]):
        return None
    exam = re.search(r'<span class="lbl">Exam window</span>\s*<b class="num">(.*?)</b>', page, re.S)
    exam_day = _parse_day(_text(exam.group(1))) if exam else None
    y, m = int(closes[:4]), int(closes[5:7])
    start = date(y, m, 1).isoformat()
    code = re.search(r"/preview/(noc\d{2}_[a-z]{2,6}\d{1,4})\b", page)
    return {"run_period": f"{calendar.month_abbr[m]} {y}", "start_date": start,
            "end_date": exam_day if exam_day and exam_day >= start else None,
            "exam_date": exam_day if exam_day and exam_day >= start else None,
            "code": code.group(1) if code else None, "enrolment_closes": closes}


# ---------------------------------------------------------------- NPTEL introduction video (multimodal evidence)
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


def parse_nptel_intro(page: str) -> dict:
    """The course page's own course video (the first lecture): its YouTube id, its title and the link to
    the lesson page. NPTEL marks it with <button class="cvid" data-yt="..." aria-label="Play lecture: ...">."""
    btn = re.search(r'<button[^>]*class="[^"]*\bcvid\b[^"]*"[^>]*>', page)
    first = re.search(r'<a class="lec" href="(/courses/[^"]+/lesson/\d+)"[^>]*>.*?<span>(.*?)</span>', page, re.S)
    if not btn and not first:
        raise FormatChanged("NPTEL course page: no course video and no lesson links found")
    out = {"youtube_id": None, "title": None, "lesson_url": None}
    if btn:
        tag = btn.group(0)
        yt = re.search(r'data-yt="([^"]+)"', tag)
        if yt and _YT_ID.match(yt.group(1)):
            out["youtube_id"] = yt.group(1)
        label = re.search(r'aria-label="(?:Play lecture:\s*)?([^"]*)"', tag)
        if label and label.group(1).strip() and not label.group(1).lower().startswith("play "):
            out["title"] = html_lib.unescape(label.group(1)).strip()[:300]
    if first:
        out["lesson_url"] = NPTEL_BASE + first.group(1)
        if not out["title"]:
            out["title"] = _text(first.group(2))[:300] or None
    return out


def parse_nptel_lesson_media(page: str) -> dict:
    """A lesson page: the direct MP4 link NPTEL publishes for it, and whether it says a transcript exists."""
    mp4 = re.search(r'href="(https://[^"\s]+\.mp4)"', page)
    srt = re.search(r'srt(?:&quot;|")\s*:\s*\[?\s*0?\s*,?\s*(true|false)', page)
    yt = re.search(r'youtubeId(?:&quot;|")\s*:\s*\[?\s*0?\s*,?\s*(?:&quot;|")([A-Za-z0-9_-]{6,20})', page)
    if not mp4 and not yt:
        raise FormatChanged("NPTEL lesson page: no MP4 link and no video id found")
    return {"mp4_url": html_lib.unescape(mp4.group(1)) if mp4 else None,
            "transcript_available": (srt.group(1) == "true") if srt else None,
            "youtube_id": yt.group(1) if yt else None}


# ---------------------------------------------------------------- MIT OpenCourseWare
OCW_BASE = "https://ocw.mit.edu"


def parse_ocw_sitemap(xml: str) -> list[str]:
    """Course home-page URLs from ocw.mit.edu/sitemap.xml (one sitemap entry per course)."""
    urls = re.findall(r"<loc>(https://ocw\.mit\.edu/courses/[a-z0-9][a-z0-9\-]*/)sitemap\.xml</loc>", xml)
    if "<sitemapindex" not in xml:
        raise FormatChanged("OCW sitemap index not found")
    return sorted(set(urls))


def ocw_external_id(url: str) -> str:
    return "ocw:" + url.rstrip("/").rsplit("/", 1)[-1]


def parse_ocw_course(page: str, url: str) -> dict:
    ld = None
    for m in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            cand = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(cand, dict) and cand.get("name"):
            ld = cand
            break
    if ld is None:
        raise FormatChanged("OCW course page: JSON-LD not found")
    banner = re.search(r'<div id="course-banner".*?<h1>\s*<a[^>]*>(.*?)</a>', page, re.S)
    title = _text(banner.group(1)) if banner else ld["name"].split(" | ")[0].strip()

    def section(label: str) -> str | None:
        m = re.search(r'<h3 class="course-info-section-label[^"]*">\s*%s\s*</h3>\s*<div class="course-info-content[^"]*">(.*?)</div>'
                      % re.escape(label), page, re.S)
        return m.group(1) if m else None
    instructors = section("Instructors")
    names = [_text(x) for x in re.findall(r'class="course-info-instructor[^"]*"[^>]*>(.*?)</a>', instructors or "", re.S)]
    depts = section("Departments")
    dept_names = [_text(x) for x in re.findall(r"<a[^>]*>(.*?)</a>", depts or "", re.S)]
    level = section("Level")
    levels = [_text(x) for x in re.findall(r"<a[^>]*>(.*?)</a>", level or "", re.S)]
    term = section("As Taught In")
    number = re.search(r'<span class="course-number-term-detail">(.*?)</span>', page, re.S)
    desc = (ld.get("description") or "").strip()
    return {
        "external_id": ocw_external_id(url), "title": title or ld["name"], "url": url,
        "instructor": ", ".join(dict.fromkeys(n for n in names if n)) or None,
        "discipline": ", ".join(dict.fromkeys(d for d in dept_names if d)) or None,
        "level": ", ".join(dict.fromkeys(l for l in levels if l)) or None,
        "description": desc or None, "language": ld.get("inLanguage") or None,
        "institute": "MIT", "term": " ".join(_text(term).split()) if term else None,
        "course_number": _text(number.group(1)).split("|")[0].strip() if number else None,
        "licence": ld.get("license"),
    }
