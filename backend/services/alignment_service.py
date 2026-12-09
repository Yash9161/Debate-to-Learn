"""Semantic alignment of APPROVED syllabus topics with NPTEL modules and courses,
faculty labels (ground truth), similarity thresholds and P/R/F1 evaluation.

Rules applied here:
  * Only approved syllabus versions are aligned (rule 3).
  * Cosine similarity is evidence, not proof of equivalence (rule 4).
  * Real (non-sample) syllabi are never matched against fictional sample NPTEL data.
  * Thresholds are versioned; evaluation uses faculty labels only, and metrics are
    withheld below the configured minimum number of labelled pairs.
"""
from __future__ import annotations

import sqlite3

from backend.ai.embedder import HOW_TO_FIX, EmbeddingUnavailable
from backend.ai.metrics import majority_label, precision_recall_f1
from backend.ai.similarity import band, cosine_matrix, top_k
from backend.database.db import transaction
from backend.models import rows, settings
from backend.models import syllabus as syllabus_model
from backend.services import embedding_service
from backend.services.audit_service import log_event
from backend.services.errors import ServiceError, not_found
from backend.services.fields import Field, FieldError, clean

TARGET_TYPES = ("nptel_module", "nptel_course")
LABELS = ("match", "partial", "no_match")
EVAL_DEFINITION = ("A labelled pair counts as relevant when the faculty majority label is 'match' or 'partial'. "
                   "A pair is predicted relevant when its cosine similarity is at or above the cut-off. "
                   "Pairs whose labels are tied between faculty are excluded.")


def _unavailable(exc: EmbeddingUnavailable) -> ServiceError:
    return ServiceError("model_unavailable", f"Embedding model unavailable: {exc.reason}", 503,
                        extra={"how_to_fix": HOW_TO_FIX})


def active_thresholds(conn: sqlite3.Connection) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM similarity_thresholds WHERE active = 1").fetchone()
    if row is None:
        raise ServiceError("not_configured", "No active similarity thresholds are configured.", 409)
    return row


# ---------------------------------------------------------------- texts
def module_text(m) -> str:
    return f"{m['title']}. {m['topics_text']}" if m["topics_text"] else m["title"]


def _targets(conn, include_sample: bool) -> dict[str, list[sqlite3.Row]]:
    sample_clause = (" AND c.hidden = 0" if include_sample else " AND c.is_sample = 0 AND c.hidden = 0")
    modules = conn.execute(
        f"""SELECT m.id, m.title, m.topics_text, m.week_no, m.is_sample, c.id AS course_id, c.title AS course_title,
                   c.external_id FROM nptel_modules m JOIN nptel_courses c ON c.id = m.course_id
            WHERE 1 = 1{sample_clause} ORDER BY m.id""").fetchall()
    # Course-level targets only where there is no weekly outline: a bare title ("Queueing Theory") would otherwise
    # compete with, and outscore, the specific lessons of real matches. Collected courses also need their official
    # description; a collected title alone is not matched (it is matched once its outline or description arrives).
    courses = conn.execute(
        f"""SELECT c.id, c.title, c.description, c.discipline, c.is_sample, c.external_id FROM nptel_courses c
            WHERE NOT EXISTS (SELECT 1 FROM nptel_modules m WHERE m.course_id = c.id)
              AND (c.collector IS NULL OR length(trim(COALESCE(c.description, ''))) > 0){sample_clause}
            ORDER BY c.id""").fetchall()
    return {"nptel_module": modules, "nptel_course": courses}


def _target_text(target_type: str, row) -> str:
    if target_type == "nptel_module":
        return module_text(row)
    # Course-level target: the title, plus the official description when one was collected.
    desc = (row["description"] or "").strip() if "description" in row.keys() else ""
    return f"{row['title']}. {desc[:600]}" if desc else row["title"]


