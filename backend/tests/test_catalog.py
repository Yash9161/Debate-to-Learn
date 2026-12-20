"""Course-catalogue collector: parsers on synthetic pages that copy the real markup, the
polite fetcher, upsert rules, runs, schedule, API and recommendations. No network is used."""
import html
import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.database.db import connect
from backend.services import catalog_parsers as cp
from backend.services import catalog_runner, catalog_service, nptel_service
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in
from backend.utils.http_fetch import Disallowed, FetchError, PoliteFetcher

SPW = "fixture-pass-123"


# ---------------------------------------------------------------- synthetic pages
def nptel_listing(rows):
    props = {"discNames": [0, {"106": [0, "Computer Science and Engineering"], "111": [0, "Mathematics"]}],
             "instNames": [0, {"4": [0, "IIT Kharagpur"], "5": [0, "IIT Madras"]}],
             "durations": [1, [[0, {"id": [0, w], "name": [0, f"{w} weeks"]}] for w in (4, 8, 12)]]}
    return (f'<html><script type="application/json" id="catalogue-data">{json.dumps(rows)}</script>'
            f'<astro-island uid="x" component-url="/_astro/Catalogue.abc.js" props="{html.escape(json.dumps(props))}"></astro-island></html>')


ROWS = [["106101001", "Data Structures and Algorithms", "Prof. A", 4, 106, 0, 12, "UG", 0, -1, 10, 1],
        ["111101002", "Linear Algebra", "Prof. B", 5, 111, 0, 8, "", 0, -1, 5, 0]]


def nptel_course_page(desc="Stacks, queues and trees for programmers.", prereq="Basic programming", run="Jan-Apr 2027",
                      weeks=(("Stacks and queues", ["Lecture 1: Stacks", "Lecture 2: Queues"]),
                             ("Trees", ["Lecture 3: Binary search trees"]))):
    wk = "".join(
        f'<details class="wk"><summary><span class="wn">{i}</span><span class="wt"><b>{t}</b><small>Week {i}</small></span>'
        f'</summary><div class="lecs">' + "".join(f'<a class="lec" href="/l"><span class="ic"></span><span>{lec}</span>'
                                                   f'<span class="d"></span></a>' for lec in lecs) + "</div></details>"
        for i, (t, lecs) in enumerate(weeks, 1))
    return (f'<section><div class="sec-h"><h2 id="about">About the course</h2></div> <div class="prose rich">{desc}'
            f'<div><span>INTENDED AUDIENCE</span> : CSE</div><div><span><br />PREREQUISITES</span> : {prereq}</div></div>'
            f' <div class="panel facts"> <div> <span class="lbl">Exam window</span> <b class="num">25 Apr 2027</b> </div> </div>'
            f'<p class="cdl-run">{run} · <span class="mono-id">noc27-cs01</span></p>'
            f'<dl><div><dt>Duration</dt><dd>12 weeks</dd></div><div><dt>Level</dt><dd>Undergraduate</dd></div>'
            f'<div><dt>Language</dt><dd>English</dd></div></dl></section>{wk}')


OCW_SITEMAP = ('<?xml version="1.0"?><sitemapindex><sitemap><loc>https://ocw.mit.edu/sitemap-www.xml</loc></sitemap>'
               '<sitemap><loc>https://ocw.mit.edu/courses/6-006-algorithms-spring-2020/sitemap.xml</loc></sitemap>'
               '<sitemap><loc>https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/sitemap.xml</loc></sitemap>'
               '</sitemapindex>')


def ocw_page(title, desc):
    ld = {"@type": "WebPage", "name": f"{title} | EECS | MIT OpenCourseWare", "description": desc, "inLanguage": "en",
          "license": "https://creativecommons.org/licenses/by-nc-sa/4.0/"}
    return (f'<script type="application/ld+json">{json.dumps(ld)}</script>'
            '<h3 class="course-info-section-label panel-course-info-title "> Instructors </h3>'
            '<div class="course-info-content panel-course-info-text"><ul><li><a class="course-info-instructor x" href="/s">Prof. C</a></li></ul></div>'
            '<h3 class="course-info-section-label panel-course-info-title "> Level </h3>'
            '<div class="course-info-content panel-course-info-text"><a href="/s">Undergraduate</a></div>'
            f'<div id="course-banner"><span class="course-number-term-detail">6.006 | Spring 2020</span><h1> <a href="/c">{title}</a></h1></div>')


