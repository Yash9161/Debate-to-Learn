"""Evaluation report (SYN-24..28), computed only from stored data.

Every section reports its sample size. A metric is withheld ("insufficient data")
below its minimum sample; nothing is filled in or estimated. Metrics describe the
system against faculty judgements; they are not probabilities.
"""
from __future__ import annotations

import json
import sqlite3
from statistics import mean, median

from backend.ai import feedback_learning as fl
from backend.ai.metrics import cohen_kappa, majority_label, ndcg_at_k, precision_at_k, rater_pairs
from backend.database.db import transaction
from backend.models import settings
from backend.services.audit_service import log_event
from backend.services.errors import not_found
from backend.services.explanation_service import check_access
from backend.services.fields import Field, clean

RATING_FIELDS = {"rating": Field("int", required=True, minimum=1, maximum=5, label="Rating"),
                 "comment": Field("str", max_length=1000, label="Comment")}


# ---------------------------------------------------------------- explanation ratings
def rate_explanation(conn, rec_id: int, data: dict, *, viewer: sqlite3.Row) -> dict:
    r = conn.execute("SELECT run.student_id FROM recommendations rec JOIN recommendation_runs run ON run.id = rec.run_id "
                     "WHERE rec.id = ?", (rec_id,)).fetchone()
    if r is None:
        raise not_found("Recommendation")
    check_access(conn, viewer, r["student_id"])
    v = clean(RATING_FIELDS, data or {})
    with transaction(conn):
        old = conn.execute("SELECT id FROM explanation_ratings WHERE recommendation_id = ? AND rated_by = ?",
                           (rec_id, viewer["id"])).fetchone()
        if old:
            conn.execute("UPDATE explanation_ratings SET rating = ?, comment = ?, "
                         "updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?", (v["rating"], v.get("comment"), old[0]))
        else:
            conn.execute("INSERT INTO explanation_ratings (recommendation_id, rated_by, rating, comment) VALUES (?, ?, ?, ?)",
                         (rec_id, viewer["id"], v["rating"], v.get("comment")))
        log_event(conn, "explanation_rated", user_id=viewer["id"], entity_type="recommendation", entity_id=rec_id,
                  details={"rating": v["rating"], "updated": bool(old)})
    return {"rating": v["rating"], "comment": v.get("comment"), "updated": bool(old)}


def my_rating(conn, rec_id: int, user_id: int) -> dict | None:
    r = conn.execute("SELECT rating, comment FROM explanation_ratings WHERE recommendation_id = ? AND rated_by = ?",
                     (rec_id, user_id)).fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------- report sections
def _withhold(value, n: int, min_n: int):
    return value if n >= min_n else None


def _alignment(conn) -> dict:
    thr = conn.execute("SELECT * FROM similarity_thresholds WHERE active = 1").fetchone()
    grouped: dict[tuple, list[str]] = {}
    for r in conn.execute("SELECT topic_id, target_type, target_id, label FROM alignment_labels"):
        grouped.setdefault((r["topic_id"], r["target_type"], r["target_id"]), []).append(r["label"])
    usable = sum(1 for labels in grouped.values() if majority_label(labels) is not None)
    return {"labelled_pairs": len(grouped), "usable_pairs": usable,
            "min_pairs": int(settings.get(conn, "evaluation.min_labels_for_metrics")),
            "threshold_set": None if thr is None else {"id": thr["id"], "calibration": thr["calibration"],
                                                        "f1_at_partial": thr["eval_f1"], "evaluated_on": thr["eval_n"]},
            "definition": "Precision, recall and F1 of the strong / partial / weak cut-offs against faculty labels "
                          "(majority per pair, ties excluded). Run it on the Matching & model page: it needs the "
                          "embedding model and records the result on the threshold set."}


def _ranking(conn, k: int, min_n: int) -> dict:
    grades: dict[int, list[int]] = {}
    for rid, g in conn.execute("SELECT recommendation_id, relevance_grade FROM recommendation_feedback"):
        grades.setdefault(rid, []).append(g)
    runs: dict[int, list[tuple[int, int]]] = {}
    for r in conn.execute("SELECT id, run_id, rank FROM recommendations WHERE recommended = 1 ORDER BY run_id, rank"):
        runs.setdefault(r["run_id"], []).append((r["id"], r["rank"]))
    p_vals, n_vals, judged, unjudged, runs_used = [], [], 0, 0, 0
    for items in runs.values():
        gains = [mean(grades[i]) for i, _ in items if i in grades]
        if not gains:
            continue
        runs_used += 1
        judged += len(gains)
        unjudged += len(items) - len(gains)
        p_vals.append(precision_at_k([g >= 1 for g in gains], k))
        nd = ndcg_at_k(gains, k)
        if nd is not None:
            n_vals.append(nd)
    sufficient = judged >= min_n
    return {"k": k, "runs": runs_used, "judged_items": judged, "unjudged_items": unjudged, "min_judged_items": min_n,
            "sufficient": sufficient,
            "precision_at_k": _withhold(round(mean(p_vals), 4) if p_vals else None, judged, min_n),
            "ndcg_at_k": _withhold(round(mean(n_vals), 4) if n_vals else None, judged, min_n),
            "runs_with_ndcg": len(n_vals),
            "definition": f"Per recommendation run, the recommended courses in rank order that faculty judged (unjudged "
                          f"ones are left out). Relevance = mean faculty grade (accept 2, reject or correct 0); relevant "
                          f"if at least 1. P@{k} = relevant share of the first {k} judged; NDCG@{k} uses linear gain "
                          f"and the ideal order of the same judged items (undefined, and skipped, when none is "
                          f"relevant). Both are averaged over runs."}


