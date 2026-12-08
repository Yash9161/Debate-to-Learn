from pathlib import Path

import numpy as np
import pytest

from backend.ai.embedder import EmbeddingUnavailable, SentenceTransformerEmbedder
from backend.ai.metrics import majority_label, precision_recall_f1
from backend.ai.similarity import band, cosine_matrix, top_k
from backend.config import PROJECT_ROOT
from backend.database.db import connect
from backend.services import embedding_service
from backend.tests.conftest import Api, FakeEmbedder, UnavailableEmbedder, make_app, sign_in

SPW = "seed-pass-123"


# ---------------------------------------------------------------- pure functions
@pytest.mark.parametrize("score, expected", [(0.9, "strong"), (0.7, "strong"), (0.69, "partial"), (0.5, "partial"),
                                             (0.35, "weak"), (0.349, "none"), (-0.2, "none")])
def test_band(score, expected):
    assert band(score, 0.7, 0.5, 0.35) == expected


def test_cosine_and_top_k():
    a = np.array([[1, 0], [0, 2]], dtype=np.float32)
    b = np.array([[2, 0], [1, 1], [0, 1]], dtype=np.float32)
    s = cosine_matrix(a, b)
    assert s.shape == (2, 3) and s[0, 0] == pytest.approx(1.0) and s[0, 2] == pytest.approx(0.0)
    assert s[1, 1] == pytest.approx(0.7071, abs=1e-3)
    assert top_k(s, 2) == [[0, 1], [2, 1]]
    assert top_k(s, 10)[0] == [0, 1, 2]
    assert cosine_matrix(a, np.zeros((0, 2), dtype=np.float32)).shape == (2, 0)
    assert top_k(np.zeros((2, 0)), 3) == [[], []]


def test_precision_recall_f1_known_values():
    pairs = [(0.9, True), (0.8, False), (0.6, True), (0.4, True), (0.2, False)]
    m = precision_recall_f1(pairs, 0.5)   # predicted: .9 .8 .6 -> tp=2 fp=1; fn=1 (.4); tn=1
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (2, 1, 1, 1)
    assert m["precision"] == pytest.approx(0.6667, abs=1e-4) and m["recall"] == pytest.approx(0.6667, abs=1e-4)
    assert m["f1"] == pytest.approx(0.6667, abs=1e-4)
    none = precision_recall_f1(pairs, 0.95)
    assert none["precision"] is None and none["recall"] == 0.0 and none["f1"] is None


def test_majority_label():
    assert majority_label(["match", "match", "no_match"]) == "match"
    assert majority_label(["match", "no_match"]) is None
    assert majority_label([]) is None


def test_embedding_cache(conn):
    emb = FakeEmbedder()
    v1 = embedding_service.embed(conn, emb, ["binary trees", "heaps", "binary trees"])
    assert emb.encoded == 2 and v1.shape == (3, 64) and np.allclose(v1[0], v1[2])
    v2 = embedding_service.embed(conn, emb, ["  binary   trees ", "heaps"])
    assert emb.encoded == 2 and np.allclose(v1[0], v2[0])
    other = FakeEmbedder()
    other.name = "another-model"
    embedding_service.embed(conn, other, ["heaps"])
    assert other.encoded == 1  # cache is per model


def test_real_embedder_reports_missing_model(tmp_path):
    emb = SentenceTransformerEmbedder(tmp_path / "no-model", allow_download=False)
    assert emb.status()["state"] == "not_loaded"
    with pytest.raises(EmbeddingUnavailable) as exc:
        emb.load()
    assert "ALLOW_MODEL_DOWNLOAD=0" in exc.value.reason
    st = emb.status()
    assert st["state"] == "unavailable" and "OFFLINE_MODEL" in st["how_to_fix"]


