import pytest

from backend.database.db import connect
from backend.services.curriculum_compare_service import pair_topics
from backend.tests.conftest import Api, FakeEmbedder, make_app, sign_in

SPW = "seed-pass-123"


def t(i, unit, text):
    return {"id": i, "unit_no": unit, "order_no": i, "unit_title": None, "text": text}


# ---------------------------------------------------------------- pure
def test_pair_topics_kinds():
    a = [t(1, 1, "Arrays and linked lists"), t(2, 1, "Stacks and queues"), t(3, 2, "Heaps and priority queues"),
         t(4, 3, "Graph traversal"), t(5, 4, "Hashing")]
    b = [t(11, 1, "arrays  and LINKED lists."), t(12, 2, "Stacks and queues"), t(13, 2, "Heaps and priority queue ADT"),
         t(14, 4, "Dynamic programming")]
    got = {(e["kind"], e["a"]["id"] if e["a"] else None, e["b"]["id"] if e["b"] else None) for e in pair_topics(a, b, 0.6)}
    assert got == {("unchanged", 1, 11), ("moved", 2, 12), ("reworded", 3, 13), ("removed", 4, None),
                   ("removed", 5, None), ("added", None, 14)}


def test_pair_topics_threshold_and_duplicates():
    a = [t(1, 1, "Sorting"), t(2, 1, "Sorting")]
    b = [t(11, 1, "Sorting")]
    kinds = sorted(e["kind"] for e in pair_topics(a, b, 0.6))
    assert kinds == ["removed", "unchanged"]
    # below the ratio, a reworded topic is reported as removed + added
    kinds = sorted(e["kind"] for e in pair_topics([t(1, 1, "Heaps")], [t(2, 1, "Heaps and priority queues")], 0.95))
    assert kinds == ["added", "removed"]


def test_pair_topics_empty():
    assert pair_topics([], [], 0.6) == []
    assert [e["kind"] for e in pair_topics([], [t(1, 1, "X")], 0.6)] == ["added"]


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    v1 = c.execute("SELECT id FROM syllabus_versions WHERE status = 'approved'").fetchone()[0]
    other = c.execute("SELECT id FROM syllabus_versions WHERE course_id <> (SELECT course_id FROM syllabus_versions WHERE id = ?)",
                      (v1,)).fetchone()[0]
    c.close()
    app = make_app(db_path, EMBEDDER=FakeEmbedder())
    e = {"v1": v1, "other": other, "f1": Api(sign_in(app, "sample_faculty1", SPW)),
         "admin": Api(sign_in(app, "sample_admin", SPW)), "stu1": Api(sign_in(app, "sample_student1", SPW))}
    assert e["f1"].post("/api/alignment/run", {"version_id": v1}).status_code == 201
    r = e["f1"].post(f"/api/syllabus/{v1}/revise", {"version_label": "v2"})
    assert r.status_code == 201, r.get_json()
    e["v2"] = r.get_json()["id"]
    d = e["f1"].get(f"/api/syllabus/{e['v2']}").get_json()["item"]
    topics = [{k: x[k] for k in ("unit_no", "unit_title", "text", "outcome_codes")} for x in d["topics"]]
    by = {x["text"]: x for x in topics}
    by["Stacks and queues"]["unit_no"] = 2                                         # moved
    by["Heaps and priority queues"]["text"] = "Heaps and priority queue operations"  # reworded
    topics.remove(by["Hashing and hash tables"])                                   # removed
    topics.append({"unit_no": 5, "unit_title": None, "text": "Dynamic programming basics", "outcome_codes": []})  # added
    outcomes = [{"code": o["code"], "description": o["description"]} for o in d["outcomes"]]
    e["co_changed"] = outcomes[0]["code"] if outcomes else None
    if outcomes:
        outcomes[0]["description"] += " (revised)"
    outcomes.append({"code": "CO9", "description": "Design simple dynamic-programming solutions"})
    r = e["f1"].put(f"/api/syllabus/{e['v2']}/content", {"topics": topics, "outcomes": outcomes})
    assert r.status_code == 200, r.get_json()
    return e


def snapshot(db_path):
    c = connect(db_path)
    tables = ("syllabus_versions", "topics", "learning_outcomes", "topic_outcomes", "alignments", "alignment_runs")
    snap = {tb: c.execute(f"SELECT * FROM {tb} ORDER BY rowid").fetchall() for tb in tables}
    c.close()
    return {k: [tuple(r) for r in v] for k, v in snap.items()}