def _paths(conn) -> dict:
    latest = conn.execute("""SELECT p.status, p.issues_json FROM learning_paths p
                             WHERE p.id IN (SELECT MAX(id) FROM learning_paths GROUP BY student_id)""").fetchall()
    by: dict[str, int] = {}
    issues: dict[str, int] = {}
    for r in latest:
        by[r["status"]] = by.get(r["status"], 0) + 1
        if r["status"] == "empty":
            continue
        for code in {i["code"] for i in json.loads(r["issues_json"])}:
            issues[code] = issues.get(code, 0) + 1
    judged = sum(v for s, v in by.items() if s != "empty")
    share = lambda x: round(x / judged, 4) if judged else None  # noqa: E731
    return {"students_with_paths": len(latest), "non_empty": judged, "by_status": by,
            "feasible_share": share(by.get("feasible", 0)),
            "feasible_or_unknown_share": share(by.get("feasible", 0) + by.get("feasible_with_unknowns", 0)),
            "infeasible_share": share(by.get("infeasible", 0)),
            "issues": dict(sorted(issues.items(), key=lambda x: -x[1])),
            "definition": "Latest learning path per student; empty paths (nothing recommended) are not judged. "
                          "Feasible = every step has a usable run and no blocker; 'with unknowns' = missing dates or "
                          "evidence; infeasible = a blocker or no usable run. Issue counts are students affected. "
                          "Descriptive counts, so no minimum applies."}


def _explanations(conn, min_n: int) -> dict:
    rows = conn.execute("SELECT e.rating, u.role FROM explanation_ratings e JOIN users u ON u.id = e.rated_by").fetchall()
    n = len(rows)
    ratings = [r["rating"] for r in rows]
    by_role = {}
    for role in ("student", "faculty"):
        rs = [r["rating"] for r in rows if r["role"] == role]
        by_role[role] = {"n": len(rs), "mean": _withhold(round(mean(rs), 2) if rs else None, len(rs), min_n)}
    return {"ratings": n, "min_ratings": min_n, "sufficient": n >= min_n,
            "mean": _withhold(round(mean(ratings), 2) if ratings else None, n, min_n),
            "median": _withhold(median(ratings) if ratings else None, n, min_n),
            "distribution": {str(s): ratings.count(s) for s in range(1, 6)}, "by_role": by_role,
            "definition": "Ratings (1 = not useful, 5 = very useful) that students and faculty give to a recommendation's "
                          "explanation, one per person per recommendation."}


def _agreement(conn, min_n: int) -> dict:
    decisions: dict[int, list[str]] = {}
    for rid, d in conn.execute("SELECT recommendation_id, decision FROM recommendation_feedback ORDER BY id"):
        decisions.setdefault(rid, []).append(d)
    consensus = [fl.consensus(ds) for ds in decisions.values()]
    accepted, rejected = consensus.count(1), consensus.count(0)
    judged = accepted + rejected
    fb_pairs = rater_pairs({k: ["accept" if d == "accept" else "not_accept" for d in v]
                            for k, v in decisions.items() if len(v) > 1})
    labels: dict[tuple, list[str]] = {}
    for r in conn.execute("SELECT topic_id, target_type, target_id, label FROM alignment_labels"):
        labels.setdefault((r["topic_id"], r["target_type"], r["target_id"]), []).append(r["label"])
    lb_pairs = rater_pairs({k: v for k, v in labels.items() if len(v) > 1})

    def kappa(pairs):
        k = cohen_kappa(pairs)
        n_items_pairs = len(pairs) // 2
        return {**k, "rater_pairs": n_items_pairs, "kappa": _withhold(k["kappa"], n_items_pairs, min_n),
                "observed": _withhold(k["observed"], n_items_pairs, min_n), "sufficient": n_items_pairs >= min_n}
    return {"system_vs_faculty": {"judged": judged, "accepted": accepted, "rejected_or_corrected": rejected,
                                  "conflicting": consensus.count(None), "sufficient": judged >= min_n,
                                  "acceptance_rate": _withhold(round(accepted / judged, 4) if judged else None, judged, min_n)},
            "faculty_feedback_kappa": kappa(fb_pairs), "alignment_label_kappa": kappa(lb_pairs), "min_samples": min_n,
            "definition": "Acceptance rate = share of recommended courses that faculty accept (majority; ties excluded). "
                          "Kappa = Cohen's kappa pooled over every pair of faculty who judged the same item (equal to "
                          "Fleiss' kappa when each item has two raters): 1 = full agreement, 0 = chance level."}


def report(conn) -> dict:
    min_n = int(settings.get(conn, "evaluation.min_samples_for_report"))
    k = int(settings.get(conn, "recommendation.top_k"))
    out = {"alignment": _alignment(conn), "ranking": _ranking(conn, k, min_n), "paths": _paths(conn),
           "explanations": _explanations(conn, min_n), "agreement": _agreement(conn, min_n), "min_samples": min_n,
           "sample_data_present": bool(conn.execute(
               "SELECT EXISTS (SELECT 1 FROM students WHERE is_sample = 1) OR EXISTS (SELECT 1 FROM nptel_courses WHERE is_sample = 1)"
           ).fetchone()[0]),
           "generated_at": conn.execute("SELECT strftime('%Y-%m-%dT%H:%M:%SZ', 'now')").fetchone()[0],
           "note": "Computed from stored faculty judgements and system outputs only. Withheld values mean too few "
                   "judgements exist; they are never estimated. None of these numbers is a probability."}
    return out
