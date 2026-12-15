import sqlite3

import pytest

from backend.database.db import connect
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "fixture-pass-123"


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, world):
    c = connect(db_path)
    world.build(c, SPW)
    q = lambda sql, *a: c.execute(sql, a).fetchone()[0]  # noqa: E731
    ids = {"v201": q("SELECT id FROM syllabus_versions WHERE status = 'approved'"),
           "s1": q("SELECT id FROM students WHERE roll_no = 'FX-0001'"),
           "s2": q("SELECT id FROM students WHERE roll_no = 'FX-0002'"),
           "s3": q("SELECT id FROM students WHERE roll_no = 'FX-0003'"),
           "placeholder": q("SELECT id FROM minor_degree_rule_sets WHERE name = 'Minor Degree eligibility (placeholder)'"),
           "vtu": q("SELECT id FROM minor_degree_rule_sets WHERE active = 1")}
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {**ids, "db": db_path, "f1": Api(sign_in(app, "fx_faculty1", SPW)), "admin": Api(sign_in(app, "fx_admin", SPW)),
         "stu1": Api(sign_in(app, "fx_student1", SPW)), "stu2": Api(sign_in(app, "fx_student2", SPW))}
    assert e["f1"].post("/api/alignment/run", {"version_id": e["v201"]}).status_code == 201
    return e


# ---------------------------------------------------------------- Minor Degree
def _activate(db_path, set_id):
    c = connect(db_path)
    c.execute("UPDATE minor_degree_rule_sets SET active = 0 WHERE active = 1")
    c.execute("UPDATE minor_degree_rule_sets SET active = 1 WHERE id = ?", (set_id,))
    c.close()


def test_vtu_rules_are_active_by_default(env, db_path):
    sets = env["admin"].get("/api/minor-degree/sets").get_json()["items"]
    vtu = next(s for s in sets if s["active"])
    assert vtu["id"] == env["vtu"] and vtu["status"] == "confirmed" and vtu["name"] == "VTU Minor Degree eligibility (automatic)"
    assert "vtu.ac.in" in vtu["note"] and "Minor" in vtu["source_document"]
    assert {(r["criterion"], r["operator"], r["value"]) for r in vtu["rules"]} == {
        ("current_semester", ">=", "4"), ("cgpa", ">=", "5.0"), ("backlogs", "=", "0")}
    # the fixture students are in semester 3: s1 (CGPA 8.0) fails only the semester rule
    h1 = env["stu1"].get("/api/student/me/minor-degree").get_json()
    assert h1["status"] == "does_not_meet" and h1["provisional"] is False
    by = {r["criterion"]: r["outcome"] for r in h1["rules"]}
    assert by == {"current_semester": "fail", "cgpa": "pass", "backlogs": "pass"}
    c = connect(db_path)
    c.execute("UPDATE students SET current_semester = 5")
    c.close()
    h1 = env["f1"].get(f"/api/students/{env['s1']}/minor-degree").get_json()
    assert h1["status"] == "meets" and "recommended for a Minor Degree" in h1["headline"]
    h3 = env["f1"].get(f"/api/students/{env['s3']}/minor-degree").get_json()   # only an F: no CGPA, one backlog
    assert h3["status"] == "insufficient_data"
    assert {r["criterion"]: r["outcome"] for r in h3["rules"]}["backlogs"] == "fail"
    # the rules are locked (confirmed)
    assert env["admin"].post(f"/api/minor-degree/sets/{env['vtu']}/rules",
                             {"criterion": "cgpa", "operator": ">=", "value": 9}).status_code == 409


def test_vtu_grade_scale_is_available(admin):
    scales = admin.get("/api/grade-scales").get_json()["items"]
    vtu = next(s for s in scales if s["name"].startswith("VTU 10-point"))
    assert vtu["status"] == "confirmed" and "vtu.ac.in" in vtu["source_document"]
    assert {p["grade"]: p["points"] for p in vtu["points"]} == {"O": 10, "A+": 9, "A": 8, "B+": 7, "B": 6, "C": 5, "P": 4, "F": 0}


def test_placeholder_cannot_determine(env, db_path):
    _activate(db_path, env["placeholder"])
    h = env["stu1"].get("/api/student/me/minor-degree").get_json()
    assert h["status"] == "cannot_determine" and "Awaiting institutional confirmation" in h["headline"]
    assert h["rules"] == [] and "advisory" in h["advisory"]


def test_no_active_set(env, db_path):
    c = connect(db_path)
    c.execute("UPDATE minor_degree_rule_sets SET active = 0")
    c.close()
    assert env["f1"].get(f"/api/students/{env['s1']}/minor-degree").get_json()["status"] == "not_configured"