# ---------------------------------------------------------------- run
def run_alignment(conn, embedder, version_id: int, *, user_id: int) -> int:
    v = syllabus_model.get_version(conn, version_id)
    if v is None:
        raise not_found("Syllabus version")
    if v["status"] != "approved":
        raise ServiceError("not_approved", "Only approved syllabus versions can be matched. Review and approve it first.", 409)
    topics = syllabus_model.topics(conn, version_id)
    if not topics:
        raise ServiceError("no_topics", "This syllabus version has no topics.", 409)
    targets = _targets(conn, include_sample=bool(v["is_sample"]))
    if not targets["nptel_module"] and not targets["nptel_course"]:
        raise ServiceError("no_nptel_data",
                           "No NPTEL courses are available to match against. Real syllabi are never matched with "
                           "sample NPTEL data; enter or import real NPTEL courses first.", 409)
    thr = active_thresholds(conn)
    k = int(settings.get(conn, "alignment.top_k_per_topic"))

    try:
        topic_vecs = embedding_service.embed(conn, embedder, [t["text"] for t in topics])
        target_vecs = {tt: embedding_service.embed(conn, embedder, [_target_text(tt, r) for r in rs]) if rs else None
                       for tt, rs in targets.items()}
    except EmbeddingUnavailable as exc:
        raise _unavailable(exc) from None

    with transaction(conn):
        run_id = rows.insert(conn, "alignment_runs", {"version_id": version_id, "threshold_id": thr["id"],
                                                      "model_name": embedder.name, "status": "completed",
                                                      "created_by": user_id})
        stored = 0
        for tt, rs in targets.items():
            if not rs:
                continue
            scores = cosine_matrix(topic_vecs, target_vecs[tt])
            for ti, best in enumerate(top_k(scores, k)):
                for j in best:
                    s = float(scores[ti, j])
                    conn.execute("INSERT INTO alignments (run_id, topic_id, target_type, target_id, cosine, band) "
                                 "VALUES (?, ?, ?, ?, ?, ?)",
                                 (run_id, topics[ti]["id"], tt, rs[j]["id"], round(s, 6),
                                  band(s, thr["strong"], thr["partial"], thr["weak"])))
                    stored += 1
        log_event(conn, "alignment_run", user_id=user_id, entity_type="syllabus_version", entity_id=version_id,
                  details={"run_id": run_id, "topics": len(topics), "pairs_stored": stored,
                           "threshold_id": thr["id"], "model": embedder.name,
                           "sample_nptel_included": bool(v["is_sample"])})
    return run_id


# ---------------------------------------------------------------- results
def approved_versions(conn) -> list[dict]:
    out = []
    for r in conn.execute(
            """SELECT v.id, v.version_label, v.is_sample, v.approved_at, c.code AS course_code, c.title AS course_title,
                      (SELECT COUNT(*) FROM topics t WHERE t.version_id = v.id) AS topic_count,
                      (SELECT MAX(id) FROM alignment_runs a WHERE a.version_id = v.id) AS last_run_id,
                      (SELECT MAX(created_at) FROM alignment_runs a WHERE a.version_id = v.id) AS last_run_at
               FROM syllabus_versions v JOIN courses c ON c.id = v.course_id
               WHERE v.status = 'approved' ORDER BY c.code, v.version_label"""):
        out.append(dict(r))
    return out