class FakeWeb:
    """opener(url, ua, timeout) for PoliteFetcher; counts requests."""

    def __init__(self, pages, robots=None):
        self.pages, self.robots, self.calls = pages, robots or {}, []

    def __call__(self, url, ua, timeout):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            host = url.split("/")[2]
            body = self.robots.get(host, "User-agent: *\nAllow: /\n")
            return (404, b"") if body is None else (200, body.encode())
        if url in self.pages:
            p = self.pages[url]
            return (p, b"") if isinstance(p, int) else (200, p.encode())
        return 404, b""


def fetcher(web):
    return PoliteFetcher(delay=0, opener=web, sleep=lambda s: None)


# ---------------------------------------------------------------- parsers
def test_parse_nptel_catalogue_uses_only_named_fields():
    out = cp.parse_nptel_catalogue(nptel_listing(ROWS))
    assert out[0] == {"external_id": "106101001", "title": "Data Structures and Algorithms", "instructor": "Prof. A",
                      "institute": "IIT Kharagpur", "discipline": "Computer Science and Engineering", "duration_weeks": 12,
                      "level": "UG", "url": "https://nptel.ac.in/courses/106101001"}
    assert out[1]["level"] is None and out[1]["duration_weeks"] == 8


def test_new_course_with_only_a_run_code_is_kept_and_links_to_its_enrolment_page():
    rows = ROWS + [["noc27_ae01", "Aeroacoustics", "Prof. D", 4, 106, 0, 12, "UG/PG", 1, -1, -1, 0, "noc27_ae01"]]
    out = cp.parse_nptel_catalogue(nptel_listing(rows))
    assert out[2]["external_id"] == "noc27_ae01"
    assert out[2]["url"] == "https://onlinecourses.nptel.ac.in/e-learning/preview/noc27_ae01"
    with pytest.raises(cp.FormatChanged):            # any other id shape still stops the collector
        cp.parse_nptel_catalogue(nptel_listing(ROWS + [["noc27-ae01; drop", "X", "", 4, 106, 0, 12, "", 0, 0, 0, 0]]))


@pytest.mark.parametrize("page", ["<html>no data</html>",
                                  nptel_listing([["not-a-number", "X", "", 1, 106, 0, 12, "", 0, 0, 0, 0]]),
                                  nptel_listing([])])
def test_parse_nptel_catalogue_refuses_changed_format(page):
    with pytest.raises(cp.FormatChanged):
        cp.parse_nptel_catalogue(page)


def test_parse_nptel_course_page():
    d = cp.parse_nptel_course(nptel_course_page())
    assert d["description"] == "Stacks, queues and trees for programmers."
    assert d["prerequisites_text"] == "Basic programming" and d["level"] == "Undergraduate" and d["language"] == "English"
    assert d["duration_weeks"] == 12
    assert d["run"] == {"run_period": "Jan-Apr 2027", "start_date": "2027-01-01", "end_date": "2027-04-30",
                        "exam_date": "2027-04-25", "code": "noc27-cs01"}
    assert d["modules"] == [{"week_no": 1, "title": "Stacks and queues", "topics_text": "Lecture 1: Stacks; Lecture 2: Queues"},
                            {"week_no": 2, "title": "Trees", "topics_text": "Lecture 3: Binary search trees"}]
    with pytest.raises(cp.FormatChanged):
        cp.parse_nptel_course("<html>login page</html>")


NOT_PUBLISHED = ('<section> <div class="sec-h"><h2 id="about">About the course</h2></div> <p class="sec-note">'
                 '<span class="na" title="Data not available yet">Course description: not available yet</span></p> </section>')


def test_nptel_page_not_filled_in_yet_is_valid_and_empty():
    d = cp.parse_nptel_course(NOT_PUBLISHED)
    assert d["not_published"] is True and d["description"] is None and d["modules"] == [] and d["run"] is None


def test_run_labels_are_read_at_month_precision_and_never_guessed():
    assert cp.nptel_run_dates("Jul-Oct 2026") == ("2026-07-01", "2026-10-31")
    assert cp.nptel_run_dates("Nov-Feb 2027") == ("2026-11-01", "2027-02-28")
    assert cp.nptel_run_dates("Self paced") == (None, None)


