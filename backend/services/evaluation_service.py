"""Evaluation report (SYN-24..28), computed only from stored data.

Every section reports its sample size. A metric is withheld ("insufficient data")
below its minimum sample; nothing is filled in or estimated. Metrics describe the
system against faculty judgements; they are not probabilities.

The v1 sections (ranking metrics from v1 faculty feedback and v1 explanation ratings) were removed
with the v1 engine (migration 026); their data is kept in the legacy_* tables. Relevance labels, baselines and the
v2 ranking metrics come back in the research phase of the master plan.
"""
from __future__ import annotations

from backend.ai.metrics import cohen_kappa, majority_label, rater_pairs
from backend.models import settings
from backend.services import path_service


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


def _paths(conn) -> dict:
    """Learning-path feasibility over every student who has a published or accepted course (paths are worked out live)."""
    sids = [r[0] for r in conn.execute(
        "SELECT DISTINCT student_id FROM recommendations_v2 WHERE status IN ('published', 'accepted') ORDER BY student_id")]
    by: dict[str, int] = {}
    issues: dict[str, int] = {}
    for sid in sids:
        p = path_service.for_student(conn, sid)["path"]
        by[p["status"]] = by.get(p["status"], 0) + 1
        for code in {i["code"] for i in p["issues"]}:
            issues[code] = issues.get(code, 0) + 1
    judged = sum(v for s, v in by.items() if s != "empty")
    share = lambda x: round(x / judged, 4) if judged else None  # noqa: E731
    return {"students_with_paths": len(sids), "non_empty": judged, "by_status": by,
            "feasible_share": share(by.get("feasible", 0)),
            "feasible_or_unknown_share": share(by.get("feasible", 0) + by.get("feasible_with_unknowns", 0)),
            "infeasible_share": share(by.get("infeasible", 0)),
            "issues": dict(sorted(issues.items(), key=lambda x: -x[1])),
            "definition": "The learning path of every student with a published or accepted course, worked out now. "
                          "Feasible = every step has a usable run and no blocker; 'with unknowns' = missing dates or "
                          "evidence; infeasible = a blocker or no usable run. Issue counts are students affected. "
                          "Descriptive counts, so no minimum applies."}


def _agreement(conn, min_n: int) -> dict:
    labels: dict[tuple, list[str]] = {}
    for r in conn.execute("SELECT topic_id, target_type, target_id, label FROM alignment_labels"):
        labels.setdefault((r["topic_id"], r["target_type"], r["target_id"]), []).append(r["label"])
    lb_pairs = rater_pairs({k: v for k, v in labels.items() if len(v) > 1})
    k = cohen_kappa(lb_pairs)
    n_items_pairs = len(lb_pairs) // 2
    kappa = {**k, "rater_pairs": n_items_pairs, "kappa": _withhold(k["kappa"], n_items_pairs, min_n),
             "observed": _withhold(k["observed"], n_items_pairs, min_n), "sufficient": n_items_pairs >= min_n}
    return {"alignment_label_kappa": kappa, "min_samples": min_n,
            "definition": "Cohen's kappa pooled over every pair of faculty who labelled the same topic-course pair "
                          "(equal to Fleiss' kappa when each item has two raters): 1 = full agreement, 0 = chance level."}


def report(conn) -> dict:
    min_n = int(settings.get(conn, "evaluation.min_samples_for_report"))
    return {"alignment": _alignment(conn), "paths": _paths(conn), "agreement": _agreement(conn, min_n), "min_samples": min_n,
            "generated_at": conn.execute("SELECT strftime('%Y-%m-%dT%H:%M:%SZ', 'now')").fetchone()[0],
            "note": "Computed from stored faculty judgements and system outputs only. Withheld values mean too few "
                    "judgements exist; they are never estimated. None of these numbers is a probability."}