def results(conn, version_id: int, user_id: int) -> dict:
    v = syllabus_model.get_version(conn, version_id)
    if v is None:
        raise not_found("Syllabus version")
    run = conn.execute(
        """SELECT a.*, t.strong, t.partial, t.weak, t.calibration, u.full_name AS created_by_name
           FROM alignment_runs a JOIN similarity_thresholds t ON t.id = a.threshold_id
           LEFT JOIN users u ON u.id = a.created_by
           WHERE a.version_id = ? ORDER BY a.id DESC LIMIT 1""", (version_id,)).fetchone()
    header = {"version_id": version_id, "version_label": v["version_label"], "course_code": v["course_code"],
              "course_title": v["course_title"], "status": v["status"], "is_sample": v["is_sample"]}
    if run is None:
        return {"version": header, "run": None, "topics": []}

    my_labels = {(r["topic_id"], r["target_type"], r["target_id"]): r["label"] for r in conn.execute(
        "SELECT topic_id, target_type, target_id, label FROM alignment_labels WHERE labelled_by = ?", (user_id,))}
    label_counts: dict[tuple, dict] = {}
    for r in conn.execute("""SELECT l.topic_id, l.target_type, l.target_id, l.label, COUNT(*) n FROM alignment_labels l
                             JOIN topics t ON t.id = l.topic_id WHERE t.version_id = ?
                             GROUP BY l.topic_id, l.target_type, l.target_id, l.label""", (version_id,)):
        label_counts.setdefault((r["topic_id"], r["target_type"], r["target_id"]), {})[r["label"]] = r["n"]

    mod_info = {r["id"]: r for r in conn.execute(
        """SELECT m.id, m.title, m.week_no, m.topics_text, m.is_sample, c.title AS course_title, c.external_id
           FROM nptel_modules m JOIN nptel_courses c ON c.id = m.course_id""")}
    course_info = {r["id"]: r for r in conn.execute("SELECT id, title, external_id, is_sample FROM nptel_courses")}

    topics = []
    by_topic: dict[int, dict] = {}
    for t in syllabus_model.topics(conn, version_id):
        entry = {"topic_id": t["id"], "text": t["text"], "unit_no": t["unit_no"], "unit_title": t["unit_title"],
                 "matches": {"nptel_module": [], "nptel_course": []}}
        topics.append(entry)
        by_topic[t["id"]] = entry
    for a in conn.execute("SELECT * FROM alignments WHERE run_id = ? ORDER BY topic_id, target_type, cosine DESC",
                          (run["id"],)):
        entry = by_topic.get(a["topic_id"])
        if entry is None:
            continue
        key = (a["topic_id"], a["target_type"], a["target_id"])
        if a["target_type"] == "nptel_module":
            info = mod_info.get(a["target_id"])
            if info is None:
                continue  # module deleted since the run
            item = {"title": info["title"], "week_no": info["week_no"], "topics_text": info["topics_text"],
                    "course_title": info["course_title"], "external_id": info["external_id"],
                    "is_sample": info["is_sample"]}
        else:
            info = course_info.get(a["target_id"])
            if info is None:
                continue
            item = {"title": info["title"], "external_id": info["external_id"], "is_sample": info["is_sample"]}
        entry["matches"][a["target_type"]].append({
            "target_type": a["target_type"], "target_id": a["target_id"], "cosine": round(a["cosine"], 4),
            "band": a["band"], "my_label": my_labels.get(key), "label_counts": label_counts.get(key, {}), **item})

    return {"version": header, "topics": topics, "run": {
        "id": run["id"], "created_at": run["created_at"], "created_by_name": run["created_by_name"],
        "model_name": run["model_name"], "threshold_id": run["threshold_id"],
        "thresholds": {"strong": run["strong"], "partial": run["partial"], "weak": run["weak"],
                       "calibration": run["calibration"]}}}


# ---------------------------------------------------------------- labels
LABEL_FIELDS = {
    "topic_id": Field("fk", required=True, fk_table="topics", label="Topic"),
    "target_type": Field("choice", required=True, choices=TARGET_TYPES, label="Target type"),
    "target_id": Field("int", required=True, minimum=1, label="Target"),
    "label": Field("choice", required=True, choices=LABELS, label="Label"),
}


def _check_pair(conn, values: dict) -> None:
    if not rows.exists(conn, "topics", values["topic_id"]):
        raise FieldError("topic_id", "Topic does not exist.")
    if not conn.execute("SELECT 1 FROM topics t JOIN syllabus_versions v ON v.id = t.version_id "
                        "WHERE t.id = ? AND v.status = 'approved'", (values["topic_id"],)).fetchone():
        raise FieldError("topic_id", "Only topics of approved syllabi can be labelled.")
    table = "nptel_modules" if values["target_type"] == "nptel_module" else "nptel_courses"
    if not rows.exists(conn, table, values["target_id"]):
        raise FieldError("target_id", "The NPTEL target does not exist.")


def set_label(conn, data: dict, *, user_id: int) -> None:
    values = clean(LABEL_FIELDS, data)
    _check_pair(conn, values)
    with transaction(conn):
        conn.execute(
            """INSERT INTO alignment_labels (topic_id, target_type, target_id, label, labelled_by) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (topic_id, target_type, target_id, labelled_by)
               DO UPDATE SET label = excluded.label, created_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now')""",
            (values["topic_id"], values["target_type"], values["target_id"], values["label"], user_id))
        log_event(conn, "alignment_labelled", user_id=user_id, entity_type="topic", entity_id=values["topic_id"],
                  details={"target_type": values["target_type"], "target_id": values["target_id"],
                           "label": values["label"]})


def delete_label(conn, data: dict, *, user_id: int) -> None:
    values = clean({k: LABEL_FIELDS[k] for k in ("topic_id", "target_type", "target_id")}, data)
    with transaction(conn):
        n = conn.execute("DELETE FROM alignment_labels WHERE topic_id = ? AND target_type = ? AND target_id = ? "
                         "AND labelled_by = ?", (values["topic_id"], values["target_type"], values["target_id"],
                                                 user_id)).rowcount
        if not n:
            raise not_found("Label")
        log_event(conn, "alignment_label_removed", user_id=user_id, entity_type="topic", entity_id=values["topic_id"],
                  details={"target_type": values["target_type"], "target_id": values["target_id"]})


