"""Compare two syllabus versions of the same course (SYN-13). Read-only.

Topics are paired in two passes:
  1. identical text (case and spacing ignored)  -> 'unchanged', or 'moved' if the unit differs
  2. remaining topics paired greedily by text-similarity ratio (difflib) at or above
     `compare.changed_topic_ratio`              -> 'reworded'
Whatever is left is 'removed' (only in A) or 'added' (only in B). The ratio is a
string similarity heuristic, not a judgement that two topics teach the same thing.

NPTEL mappings come from the latest matching run of each version (bands at or above
'weak'); a version that has never been matched is reported as such, never guessed.

The whole comparison runs with PRAGMA query_only = ON, so it cannot modify either
version or anything else.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from difflib import SequenceMatcher

from backend.models import settings
from backend.services.errors import ServiceError, not_found

BANDS_USED = ("strong", "partial", "weak")
BAND_RANK = {"weak": 1, "partial": 2, "strong": 3}


@contextmanager
def _read_only(conn: sqlite3.Connection):
    conn.execute("PRAGMA query_only = ON")
    try:
        yield
    finally:
        conn.execute("PRAGMA query_only = OFF")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def _version(conn, vid: int) -> dict:
    v = conn.execute(
        """SELECT v.id, v.course_id, v.version_label, v.regulation, v.status, v.approved_at, v.created_at, v.is_sample,
                  p.code AS period_code, p.label AS period_label, c.code AS course_code, c.title AS course_title
           FROM syllabus_versions v JOIN courses c ON c.id = v.course_id
           LEFT JOIN academic_periods p ON p.id = v.effective_period_id WHERE v.id = ?""", (vid,)).fetchone()
    if v is None:
        raise not_found(f"Syllabus version {vid}")
    return dict(v)


def _topics(conn, vid: int) -> list[dict]:
    return [dict(r) for r in conn.execute(
        "SELECT id, unit_no, unit_title, order_no, text FROM topics WHERE version_id = ? ORDER BY unit_no, order_no, id", (vid,))]


def _outcomes(conn, vid: int) -> dict[str, dict]:
    return {r["code"]: dict(r) for r in conn.execute(
        "SELECT id, code, description FROM learning_outcomes WHERE version_id = ? ORDER BY code", (vid,))}


def _topic_cos(conn, vid: int) -> dict[int, set[str]]:
    out: dict[int, set[str]] = {}
    for tid, code in conn.execute(
            """SELECT tou.topic_id, o.code FROM topic_outcomes tou JOIN learning_outcomes o ON o.id = tou.outcome_id
               WHERE o.version_id = ?""", (vid,)):
        out.setdefault(tid, set()).add(code)
    return out


def _mappings(conn, vid: int) -> tuple[dict | None, dict[int, dict[str, dict]]]:
    run = conn.execute("SELECT id, created_at, model_name FROM alignment_runs WHERE version_id = ? AND status = 'completed' "
                       "ORDER BY id DESC LIMIT 1", (vid,)).fetchone()
    if run is None:
        return None, {}
    out: dict[int, dict[str, dict]] = {}
    for r in conn.execute(
            f"""SELECT a.topic_id, a.target_type, a.target_id, a.cosine, a.band,
                       COALESCE(m.title, n.title) AS title, COALESCE(mn.title, n.title) AS course_title, m.week_no
                FROM alignments a
                LEFT JOIN nptel_modules m ON a.target_type = 'nptel_module' AND m.id = a.target_id
                LEFT JOIN nptel_courses mn ON mn.id = m.course_id
                LEFT JOIN nptel_courses n ON a.target_type = 'nptel_course' AND n.id = a.target_id
                WHERE a.run_id = ? AND a.band IN ({",".join("?" * len(BANDS_USED))})""", (run["id"], *BANDS_USED)):
        key = f"{r['target_type']}:{r['target_id']}"
        out.setdefault(r["topic_id"], {})[key] = {"key": key, "title": r["title"], "course_title": r["course_title"],
                                                  "week_no": r["week_no"], "band": r["band"], "similarity": round(r["cosine"], 4)}
    return dict(run), out


def pair_topics(a: list[dict], b: list[dict], ratio_min: float) -> list[dict]:
    """Pure pairing step; returns entries with kind and the topic(s) involved."""
    entries: list[dict] = []
    left_b = list(b)
    left_a: list[dict] = []
    for ta in a:
        hit = next((tb for tb in left_b if _norm(tb["text"]) == _norm(ta["text"])), None)
        if hit is None:
            left_a.append(ta)
            continue
        left_b.remove(hit)
        entries.append({"kind": "unchanged" if ta["unit_no"] == hit["unit_no"] else "moved", "a": ta, "b": hit, "ratio": 1.0})
    scored = sorted(((SequenceMatcher(None, _norm(ta["text"]), _norm(tb["text"])).ratio(), i, j)
                     for i, ta in enumerate(left_a) for j, tb in enumerate(left_b)), key=lambda x: (-x[0], x[1], x[2]))
    used_a: set[int] = set()
    used_b: set[int] = set()
    for ratio, i, j in scored:
        if ratio < ratio_min:
            break
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        entries.append({"kind": "reworded", "a": left_a[i], "b": left_b[j], "ratio": round(ratio, 4)})
    entries += [{"kind": "removed", "a": ta, "b": None, "ratio": None} for i, ta in enumerate(left_a) if i not in used_a]
    entries += [{"kind": "added", "a": None, "b": tb, "ratio": None} for j, tb in enumerate(left_b) if j not in used_b]
    order = {"unchanged": 0, "moved": 1, "reworded": 2, "removed": 3, "added": 4}
    entries.sort(key=lambda e: (order[e["kind"]], (e["a"] or e["b"])["unit_no"] or 0, (e["a"] or e["b"])["order_no"]))
    return entries


def _mapping_diff(ma: dict[str, dict], mb: dict[str, dict]) -> dict:
    added = [mb[k] for k in mb if k not in ma]
    removed = [ma[k] for k in ma if k not in mb]
    changed = [{"key": k, "title": mb[k]["title"], "course_title": mb[k]["course_title"],
                "band_a": ma[k]["band"], "band_b": mb[k]["band"],
                "direction": "stronger" if BAND_RANK[mb[k]["band"]] > BAND_RANK[ma[k]["band"]] else "weaker"}
               for k in ma if k in mb and ma[k]["band"] != mb[k]["band"]]
    return {"added": added, "removed": removed, "band_changed": changed, "kept": sum(1 for k in ma if k in mb)}


def compare(conn: sqlite3.Connection, a_id: int, b_id: int) -> dict:
    with _read_only(conn):
        va, vb = _version(conn, a_id), _version(conn, b_id)
        if va["course_id"] != vb["course_id"]:
            raise ServiceError("different_course", "Only two versions of the same course can be compared.", 400)
        ratio_min = float(settings.get(conn, "compare.changed_topic_ratio"))
        ta, tb = _topics(conn, a_id), _topics(conn, b_id)
        oa, ob = _outcomes(conn, a_id), _outcomes(conn, b_id)
        ca, cb = _topic_cos(conn, a_id), _topic_cos(conn, b_id)
        run_a, map_a = _mappings(conn, a_id)
        run_b, map_b = _mappings(conn, b_id)

    both_matched = run_a is not None and run_b is not None
    topics = []
    for e in pair_topics(ta, tb, ratio_min):
        a, b = e["a"], e["b"]
        item = {"kind": e["kind"], "text_ratio": e["ratio"],
                "a": {k: a[k] for k in ("id", "unit_no", "unit_title", "text")} if a else None,
                "b": {k: b[k] for k in ("id", "unit_no", "unit_title", "text")} if b else None}
        cos_a, cos_b = (ca.get(a["id"], set()) if a else set()), (cb.get(b["id"], set()) if b else set())
        if a and b:
            item["outcomes_added"], item["outcomes_removed"] = sorted(cos_b - cos_a), sorted(cos_a - cos_b)
            item["mappings"] = _mapping_diff(map_a.get(a["id"], {}), map_b.get(b["id"], {})) if both_matched else None
        elif a:
            item["outcomes_removed"], item["outcomes_added"] = sorted(cos_a), []
            item["mappings"] = {"added": [], "removed": list(map_a.get(a["id"], {}).values()), "band_changed": [], "kept": 0} \
                if run_a else None
        else:
            item["outcomes_added"], item["outcomes_removed"] = sorted(cos_b), []
            item["mappings"] = {"added": list(map_b.get(b["id"], {}).values()), "removed": [], "band_changed": [], "kept": 0} \
                if run_b else None
        topics.append(item)

    outcomes = []
    for code in sorted(set(oa) | set(ob)):
        x, y = oa.get(code), ob.get(code)
        kind = "added" if x is None else "removed" if y is None else \
            "unchanged" if _norm(x["description"]) == _norm(y["description"]) else "changed"
        outcomes.append({"code": code, "kind": kind, "a": x["description"] if x else None, "b": y["description"] if y else None})

    def nptel_courses(maps: dict[int, dict[str, dict]]) -> set[str]:
        return {m["course_title"] for per in maps.values() for m in per.values() if m["course_title"]}
    na, nb = nptel_courses(map_a), nptel_courses(map_b)
    count = lambda seq, k: sum(1 for x in seq if x["kind"] == k)  # noqa: E731
    notes = []
    if va["id"] == vb["id"]:
        notes.append("Both sides are the same version, so everything is unchanged.")
    for v in (va, vb):
        if v["status"] != "approved":
            notes.append(f"Version {v['version_label']} is {v['status']}, not approved; its content may still change.")
    for v, run in ((va, run_a), (vb, run_b)):
        if run is None:
            notes.append(f"Version {v['version_label']} has not been matched with NPTEL, so mapping changes cannot be shown for it.")
    return {
        "course": {"id": va["course_id"], "code": va["course_code"], "title": va["course_title"]},
        "a": {**va, "matching_run": run_a}, "b": {**vb, "matching_run": run_b},
        "summary": {"topics_a": len(ta), "topics_b": len(tb),
                    **{k: count(topics, k) for k in ("unchanged", "moved", "reworded", "added", "removed")},
                    "outcomes_added": count(outcomes, "added"), "outcomes_removed": count(outcomes, "removed"),
                    "outcomes_changed": count(outcomes, "changed")},
        "topics": topics, "outcomes": outcomes,
        "nptel_courses": {"only_a": sorted(na - nb), "only_b": sorted(nb - na), "both": sorted(na & nb)}
        if both_matched else None,
        "notes": notes,
        "method": f"Topics with identical text (case and punctuation ignored) are unchanged, or moved if the unit differs. "
                  f"Other topics are paired as reworded when their text-similarity ratio is at least {ratio_min:.2f} "
                  f"(a string-similarity heuristic, not proof the content is the same). NPTEL mappings are those at or "
                  f"above 'weak' in each version's latest matching run. Neither version is modified.",
    }
