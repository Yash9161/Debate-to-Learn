"""Learning-path planning (pure functions on plain data).

Steps are NPTEL courses. Order = topological order of their prerequisite edges
(prerequisites first); ties broken by the earliest usable run, then recommendation rank.
Scheduling = each step takes the earliest run that is current or upcoming and starts
after every prerequisite step's run ends. A self-paced course (no fixed runs, e.g. MIT
OpenCourseWare) can be started any time after its prerequisites: it is 'self_paced', not
unknown. Nothing is guessed: missing dates make the step 'unknown', and a cycle makes
ordering impossible (reported, never broken).
"""
from __future__ import annotations

from datetime import date

import networkx as nx

SELF_PACED = {"run_period": "Self-paced"}   # marker for a step that has no dates by design


def _usable_runs(runs: list[dict], today: str) -> list[dict]:
    """Runs a student could still take: running now or starting later (dated runs only)."""
    out = []
    for r in runs:
        start, end = r.get("start_date"), r.get("end_date")
        if start and start > today:
            out.append(r)
        elif start and end and start <= today <= end:
            out.append(r)
    return sorted(out, key=lambda r: (r["start_date"], r.get("end_date") or "9999"))


def plan(courses: dict[int, dict], edges: list[tuple[int, int]], *, today: date | None = None) -> dict:
    """courses: nptel_course_id -> {'title', 'rank' (None for prerequisite-only), 'runs': [...],
    'external_blockers': [str], 'external_unknowns': [str], 'self_paced': bool (optional)}.
    edges: (prerequisite_id, dependent_id) between course ids in `courses`.
    Returns {'status', 'steps', 'issues'}."""
    iso = (today or date.today()).isoformat()
    issues: list[dict] = []
    if not courses:
        return {"status": "empty", "steps": [], "issues": []}

    g = nx.DiGraph()
    g.add_nodes_from(courses)
    g.add_edges_from(e for e in edges if e[0] in courses and e[1] in courses)

    cycles = list(nx.simple_cycles(g))
    if cycles:
        for c in cycles[:10]:
            issues.append({"code": "cycle", "severity": "blocking",
                           "message": "Prerequisite cycle: " + " → ".join(courses[n]["title"] for n in c + [c[0]])
                                      + ". The order cannot be decided until the cycle is fixed."})
        return {"status": "infeasible", "steps": [
            {"nptel_course_id": cid, "title": c["title"], "rank": c["rank"], "order": None, "run": None,
             "state": "unordered", "notes": []} for cid, c in courses.items()], "issues": issues}

    first_run = {cid: (_usable_runs(c["runs"], iso) or [{}])[0].get("start_date") or "9999" for cid, c in courses.items()}
    order = list(nx.lexicographical_topological_sort(
        g, key=lambda n: (first_run[n], courses[n]["rank"] if courses[n]["rank"] is not None else 0, courses[n]["title"])))

    assigned: dict[int, dict | None] = {}
    steps = []
    status = "feasible"
    for i, cid in enumerate(order, start=1):
        c = courses[cid]
        notes, state = [], "scheduled"
        prereq_ids = list(g.predecessors(cid))
        # a self-paced prerequisite has no end date to wait for: the student finishes it first, at their own pace
        prereq_runs = [assigned.get(p) for p in prereq_ids if assigned.get(p) is not SELF_PACED]
        if any(assigned.get(p) is SELF_PACED for p in prereq_ids):
            notes.append("Finish the self-paced prerequisite first: "
                         + ", ".join(courses[p]["title"] for p in prereq_ids if assigned.get(p) is SELF_PACED) + ".")
        if any(r is None for r in prereq_runs):
            earliest, unknown_prereq = None, True
        else:
            ends = [r.get("end_date") for r in prereq_runs]
            unknown_prereq = any(e is None for e in ends)
            earliest = max([e for e in ends if e], default=None)
        candidates = _usable_runs(c["runs"], iso)
        if earliest:
            candidates = [r for r in candidates if r["start_date"] > earliest]
        run = candidates[0] if candidates else None

        if run is None and c.get("self_paced") and not any(r.get("start_date") or r.get("end_date") for r in c["runs"]):
            state = "self_paced"
            notes.append("Self-paced: no fixed dates, it can be started any time.")
        elif run is None:
            dated = [r for r in c["runs"] if r.get("start_date") or r.get("end_date")]
            if not c["runs"] or not dated:
                state = "date_unknown"
                notes.append("No run dates are recorded for this course.")
                status = "infeasible" if status == "infeasible" else "feasible_with_unknowns"
            elif unknown_prereq:
                state = "date_unknown"
                notes.append("A prerequisite step has no known end date, so this step cannot be scheduled.")
                status = "infeasible" if status == "infeasible" else "feasible_with_unknowns"
            else:
                state = "no_run"
                notes.append("No current or upcoming run starts after its prerequisites finish."
                             if earliest else "No current or upcoming run is recorded.")
                status = "infeasible"
        elif unknown_prereq:
            notes.append("Order is known, but a prerequisite's dates are unknown, so timing cannot be confirmed.")
            status = "infeasible" if status == "infeasible" else "feasible_with_unknowns"

        for b in c.get("external_blockers", []):
            notes.append("Blocked: " + b)
            state = "blocked" if state == "scheduled" else state
            status = "infeasible"
        for u in c.get("external_unknowns", []):
            notes.append("Cannot check: " + u)
            if status == "feasible":
                status = "feasible_with_unknowns"

        assigned[cid] = SELF_PACED if state == "self_paced" else run
        steps.append({"nptel_course_id": cid, "title": c["title"], "rank": c["rank"], "order": i,
                      "role": "recommended" if c["rank"] is not None else "prerequisite",
                      "prerequisites": [courses[p]["title"] for p in prereq_ids],
                      "run": ({k: run.get(k) for k in ("run_period", "start_date", "end_date", "exam_date")} if run else None),
                      "state": state, "notes": notes})
    return {"status": status, "steps": steps, "issues": issues}
