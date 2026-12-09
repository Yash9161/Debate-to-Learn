"""Plain-language explanations built only from stored, computed values (CLAUDE.md rule 7).

Every number in the text is formatted from a field of the stored recommendation details,
so the explanation can never claim something the system did not compute.
"""
from __future__ import annotations

FACTOR_NAMES = {"coverage": "gap coverage", "prereq_fit": "prerequisite fit", "availability": "availability",
                "freshness": "data freshness", "faculty_priority": "faculty priority", "redundancy": "redundancy"}


def pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _gap_phrase(m: dict) -> str:
    target = f"'{m['module_title']}'" + (f" (week {m['week_no']})" if m.get("week_no") else "") \
        if m.get("module_title") else "the course title"
    return (f"{m['text']} ({m['course_code']}; your mastery {pct(m['mastery'])} from {m['assessments']} assessment(s)) "
            f"matches {target} with similarity {m['similarity']:.2f} ({m['band']})")


def recommendation(item: dict, weights: dict, *, rank: int, recommended: bool, top_k: int) -> dict:
    """item: title, score, factors, contributions, matched_gaps, unmatched_gaps, prerequisites, availability, freshness, flags."""
    f, matched, unmatched = item["factors"], item["matched_gaps"], item["unmatched_gaps"]
    total_gaps = len(matched) + len(unmatched)
    sentences = []
    if recommended:
        sentences.append(f"Ranked #{rank} with a heuristic score of {item['score']:.2f} (not a probability).")
    else:
        sentences.append(f"Ranked #{rank} with a heuristic score of {item['score']:.2f}; only the top {top_k} are recommended.")
    sentences.append(f"It addresses {len(matched)} of your {total_gaps} gap topic(s): "
                     + "; ".join(_gap_phrase(m) for m in matched) + ".")
    if unmatched:
        sentences.append("It does not cover: " + ", ".join(f"{u['text']} ({u['course_code']})" for u in unmatched) + ".")
    pre = item["prerequisites"]
    if pre:
        sentences.append(f"Prerequisite fit is {f['prereq_fit']:.2f}: "
                         + "; ".join(f"{p['label']} — {p['state']}" for p in pre) + ".")
    else:
        sentences.append(f"No prerequisites are recorded for this course, so prerequisite fit is the neutral value "
                         f"{f['prereq_fit']:.2f}.")
    sentences.append(f"Availability: {item['availability']['label']} (factor {f['availability']:.2f}).")
    sentences.append(f"{item.get('provider') or 'NPTEL'} data: {item['freshness']['label']} (factor {f['freshness']:.2f}).")
    if f["redundancy"] > 0:
        sentences.append(f"{pct(f['redundancy'])} of its matched content targets topics you have already mastered, "
                         f"which lowers the score.")
    if f["faculty_priority"] > 0:
        sentences.append(f"Faculty have flagged an addressed topic as needing support (factor {f['faculty_priority']:.2f}).")

    contrib = item["contributions"]
    positive = sum(v for v in contrib.values() if v > 0)
    breakdown = []
    for k in ("coverage", "prereq_fit", "availability", "freshness", "faculty_priority", "redundancy"):
        wk = "redundancy_penalty" if k == "redundancy" else k
        breakdown.append({"factor": k, "name": FACTOR_NAMES[k], "value": f[k], "weight": weights[wk],
                          "contribution": contrib[k],
                          "share": round(contrib[k] / positive, 4) if positive > 0 and contrib[k] > 0 else None})
    return {"summary": sentences[0] + " " + sentences[1], "sentences": sentences, "breakdown": breakdown,
            "uncertainty": [fl["message"] for fl in item.get("flags", [])]}


def why_not_ranked(item: dict, cutoff_item: dict, *, rank: int, top_k: int) -> list[str]:
    """Course was a candidate but outside the top K: compare it with the lowest recommended course."""
    out = [f"This course was considered: it ranked #{rank} with a heuristic score of {item['score']:.2f}, "
           f"below '{cutoff_item['title']}' (#{top_k}, score {cutoff_item['score']:.2f}), the last recommended course."]
    gaps = []
    for k in ("coverage", "prereq_fit", "availability", "freshness", "faculty_priority"):
        diff = cutoff_item["contributions"][k] - item["contributions"][k]
        if diff > 1e-6:
            gaps.append((diff, f"{FACTOR_NAMES[k]} ({item['factors'][k]:.2f} vs {cutoff_item['factors'][k]:.2f})"))
    red = item["contributions"]["redundancy"] - cutoff_item["contributions"]["redundancy"]
    if red < -1e-6:
        gaps.append((-red, f"redundancy ({pct(item['factors']['redundancy'])} vs {pct(cutoff_item['factors']['redundancy'])})"))
    if gaps:
        out.append("It scored lower on: " + "; ".join(t for _, t in sorted(gaps, reverse=True)) + ".")
    return out