UPCOMING = ('<div class="panel facts"> <div><span class="lbl">Course duration</span><b>12 weeks</b></div> <div> '
            '<span class="lbl">Enrolment window</span> <b class="num">14 Dec 2026 – 25 Jan 2027</b> </div> <div> '
            '<span class="lbl">Exam window</span> <b class="num">16 Apr 2027</b> </div> </div>'
            '<p class="cdl-run">Jul-Oct 2026 · <span class="mono-id">noc26-cs133</span></p>'
            '<a class="hbtn" href="https://onlinecourses.nptel.ac.in/e-learning/preview/noc27_cs74">Enroll</a>'
            '<dl><div><dt>Duration</dt><dd>12 weeks</dd></div></dl>')


def test_upcoming_run_is_read_from_the_enrolment_window_and_gets_the_exam_date():
    d = cp.parse_nptel_course(UPCOMING)
    # the past run no longer carries the upcoming run's exam date
    assert d["run"] == {"run_period": "Jul-Oct 2026", "start_date": "2026-07-01", "end_date": "2026-10-31",
                        "exam_date": None, "code": "noc26-cs133"}
    assert d["next_run"] == {"run_period": "Jan 2027", "start_date": "2027-01-01", "end_date": "2027-04-16",
                             "exam_date": "2027-04-16", "code": "noc27_cs74", "enrolment_closes": "2027-01-25"}


def test_no_upcoming_run_without_a_later_enrolment_window():
    assert cp.parse_nptel_course(nptel_course_page())["next_run"] is None          # no enrolment window on the page
    stale = UPCOMING.replace("14 Dec 2026 – 25 Jan 2027", "1 Jun 2026 – 20 Jul 2026")
    d = cp.parse_nptel_course(stale)                                                # window of the current run
    assert d["next_run"] is None and d["run"]["exam_date"] == "2027-04-16"
    no_exam = UPCOMING.replace('<span class="lbl">Exam window</span> <b class="num">16 Apr 2027</b>', "")
    nr = cp.parse_nptel_course(no_exam)["next_run"]
    assert nr["start_date"] == "2027-01-01" and nr["end_date"] is None and nr["exam_date"] is None   # never guessed


def test_parse_ocw():
    urls = cp.parse_ocw_sitemap(OCW_SITEMAP)
    assert urls == ["https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/",
                    "https://ocw.mit.edu/courses/6-006-algorithms-spring-2020/"]
    d = cp.parse_ocw_course(ocw_page("Introduction to Algorithms", "Algorithms and data structures."), urls[1])
    assert d["external_id"] == "ocw:6-006-algorithms-spring-2020" and d["title"] == "Introduction to Algorithms"
    assert d["instructor"] == "Prof. C" and d["level"] == "Undergraduate" and d["course_number"] == "6.006"
    with pytest.raises(cp.FormatChanged):
        cp.parse_ocw_course("<html></html>", urls[0])
    with pytest.raises(cp.FormatChanged):
        cp.parse_ocw_sitemap("<html>not a sitemap</html>")


# ---------------------------------------------------------------- polite fetcher
def test_fetcher_obeys_robots_and_waits():
    web = FakeWeb({"https://a.test/ok": "fine", "https://a.test/private/x": "secret"},
                  robots={"a.test": "User-agent: *\nDisallow: /private/\n"})
    waits = []
    clock = iter(range(0, 1000, 1))
    f = PoliteFetcher(delay=5, opener=web, sleep=waits.append, clock=lambda: float(next(clock)))
    assert f.get("https://a.test/ok") == "fine"
    with pytest.raises(Disallowed):
        f.get("https://a.test/private/x")
    assert "https://a.test/private/x" not in web.calls            # never requested
    assert waits and all(w > 0 for w in waits)                    # paused between requests to the same host
    with pytest.raises(FetchError):
        f.get("http://a.test/ok")                                 # https only


