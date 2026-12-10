"""The landing page's catalogue summary: public, aggregate only, honest about an empty catalogue."""
from backend.database.db import connect
from backend.tests.conftest import make_app


def _get(db_path):
    return make_app(db_path).test_client().get("/api/public/catalogue")


def test_empty_catalogue_reports_zeros_not_invented_numbers(db_path):
    res = _get(db_path)
    assert res.status_code == 200
    assert res.get_json() == {"courses": 0, "modules": 0, "verified": 0, "last_collected_at": None, "sources": []}


def test_counts_come_from_the_database_and_skip_hidden_courses(db_path):
    c = connect(db_path)
    c.execute("INSERT INTO nptel_courses (title, source, provider, collected_at) VALUES ('A', 'import', 'NPTEL', '2026-12-01')")
    c.execute("INSERT INTO nptel_courses (title, source, provider, collected_at) VALUES ('B', 'import', 'NPTEL', '2026-12-03')")
    c.execute("INSERT INTO nptel_courses (title, source, provider) VALUES ('C', 'manual', 'MIT OpenCourseWare')")
    c.execute("INSERT INTO nptel_courses (title, source, provider, hidden) VALUES ('Hidden', 'import', 'NPTEL', 1)")
    c.execute("INSERT INTO nptel_courses (title, source, is_verified, last_verified_date) VALUES ('V', 'manual', 1, '2026-01-01')")
    cid = c.execute("SELECT id FROM nptel_courses WHERE title = 'A'").fetchone()[0]
    hid = c.execute("SELECT id FROM nptel_courses WHERE title = 'Hidden'").fetchone()[0]
    c.execute("INSERT INTO nptel_modules (course_id, week_no, title) VALUES (?, 1, 'W1')", (cid,))
    c.execute("INSERT INTO nptel_modules (course_id, week_no, title) VALUES (?, 1, 'Hidden week')", (hid,))
    c.commit()
    d = _get(db_path).get_json()
    assert d["courses"] == 4 and d["modules"] == 1 and d["verified"] == 1
    assert d["last_collected_at"] == "2026-12-03"
    assert {s["provider"]: s["courses"] for s in d["sources"]} == {"NPTEL": 3, "MIT OpenCourseWare": 1}


def test_reveals_no_titles_or_people(db_path):
    c = connect(db_path)
    c.execute("INSERT INTO nptel_courses (title, source) VALUES ('Secret course title', 'manual')")
    c.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES ('someone', 'x', 'admin', 'Some One')")
    c.commit()
    text = _get(db_path).get_data(as_text=True)
    assert "Secret course title" not in text and "someone" not in text and "Some One" not in text


def test_only_reading_is_allowed(db_path):
    client = make_app(db_path).test_client()
    assert client.post("/api/public/catalogue").status_code in (401, 403, 405)
