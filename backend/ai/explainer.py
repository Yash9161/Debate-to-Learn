"""Plain-language explanations built only from stored, computed values (CLAUDE.md rule 7).

Every number in the text is formatted from a field of the stored recommendation details,
so the explanation can never claim something the system did not compute.
"""
from __future__ import annotations

FACTOR_NAMES = {"coverage": "gap coverage", "prereq_fit": "prerequisite fit", "availability": "availability",
                "freshness": "data freshness", "faculty_priority": "faculty priority", "redundancy": "redundancy",
                "multimodal": "intro-video match (multimodal)"}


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
    mmi = item.get("multimodal") or {}
    if f.get("multimodal") is not None:
        parts = [p for p, on in (("what is said", mmi.get("speech_used")), ("what is shown", mmi.get("visual_used"))) if on]
        sentences.append(f"Its introduction video was analysed ({' and '.join(parts) or 'media'}); it matches your weak "
                         f"topics with a multimodal factor of {f['multimodal']:.2f}, weighted by how much each topic "
                         f"needs work and whether your scores in it are falling.")
    elif mmi.get("has_media"):
        sentences.append("This course has analysed media, but it could not be compared with your weak topics in this run.")
    elif "multimodal" in item:
        sentences.append("No introduction video or picture has been analysed for this course, so the score uses "
                         "text, records and faculty input only.")

    contrib = item["contributions"]
    positive = sum(v for v in contrib.values() if v > 0)
    breakdown = []
    for k in ("coverage", "prereq_fit", "availability", "freshness", "faculty_priority", "redundancy"):
        wk = "redundancy_penalty" if k == "redundancy" else k
        breakdown.append({"factor": k, "name": FACTOR_NAMES[k], "value": f[k], "weight": weights[wk],
                          "contribution": contrib[k],
                          "share": round(contrib[k] / positive, 4) if positive > 0 and contrib[k] > 0 else None})
    if "multimodal" in contrib:
        breakdown.append({"factor": "multimodal", "name": FACTOR_NAMES["multimodal"], "value": f["multimodal"],
                          "weight": mmi.get("weight"), "contribution": contrib["multimodal"],
                          "share": round(contrib["multimodal"] / positive, 4) if positive > 0 and contrib["multimodal"] > 0 else None})
    return {"summary": sentences[0] + " " + sentences[1], "sentences": sentences, "breakdown": breakdown,
            "uncertainty": [fl["message"] for fl in item.get("flags", [])]}


def why_not_ranked(item: dict, cutoff_item: dict, *, rank: int, top_k: int) -> list[str]:
    """Course was a candidate but outside the top K: compare it with the lowest recommended course."""
    out = [f"This course was considered: it ranked #{rank} with a heuristic score of {item['score']:.2f}, "
           f"below '{cutoff_item['title']}' (#{top_k}, score {cutoff_item['score']:.2f}), the last recommended course."]
    gaps = []
    for k in ("coverage", "prereq_fit", "availability", "freshness", "faculty_priority", "multimodal"):
        diff = cutoff_item["contributions"].get(k, 0.0) - item["contributions"].get(k, 0.0)
        if diff > 1e-6 and k in item["factors"] and k in cutoff_item["factors"]:
            gaps.append((diff, f"{FACTOR_NAMES[k]} ({item['factors'][k]:.2f} vs {cutoff_item['factors'][k]:.2f})"))
    red = item["contributions"]["redundancy"] - cutoff_item["contributions"]["redundancy"]
    if red < -1e-6:
        gaps.append((-red, f"redundancy ({pct(item['factors']['redundancy'])} vs {pct(cutoff_item['factors']['redundancy'])})"))
    if gaps:
        out.append("It scored lower on: " + "; ".join(t for _, t in sorted(gaps, reverse=True)) + ".")
    return out