# ---------------------------------------------------------------- thresholds
THRESHOLD_FIELDS = {
    "strong": Field("float", required=True, minimum=0, maximum=1, label="Strong"),
    "partial": Field("float", required=True, minimum=0, maximum=1, label="Partial"),
    "weak": Field("float", required=True, minimum=0, maximum=1, label="Weak"),
    "note": Field("str", max_length=500, label="Note"),
}


def list_thresholds(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT t.*, u.full_name AS created_by_name FROM similarity_thresholds t
           LEFT JOIN users u ON u.id = t.created_by ORDER BY t.id DESC""")]


def set_thresholds(conn, data: dict, *, user_id: int) -> int:
    values = clean(THRESHOLD_FIELDS, data)
    if not values["strong"] >= values["partial"] >= values["weak"]:
        raise FieldError("partial", "Thresholds must satisfy strong ≥ partial ≥ weak.")
    with transaction(conn):
        conn.execute("UPDATE similarity_thresholds SET active = 0 WHERE active = 1")
        tid = rows.insert(conn, "similarity_thresholds", {**values, "active": 1, "calibration": "uncalibrated",
                                                          "created_by": user_id})
        log_event(conn, "thresholds_changed", user_id=user_id, entity_type="similarity_thresholds", entity_id=tid,
                  details={k: values[k] for k in ("strong", "partial", "weak")})
    return tid


# ---------------------------------------------------------------- evaluation
def evaluate(conn, embedder, *, user_id: int | None, threshold_id: int | None = None) -> dict:
    thr = rows.get(conn, "similarity_thresholds", threshold_id) if threshold_id else active_thresholds(conn)
    if thr is None:
        raise not_found("Threshold set")
    grouped: dict[tuple, list[str]] = {}
    for r in conn.execute("SELECT topic_id, target_type, target_id, label FROM alignment_labels"):
        grouped.setdefault((r["topic_id"], r["target_type"], r["target_id"]), []).append(r["label"])
    pairs_raw, ties = [], 0
    for key, labels in grouped.items():
        m = majority_label(labels)
        if m is None:
            ties += 1
        else:
            pairs_raw.append((key, m))

    min_n = int(settings.get(conn, "evaluation.min_labels_for_metrics"))
    base = {"threshold": dict(thr), "n_pairs": 0, "min_pairs": min_n, "excluded_ties": ties, "positives": 0,
            "sufficient": False, "metrics": None, "definition": EVAL_DEFINITION, "model_name": embedder.name}

    # Text for each labelled pair (skip pairs whose topic or target was deleted).
    topic_text = {r["id"]: r["text"] for r in conn.execute("SELECT id, text FROM topics")}
    mods = {r["id"]: r for r in conn.execute("SELECT id, title, topics_text FROM nptel_modules")}
    courses = {r["id"]: r for r in conn.execute("SELECT id, title, description FROM nptel_courses")}
    usable = []
    for (tid, ttype, target_id), label in pairs_raw:
        target = (mods if ttype == "nptel_module" else courses).get(target_id)
        if tid in topic_text and target is not None:
            usable.append((topic_text[tid], _target_text(ttype, target), label in ("match", "partial")))
    base["n_pairs"] = len(usable)
    base["positives"] = sum(1 for u in usable if u[2])
    if len(usable) < min_n:
        return base

    try:
        a = embedding_service.embed(conn, embedder, [u[0] for u in usable])
        b = embedding_service.embed(conn, embedder, [u[1] for u in usable])
    except EmbeddingUnavailable as exc:
        raise _unavailable(exc) from None
    scores = (cosine_matrix(a, b)).diagonal()
    pairs = [(float(s), u[2]) for s, u in zip(scores, usable)]
    metrics = {name: precision_recall_f1(pairs, thr[name]) for name in ("strong", "partial", "weak")}
    with transaction(conn):
        rows.update(conn, "similarity_thresholds", thr["id"], {
            "calibration": "evaluated", "eval_f1": metrics["partial"]["f1"], "eval_n": len(pairs)})
        log_event(conn, "thresholds_evaluated", user_id=user_id, entity_type="similarity_thresholds",
                  entity_id=thr["id"], details={"n": len(pairs), "f1_at_partial": metrics["partial"]["f1"]})
    base.update(sufficient=True, metrics=metrics, threshold=dict(rows.get(conn, "similarity_thresholds", thr["id"])))
    return base
