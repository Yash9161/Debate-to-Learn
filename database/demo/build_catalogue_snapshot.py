"""Collect a snapshot of the real NPTEL and MIT OpenCourseWare catalogue for the demo database.

The demo database (database/demo/build_demo_db.py) must work on a PC that has never run the catalogue collector, so
it loads the course catalogue from database/demo/data/catalogue_snapshot.json. This script makes that file with the
app's own collector code (same parsers, same politeness: robots.txt is obeyed, one request per second per site, no
bot challenge is ever bypassed). Every record keeps its source URL and the time it was read, and stays unverified.

Usage (from the project root; needs internet, takes about 10-15 minutes):
    python database/demo/build_catalogue_snapshot.py
    python database/demo/build_catalogue_snapshot.py --nptel-discipline "Computer Science and Engineering" --ocw-prefix 6-

What is collected:
  * NPTEL: every course of the chosen discipline(s) from https://nptel.ac.in/courses, each with its course page
    (description, prerequisites as text, weekly outline, the past run and the announced upcoming run).
    New courses that have no course page yet are kept from the listing only.
  * MIT OpenCourseWare: the courses whose address starts with the chosen prefix (6- = Electrical Engineering and
    Computer Science) from https://ocw.mit.edu/sitemap.xml, each with its course page. They are self-paced.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database.db import connect, transaction  # noqa: E402
from backend.database.migrate import apply_migrations  # noqa: E402
from backend.services import catalog_parsers as cp  # noqa: E402
from backend.services import catalog_service as cs  # noqa: E402
from backend.utils.http_fetch import FetchError, PoliteFetcher  # noqa: E402

SNAPSHOT = PROJECT_ROOT / "database" / "demo" / "data" / "catalogue_snapshot.json"
COURSE_COLUMNS = ("external_id", "title", "provider", "discipline", "institute", "instructor", "duration_weeks",
                  "level", "language", "prerequisites_text", "description", "url", "self_paced", "collector",
                  "collected_from", "collected_at", "details_collected_at")


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def collect(conn, fetcher: PoliteFetcher, *, disciplines: list[str], ocw_prefixes: list[str],
            include: list[str], log=print) -> list[dict]:
    errors: list[dict] = []
    listing = cp.parse_nptel_catalogue(fetcher.get(cs.SOURCES["nptel"]["list_url"]))
    chosen = [c for c in listing if c["discipline"] in disciplines or c["external_id"] in include]
    log(f"NPTEL: {len(listing)} courses listed, {len(chosen)} chosen")
    with transaction(conn):
        for c in chosen:
            cs.upsert_course(conn, c, source="nptel", now=_now())
    rows = conn.execute("SELECT id, external_id, url FROM nptel_courses WHERE collector = 'nptel.ac.in' "
                        "AND substr(url, 1, ?) = ? ORDER BY id",
                        (len(cs.DETAIL_PAGE_PREFIX["nptel"]), cs.DETAIL_PAGE_PREFIX["nptel"])).fetchall()
    for n, r in enumerate(rows, 1):
        try:
            d = cp.parse_nptel_course(fetcher.get(r["url"]))
        except (FetchError, cp.FormatChanged) as exc:
            errors.append({"url": r["url"], "reason": getattr(exc, "reason", str(exc))})
            continue
        with transaction(conn):
            fields = {k: d[k] for k in ("description", "prerequisites_text", "level", "language", "duration_weeks") if d.get(k)}
            cs.upsert_course(conn, {"external_id": r["external_id"], **fields}, source="nptel", now=_now(), details=True)
            cs.replace_outline(conn, r["id"], d["modules"], d["run"], d.get("next_run"))
        if n % 25 == 0:
            log(f"  NPTEL course pages: {n}/{len(rows)}")

    urls = [u for u in cp.parse_ocw_sitemap(fetcher.get(cs.SOURCES["ocw"]["list_url"]))
            if any(u.startswith(f"{cp.OCW_BASE}/courses/{p}") for p in ocw_prefixes)]
    log(f"MIT OCW: {len(urls)} course pages to read")
    for n, u in enumerate(urls, 1):
        try:
            data = cp.parse_ocw_course(fetcher.get(u), u)
        except (FetchError, cp.FormatChanged) as exc:
            errors.append({"url": u, "reason": getattr(exc, "reason", str(exc))})
            continue
        with transaction(conn):
            cs.upsert_course(conn, data, source="ocw", now=_now(), details=True)
        if n % 25 == 0:
            log(f"  OCW course pages: {n}/{len(urls)}")
    if errors:
        log(f"{len(errors)} page(s) could not be read; they are listed in the snapshot under 'errors'.")
    return errors


def export(conn, errors: list[dict], args) -> dict:
    courses = []
    for c in conn.execute(f"SELECT id, {', '.join(COURSE_COLUMNS)} FROM nptel_courses ORDER BY provider, external_id"):
        d = {k: c[k] for k in COURSE_COLUMNS}
        d["modules"] = [dict(m) for m in conn.execute(
            "SELECT week_no, title, topics_text FROM nptel_modules WHERE course_id = ? ORDER BY COALESCE(week_no, 999), id",
            (c["id"],))]
        d["runs"] = [dict(r) for r in conn.execute(
            "SELECT run_period, start_date, end_date, exam_date FROM nptel_runs WHERE course_id = ? ORDER BY start_date",
            (c["id"],))]
        courses.append(d)
    return {"about": "Real course records read from nptel.ac.in and ocw.mit.edu by DeepLearnEdu's catalogue collector "
                     "(robots.txt obeyed, 1 request/second). Unverified: a person has not checked them. Licences: NPTEL "
                     "CC BY-NC-SA; MIT OpenCourseWare CC BY-NC-SA 4.0.",
            "collected_at": _now(), "nptel_disciplines": args.nptel_discipline, "ocw_prefixes": args.ocw_prefix,
            "counts": {"courses": len(courses), "with_outline": sum(1 for c in courses if c["modules"]),
                       "with_runs": sum(1 for c in courses if c["runs"])},
            "errors": errors, "courses": courses}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--nptel-discipline", action="append", default=None)
    ap.add_argument("--ocw-prefix", action="append", default=None)
    ap.add_argument("--include", action="append", default=[], help="Extra NPTEL course ids to include")
    ap.add_argument("--out", default=str(SNAPSHOT))
    ap.add_argument("--delay", type=float, default=1.0)
    args = ap.parse_args(argv)
    args.nptel_discipline = args.nptel_discipline or ["Computer Science and Engineering"]
    args.ocw_prefix = args.ocw_prefix or ["6-"]
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "snapshot.db"
        apply_migrations(db)
        conn = connect(db)
        try:
            errors = collect(conn, PoliteFetcher(delay=max(1.0, args.delay)), disciplines=args.nptel_discipline,
                             ocw_prefixes=args.ocw_prefix, include=args.include)
            data = export(conn, errors, args)
        finally:
            conn.close()
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}: {data['counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