def test_compare_detects_changes_and_never_writes(env, db_path):
    before = snapshot(db_path)
    r = env["f1"].get(f"/api/curriculum/compare?a={env['v1']}&b={env['v2']}")
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    s = d["summary"]
    assert (s["unchanged"], s["moved"], s["reworded"], s["removed"], s["added"]) == (4, 1, 1, 1, 1)
    assert s["topics_a"] == 7 and s["topics_b"] == 7
    kinds = {x["kind"]: x for x in d["topics"]}
    assert kinds["moved"]["a"]["text"] == "Stacks and queues" and kinds["moved"]["b"]["unit_no"] == 2
    assert kinds["reworded"]["b"]["text"] == "Heaps and priority queue operations" and 0.6 <= kinds["reworded"]["text_ratio"] < 1
    assert kinds["removed"]["a"]["text"] == "Hashing and hash tables"
    oc = {o["code"]: o["kind"] for o in d["outcomes"]}
    assert oc["CO9"] == "added" and (env["co_changed"] is None or oc[env["co_changed"]] == "changed")
    # v2 is a draft that has never been matched: mapping changes are not guessed
    assert d["nptel_courses"] is None and kinds["moved"]["mappings"] is None
    assert kinds["removed"]["mappings"] is not None          # v1 was matched, so its lost mappings are listed
    assert any("draft" in n for n in d["notes"]) and any("not been matched" in n for n in d["notes"])
    assert snapshot(db_path) == before
    # query_only was switched off again: a normal write still works
    assert env["f1"].patch(f"/api/syllabus/{env['v2']}", {"regulation": "R2026"}).status_code == 200


def test_compare_with_both_matched(env):
    assert env["f1"].post(f"/api/syllabus/{env['v2']}/approve").status_code == 200
    # v2 is not sample data, so it is matched only against non-sample NPTEL courses (never the sample ones)
    assert env["admin"].post("/api/nptel/courses", {"title": "Stacks and queues"}).status_code == 201
    assert env["f1"].post("/api/alignment/run", {"version_id": env["v2"]}).status_code == 201
    d = env["admin"].get(f"/api/curriculum/compare?a={env['v1']}&b={env['v2']}").get_json()
    assert d["nptel_courses"] is not None and not any("not been matched" in n for n in d["notes"])
    assert "Stacks and queues" in d["nptel_courses"]["only_b"]
    paired = [x for x in d["topics"] if x["a"] and x["b"]]
    assert paired and all(set(x["mappings"]) == {"added", "removed", "band_changed", "kept"} for x in paired)
    moved = next(x for x in d["topics"] if x["kind"] == "moved")
    assert any(m["title"] == "Stacks and queues" for m in moved["mappings"]["added"])
    # every mapping lost from v1 is listed (v1 used sample NPTEL data, v2 cannot)
    assert all(x["mappings"]["kept"] == 0 for x in paired)


def test_compare_identical_version(env):
    d = env["f1"].get(f"/api/curriculum/compare?a={env['v1']}&b={env['v1']}").get_json()
    s = d["summary"]
    assert s["unchanged"] == s["topics_a"] == 7 and s["moved"] == s["added"] == s["removed"] == s["reworded"] == 0
    assert all(o["kind"] == "unchanged" for o in d["outcomes"])
    assert all(x["mappings"]["added"] == x["mappings"]["removed"] == [] for x in d["topics"])
    assert any("same version" in n for n in d["notes"])


def test_compare_errors_and_permissions(env):
    assert env["f1"].get(f"/api/curriculum/compare?a={env['v1']}&b={env['other']}").status_code == 400
    assert env["f1"].get(f"/api/curriculum/compare?a={env['v1']}&b=999999").status_code == 404
    assert env["f1"].get(f"/api/curriculum/compare?a={env['v1']}").status_code == 400
    assert env["f1"].get("/api/curriculum/compare?a=x&b=1").status_code == 400
    assert env["stu1"].get(f"/api/curriculum/compare?a={env['v1']}&b={env['v2']}").status_code == 403


def test_course_without_versions_has_nothing_to_compare(env, db_path):
    c = connect(db_path)
    cid = c.execute("SELECT id FROM courses WHERE id NOT IN (SELECT course_id FROM syllabus_versions)").fetchone()
    c.close()
    if cid is None:
        pytest.skip("every sample course has a version")
    assert env["f1"].get(f"/api/syllabus?course_id={cid[0]}").get_json()["items"] == []