def test_rules_provisional_then_confirmed(env, db_path):
    a, sid = env["admin"], env["placeholder"]
    _activate(db_path, sid)
    assert a.post(f"/api/minor-degree/sets/{sid}/rules", {"criterion": "cgpa", "operator": ">=", "value": 7.5}).status_code == 201
    assert a.post(f"/api/minor-degree/sets/{sid}/rules", {"criterion": "backlogs", "operator": "<=", "value": 0}).status_code == 201
    h1 = a.get(f"/api/students/{env['s1']}/minor-degree").get_json()      # A in FX101 -> CGPA 8.0, no backlogs
    assert h1["status"] == "meets" and h1["provisional"] is True and h1["headline"].startswith("Provisional")
    assert [r["outcome"] for r in h1["rules"]] == ["pass", "pass"] and h1["rules"][0]["actual"] == 8.0
    h2 = a.get(f"/api/students/{env['s2']}/minor-degree").get_json()      # B+ -> 7.0
    assert h2["status"] == "does_not_meet" and h2["rules"][0]["outcome"] == "fail"
    h3 = a.get(f"/api/students/{env['s3']}/minor-degree").get_json()      # only an F -> no CGPA
    assert h3["status"] == "insufficient_data" and h3["rules"][0]["outcome"] == "unknown"

    assert a.post(f"/api/minor-degree/sets/{sid}/confirm", {}).status_code == 400          # no source document
    assert a.post(f"/api/minor-degree/sets/{sid}/confirm", {"source_document": "Regulation 2025, clause 12"}).status_code == 200
    h1 = a.get(f"/api/students/{env['s1']}/minor-degree").get_json()
    assert h1["provisional"] is False and h1["rule_set"]["status"] == "confirmed"
    assert a.post(f"/api/minor-degree/sets/{sid}/rules", {"criterion": "cgpa", "operator": ">=", "value": 9}).status_code == 409
    rule_id = next(s for s in a.get("/api/minor-degree/sets").get_json()["items"] if s["id"] == sid)["rules"][0]["id"]
    assert a.delete(f"/api/minor-degree/rules/{rule_id}").status_code == 409
    c = connect(db_path)
    with pytest.raises(sqlite3.IntegrityError, match="cannot be changed"):
        c.execute("INSERT INTO minor_degree_rules (rule_set_id, criterion, operator, value, description) VALUES (?, 'cgpa', '>=', '1', 'x')", (sid,))
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("UPDATE minor_degree_rule_sets SET status = 'awaiting_confirmation' WHERE id = ?", (sid,))
    c.close()


@pytest.mark.parametrize("body", [
    {"criterion": "iq", "operator": ">=", "value": 1},
    {"criterion": "cgpa", "operator": "~", "value": 1},
    {"criterion": "cgpa", "operator": ">=", "value": -1},
    {"criterion": "backlogs", "operator": "<=", "value": 1.5},
    {"criterion": "current_semester", "operator": ">=", "value": 0},
])
def test_rule_validation(env, body):
    assert env["admin"].post(f"/api/minor-degree/sets/{env['placeholder']}/rules", body).status_code == 400


def test_sets_activate_retire_and_access(env):
    a = env["admin"]
    new = a.post("/api/minor-degree/sets", {"name": "Draft set"}).get_json()["id"]
    assert a.post(f"/api/minor-degree/sets/{env['vtu']}/retire").status_code == 409             # active
    assert a.post(f"/api/minor-degree/sets/{new}/activate").status_code == 200
    assert a.post(f"/api/minor-degree/sets/{env['placeholder']}/retire").status_code == 200
    assert a.post(f"/api/minor-degree/sets/{env['placeholder']}/activate").status_code == 409   # retired
    assert a.post("/api/minor-degree/sets", {"name": ""}).status_code == 400
    assert env["f1"].get("/api/minor-degree/sets").status_code == 200
    assert env["f1"].post("/api/minor-degree/sets", {"name": "x"}).status_code == 403
    assert env["stu1"].get(f"/api/students/{env['s2']}/minor-degree").status_code == 403
    assert env["stu1"].get("/api/minor-degree/sets").status_code == 403