# ---------------------------------------------------------------- API
@pytest.fixture
def env(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    approved = c.execute("SELECT id FROM syllabus_versions WHERE status = 'approved'").fetchone()[0]
    draft = c.execute("SELECT id FROM syllabus_versions WHERE status = 'draft'").fetchone()[0]
    c.close()
    emb = FakeEmbedder()
    app = make_app(db_path, EMBEDDER=emb)
    return {"app": app, "db": db_path, "emb": emb, "approved": approved, "draft": draft,
            "f1": Api(sign_in(app, "sample_faculty1", SPW)), "f2": Api(sign_in(app, "sample_faculty2", SPW)),
            "admin": Api(sign_in(app, "sample_admin", SPW)), "student": Api(sign_in(app, "sample_student1", SPW))}


def run(api, vid):
    return api.post("/api/alignment/run", {"version_id": vid})


def test_run_alignment_on_approved_version(env):
    res = run(env["f1"], env["approved"])
    assert res.status_code == 201, res.get_json()
    body = res.get_json()
    assert len(body["topics"]) == 7 and body["run"]["model_name"] == "fake-bow-64"
    thr = body["run"]["thresholds"]
    for t in body["topics"]:
        mods = t["matches"]["nptel_module"]
        assert 1 <= len(mods) <= 5
        assert [m["cosine"] for m in mods] == sorted((m["cosine"] for m in mods), reverse=True)
        for m in mods:
            assert m["band"] == band(m["cosine"], thr["strong"], thr["partial"], thr["weak"])
        assert len(t["matches"]["nptel_course"]) <= 3
    arrays = next(t for t in body["topics"] if t["text"] == "Arrays and linked lists")
    assert arrays["matches"]["nptel_module"][0]["title"] == "Arrays, lists and linked structures"
    listed = env["f1"].get("/api/alignment/versions").get_json()["items"]
    assert listed[0]["last_run_id"] == body["run_id"]


def test_only_approved_versions(env):
    res = run(env["f2"], env["draft"])
    assert res.status_code == 409 and "approved" in res.get_json()["error"]
    assert run(env["f1"], 9999).status_code == 404
    assert env["f1"].post("/api/alignment/run", {"version_id": "abc"}).status_code == 400


def test_permissions(env):
    assert run(env["student"], env["approved"]).status_code == 403
    assert env["student"].get(f"/api/alignment?version_id={env['approved']}").status_code == 403
    assert run(env["admin"], env["approved"]).status_code == 201
    assert env["admin"].get("/api/system/model-status").get_json()["state"] == "ready"
    assert env["f1"].get("/api/system/model-status").status_code == 403


def test_rerun_uses_embedding_cache(env):
    run(env["f1"], env["approved"])
    first = env["emb"].encoded
    run(env["f1"], env["approved"])
    assert env["emb"].encoded == first


def test_real_syllabus_never_matched_with_sample_nptel(env):
    c = connect(env["db"])
    dept = c.execute("SELECT id FROM departments LIMIT 1").fetchone()[0]
    course = c.execute("INSERT INTO courses (department_id, code, title, credits) VALUES (?, 'REAL1', 'Real', 3)",
                       (dept,)).lastrowid
    v = c.execute("INSERT INTO syllabus_versions (course_id, version_label, source) VALUES (?, 'v1', 'manual')",
                  (course,)).lastrowid
    c.execute("INSERT INTO topics (version_id, text) VALUES (?, 'Binary search trees')", (v,))
    c.execute("UPDATE syllabus_versions SET status = 'approved', approved_at = '2026-01-01T00:00:00Z' WHERE id = ?", (v,))
    c.close()
    res = run(env["admin"], v)
    assert res.status_code == 409 and "sample" in res.get_json()["error"]
    nid = env["admin"].post("/api/nptel/courses", {"title": "Real trees course"}).get_json()["id"]
    env["admin"].post(f"/api/nptel/courses/{nid}/modules", {"week_no": 1, "title": "Search trees"})
    res = run(env["admin"], v)
    assert res.status_code == 201
    matches = res.get_json()["topics"][0]["matches"]
    assert all(not m["is_sample"] for m in matches["nptel_module"] + matches["nptel_course"])
    assert [m["title"] for m in matches["nptel_module"]] == ["Search trees"]


def test_model_unavailable_degrades_gracefully(db_path, seed_mod):
    c = connect(db_path)
    seed_mod.seed(c, SPW)
    vid = c.execute("SELECT id FROM syllabus_versions WHERE status = 'approved'").fetchone()[0]
    c.close()
    app = make_app(db_path, EMBEDDER=UnavailableEmbedder())
    f1 = Api(sign_in(app, "sample_faculty1", SPW))
    res = run(f1, vid)
    assert res.status_code == 503
    assert "unavailable" in res.get_json()["error"] and "OFFLINE_MODEL" in res.get_json()["how_to_fix"]
    assert f1.get(f"/api/alignment?version_id={vid}").status_code == 200
    assert f1.get("/api/syllabus?mine=1").status_code == 200
    admin = Api(sign_in(app, "sample_admin", SPW))
    assert admin.post("/api/system/model/load").status_code == 503


def _first_module_pair(body):
    t = body["topics"][0]
    m = t["matches"]["nptel_module"][0]
    return {"topic_id": t["topic_id"], "target_type": "nptel_module", "target_id": m["target_id"]}


def test_labels(env):
    body = run(env["f1"], env["approved"]).get_json()
    pair = _first_module_pair(body)
    assert env["f1"].put("/api/alignment/labels", {**pair, "label": "match"}).status_code == 200
    assert env["f1"].put("/api/alignment/labels", {**pair, "label": "partial"}).status_code == 200
    assert env["f2"].put("/api/alignment/labels", {**pair, "label": "no_match"}).status_code == 200
    res = env["f1"].get(f"/api/alignment?version_id={env['approved']}").get_json()
    m = next(x for x in res["topics"][0]["matches"]["nptel_module"] if x["target_id"] == pair["target_id"])
    assert m["my_label"] == "partial" and m["label_counts"] == {"partial": 1, "no_match": 1}
    assert env["f1"].delete("/api/alignment/labels", pair).status_code == 200
    assert env["f1"].delete("/api/alignment/labels", pair).status_code == 404
    assert env["admin"].put("/api/alignment/labels", {**pair, "label": "match"}).status_code == 403
    assert env["f1"].put("/api/alignment/labels", {**pair, "label": "maybe"}).status_code == 400
    assert env["f1"].put("/api/alignment/labels", {**pair, "target_id": 99999, "label": "match"}).status_code == 400
    c = connect(env["db"])
    draft_topic = c.execute("SELECT id FROM topics WHERE version_id = ?", (env["draft"],)).fetchone()[0]
    c.close()
    res = env["f1"].put("/api/alignment/labels", {**pair, "topic_id": draft_topic, "label": "match"})
    assert res.status_code == 400 and "approved" in res.get_json()["error"]


def test_thresholds(env):
    items = env["f1"].get("/api/config/thresholds").get_json()["items"]
    assert len(items) == 1 and items[0]["active"] == 1
    assert env["f1"].post("/api/config/thresholds", {"strong": 0.8, "partial": 0.6, "weak": 0.4}).status_code == 403
    assert env["admin"].post("/api/config/thresholds", {"strong": 0.5, "partial": 0.6, "weak": 0.4}).status_code == 400
    assert env["admin"].post("/api/config/thresholds", {"strong": 1.5, "partial": 0.6, "weak": 0.4}).status_code == 400
    res = env["admin"].post("/api/config/thresholds", {"strong": 0.8, "partial": 0.6, "weak": 0.4, "note": "stricter"})
    assert res.status_code == 201
    items = res.get_json()["items"]
    assert [t["active"] for t in items] == [1, 0] and items[0]["calibration"] == "uncalibrated"
    body = run(env["f1"], env["approved"]).get_json()
    assert body["run"]["thresholds"]["strong"] == 0.8


def test_evaluation_requires_minimum_labels(env):
    body = run(env["f1"], env["approved"]).get_json()
    pair = _first_module_pair(body)
    env["f1"].put("/api/alignment/labels", {**pair, "label": "match"})
    res = env["admin"].get("/api/evaluation/alignment").get_json()
    assert res["sufficient"] is False and res["metrics"] is None and res["n_pairs"] == 1 and res["min_pairs"] == 20


def test_evaluation_with_labels(env):
    c = connect(env["db"])
    c.execute("UPDATE config_settings SET value_json = '3' WHERE key = 'evaluation.min_labels_for_metrics'")
    c.close()
    body = run(env["f1"], env["approved"]).get_json()
    labelled = 0
    for t in body["topics"][:4]:
        top = t["matches"]["nptel_module"][0]
        last = t["matches"]["nptel_module"][-1]
        env["f1"].put("/api/alignment/labels", {"topic_id": t["topic_id"], "target_type": "nptel_module",
                                                "target_id": top["target_id"], "label": "match"})
        env["f1"].put("/api/alignment/labels", {"topic_id": t["topic_id"], "target_type": "nptel_module",
                                                "target_id": last["target_id"], "label": "no_match"})
        labelled += 2
    # a tie between two faculty on one extra pair is excluded
    t5 = body["topics"][4]
    tie = {"topic_id": t5["topic_id"], "target_type": "nptel_module", "target_id": t5["matches"]["nptel_module"][0]["target_id"]}
    env["f1"].put("/api/alignment/labels", {**tie, "label": "match"})
    env["f2"].put("/api/alignment/labels", {**tie, "label": "no_match"})

    res = env["f1"].get("/api/evaluation/alignment").get_json()
    assert res["sufficient"] is True and res["excluded_ties"] == 1
    assert res["n_pairs"] == labelled and res["positives"] == 4
    for name in ("strong", "partial", "weak"):
        m = res["metrics"][name]
        assert m["tp"] + m["fp"] + m["fn"] + m["tn"] == labelled
    assert res["threshold"]["calibration"] == "evaluated" and res["threshold"]["eval_n"] == labelled
    assert res["threshold"]["eval_f1"] == res["metrics"]["partial"]["f1"]


# ---------------------------------------------------------------- real model (skipped if not installed)
MODEL_DIR = PROJECT_ROOT / "models" / "all-MiniLM-L6-v2"


@pytest.mark.skipif(not (MODEL_DIR / "modules.json").exists(), reason="all-MiniLM-L6-v2 not installed in models/")
def test_real_model_semantic_ordering():
    emb = SentenceTransformerEmbedder(MODEL_DIR, allow_download=False)
    v = emb.encode(["binary search trees", "insertion and deletion in a binary search tree",
                    "photosynthesis in plants", "BST insertion and deletion"])
    assert v.shape == (4, 384)
    s = cosine_matrix(v[:1], v[1:])[0]
    # Related wording scores clearly higher than an unrelated topic.
    assert s[0] > 0.6 and s[0] > s[1] + 0.3
    # Abbreviations are only weakly understood (observed ~0.30): still ranked above unrelated text.
    assert s[2] > s[1]