def test_fetcher_missing_robots_allows_but_unreadable_robots_blocks():
    assert fetcher(FakeWeb({"https://b.test/p": "x"}, robots={"b.test": None})).get("https://b.test/p") == "x"
    web = FakeWeb({"https://c.test/robots.txt": 503, "https://c.test/p": "x"})
    web.robots = {}
    web.pages["https://c.test/robots.txt"] = 503

    def opener(url, ua, timeout):
        return (503, b"") if url.endswith("robots.txt") else web(url, ua, timeout)
    with pytest.raises(Disallowed):
        PoliteFetcher(delay=0, opener=opener, sleep=lambda s: None).get("https://c.test/p")


# ---------------------------------------------------------------- collection
NPTEL_PAGES = {"https://nptel.ac.in/courses": nptel_listing(ROWS),
               "https://nptel.ac.in/courses/106101001": nptel_course_page(),
               "https://nptel.ac.in/courses/111101002": 500}
OCW_PAGES = {"https://ocw.mit.edu/sitemap.xml": OCW_SITEMAP,
             "https://ocw.mit.edu/courses/6-006-algorithms-spring-2020/": ocw_page("Introduction to Algorithms",
                                                                                   "Stacks, queues, trees, sorting."),
             "https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/": ocw_page("Linear Algebra", "Matrices.")}


@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    c.close()
    web = FakeWeb({**NPTEL_PAGES, **OCW_PAGES})
    app = make_app(db_path, EMBEDDER=FakeEmbedder(), CATALOG_SYNC=True, CATALOG_FETCHER_FACTORY=lambda: fetcher(web))
    return {"app": app, "web": web, "db": db_path, "admin": Api(sign_in(app, "fx_admin", SPW)),
            "f1": Api(sign_in(app, "fx_faculty1", SPW)), "stu": Api(sign_in(app, "fx_student1", SPW))}


def courses(db, where="collector IS NOT NULL"):
    c = connect(db)
    rows = {r["external_id"]: dict(r) for r in c.execute(f"SELECT * FROM nptel_courses WHERE {where}")}
    c.close()
    return rows


def test_nptel_collection_stores_provenance_outline_and_runs(env):
    r = env["admin"].post("/api/catalog/collect", {"source": "nptel"})
    assert r.status_code == 202, r.get_json()
    run = r.get_json()["status"]["runs"][0]
    assert run["status"] == "partial" and run["courses_added"] == 2 and run["details_fetched"] == 1
    assert run["errors"][0]["reason"] == "HTTP 500"               # reported, retried next time; nothing invented
    rows = courses(env["db"])
    dsa = rows["106101001"]
    assert dsa["provider"] == "NPTEL" and dsa["collector"] == "nptel.ac.in" and dsa["source"] == "import"
    assert dsa["collected_from"] == "https://nptel.ac.in/courses/106101001" and dsa["is_verified"] == 0
    assert dsa["description"].startswith("Stacks") and dsa["prerequisites_text"] == "Basic programming"
    assert dsa["details_collected_at"] and rows["111101002"]["details_collected_at"] is None
    c = connect(env["db"])
    mods = c.execute("SELECT week_no, title FROM nptel_modules WHERE course_id = ? ORDER BY week_no", (dsa["id"],)).fetchall()
    run_row = c.execute("SELECT * FROM nptel_runs WHERE course_id = ?", (dsa["id"],)).fetchone()
    edges = c.execute("SELECT COUNT(*) FROM prerequisite_edges").fetchone()[0]
    c.close()
    assert [tuple(m) for m in mods] == [(1, "Stacks and queues"), (2, "Trees")]
    assert run_row["start_date"] == "2027-01-01" and run_row["exam_date"] == "2027-04-25"
    c = connect(env["db"])
    assert c.execute("SELECT COUNT(*) FROM prerequisite_edges").fetchone()[0] == edges   # prerequisite text never becomes edges
    c.close()
    detail = env["admin"].get(f"/api/nptel/courses/{dsa['id']}").get_json()
    item = detail.get("item", detail)
    assert item["freshness"]["status"] == "collected" and "not checked by a person" in item["freshness"]["label"]