# ---------------------------------------------------------------- migration 020 (Honours -> Minor Degree)
def test_migration_keeps_existing_honours_rules(tmp_path):
    import sqlite3 as _sq
    from backend.database.migrate import apply_migrations, discover
    path = tmp_path / "old.db"
    apply_migrations(path, [m for m in discover() if m.version < "020"])
    later = [m for m in discover() if m.version < "026"]
    c = connect(path)
    sid = c.execute("INSERT INTO honours_rule_sets (name, status, source_document) "
                    "VALUES ('Regulation 2025', 'awaiting_confirmation', 'doc.pdf')").lastrowid
    c.execute("INSERT INTO honours_rules (rule_set_id, criterion, operator, value, description) "
              "VALUES (?, 'cgpa', '>=', '8', 'CGPA at least 8')", (sid,))
    c.commit()
    c.close()
    assert "020_minor_degree" in apply_migrations(path, later)
    c = connect(path)
    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master")}
    assert not {n for n in names if "honours" in n}                       # tables, index and triggers all renamed
    sets = {r["name"]: r["status"] for r in c.execute("SELECT * FROM minor_degree_rule_sets")}
    assert sets == {"Minor Degree eligibility (placeholder)": "awaiting_confirmation",
                    "Regulation 2025": "awaiting_confirmation"}                # people's names kept, placeholder renamed
    rule = c.execute("SELECT * FROM minor_degree_rules WHERE rule_set_id = ?", (sid,)).fetchone()
    assert rule["rule_set_id"] == sid and rule["value"] == "8"
    c.execute("UPDATE minor_degree_rule_sets SET status = 'confirmed' WHERE id = ?", (sid,))
    with pytest.raises(_sq.IntegrityError, match="Minor Degree rule set cannot be changed"):
        c.execute("DELETE FROM minor_degree_rules WHERE id = ?", (rule["id"],))
    with pytest.raises(_sq.IntegrityError, match="FOREIGN KEY"):
        c.execute("INSERT INTO minor_degree_rules (rule_set_id, criterion, operator, value, description) "
                  "VALUES (9999, 'cgpa', '>=', '1', 'x')")
    c.close()


def test_old_honours_urls_are_gone(env):
    assert env["admin"].get("/api/honours/sets").status_code == 404
    assert env["stu1"].get("/api/student/me/honours").status_code == 404


# ---------------------------------------------------------------- migration 026 (VTU rules applied automatically)
def test_migration_026_adds_vtu_rules_and_keeps_existing_data(tmp_path):
    from backend.database.migrate import apply_migrations, discover
    path = tmp_path / "old.db"
    apply_migrations(path, [m for m in discover() if m.version < "026"])
    c = connect(path)
    own = c.execute("INSERT INTO minor_degree_rule_sets (name, status) VALUES ('Our draft', 'awaiting_confirmation')").lastrowid
    c.execute("INSERT INTO minor_degree_rules (rule_set_id, criterion, operator, value, description) "
              "VALUES (?, 'cgpa', '>=', '7', 'x')", (own,))
    scale = c.execute("INSERT INTO grade_scales (name, status, source_document) VALUES ('Own scale', 'awaiting_confirmation', 'doc')").lastrowid
    dept = c.execute("INSERT INTO departments (code, name) VALUES ('D', 'Dept')").lastrowid
    prog = c.execute("INSERT INTO programs (department_id, code, name) VALUES (?, 'P', 'Prog')", (dept,)).lastrowid
    sids = []
    for i, sc in enumerate([scale, None]):
        u = c.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?, 'x', 'student', 'S')", (f"stud{i}",)).lastrowid
        sids.append(c.execute("INSERT INTO students (user_id, program_id, roll_no, grade_scale_id) VALUES (?, ?, ?, ?)",
                              (u, prog, f"R{i}", sc)).lastrowid)
    c.commit()
    c.close()
    assert apply_migrations(path) == ["026_vtu_minor_degree_rules", "027_retire_v1_engine", "028_notifications"]
    c = connect(path)
    sets = {r["name"]: (r["status"], r["active"]) for r in c.execute("SELECT * FROM minor_degree_rule_sets")}
    assert sets == {"Minor Degree eligibility (placeholder)": ("awaiting_confirmation", 0), "Our draft": ("awaiting_confirmation", 0),
                    "VTU Minor Degree eligibility (automatic)": ("confirmed", 1)}
    assert c.execute("SELECT COUNT(*) FROM minor_degree_rules WHERE rule_set_id = ?", (own,)).fetchone()[0] == 1
    vtu_scale = c.execute("SELECT id FROM grade_scales WHERE name LIKE 'VTU 10-point%'").fetchone()[0]
    got = {r["id"]: r["grade_scale_id"] for r in c.execute("SELECT id, grade_scale_id FROM students")}
    assert got == {sids[0]: scale, sids[1]: vtu_scale}            # a student's own scale is never replaced
    assert c.execute("SELECT COUNT(*) FROM grade_points WHERE scale_id = ?", (vtu_scale,)).fetchone()[0] == 8
    c.close()