def test_recollection_updates_without_duplicates_and_never_overwrites_manual(env, db_path):
    manual = env["admin"].post("/api/nptel/courses", {"title": "My own title", "external_id": "111101002"}).get_json()["id"]
    env["admin"].post("/api/catalog/collect", {"source": "nptel"})
    env["web"].pages["https://nptel.ac.in/courses/106101001"] = nptel_course_page(
        desc="Updated description.", weeks=(("Stacks and queues", ["Lecture 1: Stacks"]),))
    c = connect(db_path)
    c.execute("UPDATE nptel_courses SET details_collected_at = '2000-01-01T00:00:00Z' WHERE external_id = '106101001'")
    c.close()
    env["admin"].post("/api/catalog/collect", {"source": "nptel"})
    rows = courses(db_path, "1 = 1")
    assert sum(1 for k in rows if k == "106101001") == 1
    assert rows["106101001"]["description"] == "Updated description."
    own = rows["111101002"]
    assert own["id"] == manual and own["title"] == "My own title" and own["collector"] is None   # kept as entered
    assert own["discipline"] == "Mathematics"                                                   # empty field filled
    c = connect(db_path)
    n = c.execute("SELECT COUNT(*) FROM nptel_modules m JOIN nptel_courses x ON x.id = m.course_id "
                  "WHERE x.external_id = '106101001'").fetchone()[0]
    c.close()
    assert n == 1                                                  # removed week dropped from the outline


def test_collection_stores_the_upcoming_run_and_clears_a_misplaced_exam_date(env, db_path):
    env["web"].pages["https://nptel.ac.in/courses/106101001"] = nptel_course_page(run="Jul-Oct 2026").replace(
        '<div class="panel facts">', '<div class="panel facts"> <div> <span class="lbl">Enrolment window</span> '
                                     '<b class="num">14 Dec 2026 – 25 Jan 2027</b> </div>')
    c = connect(db_path)
    env["admin"].post("/api/catalog/collect", {"source": "nptel"})
    runs = {r["run_period"]: dict(r) for r in c.execute(
        "SELECT r.* FROM nptel_runs r JOIN nptel_courses x ON x.id = r.course_id WHERE x.external_id = '106101001'")}
    c.close()
    assert runs["Jul-Oct 2026"]["exam_date"] is None
    assert runs["Jan 2027"]["start_date"] == "2027-01-01" and runs["Jan 2027"]["exam_date"] == "2027-04-25"


def test_ocw_collection_is_self_paced(env, db_path):
    r = env["admin"].post("/api/catalog/collect", {"source": "ocw"}).get_json()["status"]["runs"][0]
    assert r["status"] == "completed" and r["courses_added"] == 2
    row = courses(db_path)["ocw:6-006-algorithms-spring-2020"]
    assert row["provider"] == "MIT OpenCourseWare" and row["self_paced"] == 1 and row["description"].startswith("Stacks")
    assert nptel_service.availability([], self_paced=True)["status"] == "self_paced"
    # second run: nothing new and nothing due -> no course pages fetched again
    before = len(env["web"].calls)
    r2 = env["admin"].post("/api/catalog/collect", {"source": "ocw"}).get_json()["status"]["runs"][0]
    assert r2["details_fetched"] == 0 and env["web"].calls[before:] == ["https://ocw.mit.edu/robots.txt",
                                                                       "https://ocw.mit.edu/sitemap.xml"]


def test_changed_site_format_fails_without_storing(env, db_path):
    env["web"].pages["https://nptel.ac.in/courses"] = "<html>new design</html>"
    r = env["admin"].post("/api/catalog/collect", {"source": "nptel"}).get_json()["status"]["runs"][0]
    assert r["status"] == "failed" and "format not recognised" in r["message"]
    assert courses(db_path) == {}


def test_stop_request_and_single_run_per_source(env, db_path):
    c = connect(db_path)
    run_id = catalog_service.start_run(c, "nptel", trigger="manual", user_id=None)
    with pytest.raises(Exception) as err:
        catalog_service.start_run(c, "nptel", trigger="manual", user_id=None)
    assert getattr(err.value, "code", "") == "already_running"
    assert env["admin"].post(f"/api/catalog/runs/{run_id}/stop").status_code == 200
    out = catalog_service.execute_run(c, run_id, fetcher=fetcher(env["web"]))
    c.close()
    assert out["status"] in ("partial", "completed")
    assert env["admin"].post(f"/api/catalog/runs/{run_id}/stop").status_code == 409   # no longer running


def test_schedule_due_logic(db_path):
    c = connect(db_path)
    now = datetime(2027, 1, 10, tzinfo=timezone.utc)
    ts = lambda d: (now - d).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    assert catalog_service.due_sources(c, now) == ["nptel", "ocw"]          # never collected
    ins = "INSERT INTO catalog_runs (source, trigger, status, finished_at) VALUES (?, 'schedule', ?, ?)"
    c.execute(ins, ("nptel", "completed", ts(timedelta(days=3))))
    c.execute(ins, ("ocw", "failed", ts(timedelta(hours=2))))
    assert catalog_service.due_sources(c, now) == []                          # recent success; failure waits a day
    assert catalog_service.due_sources(c, now + timedelta(days=5)) == ["nptel", "ocw"]
    c.execute(ins, ("ocw", "partial", ts(timedelta(minutes=30))))             # stopped or interrupted: continue soon
    assert catalog_service.due_sources(c, now) == []
    assert catalog_service.due_sources(c, now + timedelta(hours=1)) == ["ocw"]
    c.execute("UPDATE config_settings SET value_json = '0' WHERE key = 'catalog.refresh_days'")
    assert catalog_service.due_sources(c, now + timedelta(days=50)) == []     # 0 = manual only
    c.close()


def test_interrupted_runs_become_partial(db_path):
    c = connect(db_path)
    rid = catalog_service.start_run(c, "nptel", trigger="manual", user_id=None)
    catalog_service.mark_interrupted(c)
    row = c.execute("SELECT status, message FROM catalog_runs WHERE id = ?", (rid,)).fetchone()
    c.close()
    assert row["status"] == "partial" and "continues automatically" in row["message"]


def test_scheduler_check_runs_due_sources(env):
    started = catalog_runner.check_schedule(env["app"])
    assert len(started) == 2
    assert catalog_runner.check_schedule(env["app"]) == []                     # nothing due right after


def test_settings_and_permissions(env):
    s = env["admin"].get("/api/catalog/status").get_json()
    assert [x["key"] for x in s["sources"]] == ["nptel", "ocw"]
    assert {e["name"] for e in s["excluded"]} == {"edX", "Coursera", "Khan Academy", "SWAYAM"}
    body = {"sources_enabled": ["nptel"], "refresh_days": 14, "request_delay_seconds": 2, "details_max_age_days": 30,
            "max_detail_pages_per_run": 100}
    assert env["admin"].post("/api/catalog/settings", body).get_json()["settings"]["sources_enabled"] == ["nptel"]
    assert env["admin"].post("/api/catalog/settings", {**body, "request_delay_seconds": 0.1}).status_code == 400
    assert env["admin"].post("/api/catalog/settings", {**body, "sources_enabled": ["coursera"]}).status_code == 400
    assert env["admin"].post("/api/catalog/collect", {"source": "coursera"}).status_code == 400
    for api in (env["f1"], env["stu"]):
        assert api.get("/api/catalog/status").status_code == 403
        assert api.post("/api/catalog/collect", {"source": "nptel"}).status_code == 403


def test_collected_course_is_recommended_with_provider_and_hidden_ones_are_not(env, db_path):
    """A syllabus is matched against collected courses; the recommendation names the provider."""
    env["admin"].post("/api/catalog/collect", {"source": "nptel"})
    env["admin"].post("/api/catalog/collect", {"source": "ocw"})
    c = connect(db_path)
    course = c.execute("SELECT id FROM courses WHERE code = 'FX201'").fetchone()[0]
    sid = c.execute("SELECT id FROM students WHERE roll_no = 'FX-0001'").fetchone()[0]
    c.close()
    f1 = env["f1"]
    vid = f1.post("/api/syllabus/manual", {"course_id": course, "version_label": "real-1"}).get_json()["id"]
    f1.put(f"/api/syllabus/{vid}/content", {"topics": [{"unit_no": 1, "text": "Stacks and queues"},
                                                       {"unit_no": 2, "text": "Binary search trees"}], "outcomes": []})
    assert f1.post(f"/api/syllabus/{vid}/approve").status_code == 200
    assert f1.post("/api/alignment/run", {"version_id": vid}).status_code == 201
    topics = {t["text"]: t["id"] for t in f1.get(f"/api/syllabus/{vid}").get_json()["item"]["topics"]}
    for text, score in (("Stacks and queues", 2), ("Binary search trees", 3)):
        for n in range(3):
            assert f1.post("/api/evidence", {"student_id": sid, "topic_id": topics[text], "assessment_name": f"Q{n}",
                                             "score": score, "max_score": 10}).status_code == 201
    # Auto match (v2) compares the subject with the collected catalogue and names the provider
    m = f1.post(f"/api/courses/{course}/auto-match", {})
    assert m.status_code == 201, m.get_json()
    titles = {x["external_title"]: x for x in m.get_json()["matches"]}
    assert "Data Structures and Algorithms" in titles, list(titles)
    dsa = titles["Data Structures and Algorithms"]
    assert dsa["provider"] == "NPTEL"
    # the v2 run recommends a collected course to the student with real weak topics
    assert f1.post(f"/api/v2/courses/{course}/run", {"student_ids": [sid]}).status_code == 201
    c = connect(db_path)
    prov = c.execute("SELECT n.provider FROM recommendations_v2 r JOIN nptel_courses n ON n.id = r.nptel_course_id "
                     "WHERE r.student_id = ? AND r.status = 'proposed'", (sid,)).fetchone()
    c.close()
    assert prov is not None and prov[0] in ("NPTEL", "MIT OpenCourseWare")
    # hide it: the next Auto match leaves it out
    assert env["admin"].post(f"/api/catalog/courses/{dsa['nptel_course_id']}/hidden", {"hidden": True}).status_code == 200
    again = f1.post(f"/api/courses/{course}/auto-match", {}).get_json()
    assert "Data Structures and Algorithms" not in {x["external_title"] for x in again["matches"] if x["status"] != "removed"}


def test_course_list_is_light_and_can_be_capped(env):
    env["admin"].post("/api/catalog/collect", {"source": "nptel"})
    full = env["admin"].get("/api/nptel/courses").get_json()
    assert full["total"] == len(full["items"]) >= 3
    assert all("description" not in i and "prerequisites_text" not in i for i in full["items"])
    capped = env["admin"].get("/api/nptel/courses?limit=1").get_json()
    assert len(capped["items"]) == 1 and capped["total"] == full["total"]
    only = env["admin"].get("/api/nptel/courses?provider=NPTEL&status=collected").get_json()["items"]
    assert only and all(i["provider"] == "NPTEL" and i["freshness"]["status"] == "collected" for i in only)
    assert env["admin"].get("/api/nptel/courses?status=bogus").status_code == 400


def test_collection_accepts_pages_nptel_has_not_filled_in(env, db_path):
    env["web"].pages["https://nptel.ac.in/courses/111101002"] = NOT_PUBLISHED
    r = env["admin"].post("/api/catalog/collect", {"source": "nptel"}).get_json()["status"]["runs"][0]
    assert r["status"] == "completed" and r["errors"] == [] and r["details_fetched"] == 2
    row = courses(db_path)["111101002"]
    assert row["details_collected_at"] and row["description"] is None      # read, nothing invented; re-read later


def test_matching_prefers_lessons_over_bare_titles(env, db_path):
    """A course with a weekly outline is matched on its lessons only; a collected course without an outline
    needs its description; a collected bare title is not a target at all; hand-entered courses are unchanged."""
    env["admin"].post("/api/catalog/collect", {"source": "nptel"})     # 106101001 gets an outline, 111101002 does not
    env["admin"].post("/api/catalog/collect", {"source": "ocw"})       # self-paced, with descriptions, no outlines
    manual = env["admin"].post("/api/nptel/courses", {"title": "Hand entered queues course"}).get_json()["id"]
    c = connect(db_path)
    from backend.services import alignment_service
    t = alignment_service._targets(c)
    ids = {r["external_id"] for r in t["nptel_course"]}
    titled = {r["id"] for r in t["nptel_course"]}
    module_courses = {r["external_id"] for r in t["nptel_module"]}
    c.close()
    assert "106101001" in module_courses and "106101001" not in ids          # lessons only, no title target
    assert "111101002" not in ids                                            # collected bare title: not matched
    assert {"ocw:6-006-algorithms-spring-2020", "ocw:18-06-linear-algebra-spring-2010"} <= ids   # title + description
    assert manual in titled                                                  # hand-entered: unchanged
