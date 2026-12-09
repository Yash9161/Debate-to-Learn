"""Heuristic confidence for one recommendation (0-1, shown 0-100). NOT a probability.

It says how complete and solid the data behind a recommendation is, not how likely
the course is to help. Equal-weight mean of six components, each 0-1:

  evidence      how many assessments back each addressed gap (3 or more = full)
  match         strength of the matches: strong 1.0, partial 0.7, weak 0.4
  prerequisites share of the course's prerequisites whose state is known
                (no prerequisite data at all = 0.3)
  availability  run dates known 1.0, unknown 0.3
  freshness     course data verified 1.0, collected (automatic, recent) 0.8, stale 0.6, unverified 0.4, sample 0.2
  calibration   similarity thresholds evaluated against faculty labels 1.0, otherwise 0.6
"""
from __future__ import annotations

BAND_STRENGTH = {"strong": 1.0, "partial": 0.7, "weak": 0.4}
FRESHNESS = {"verified": 1.0, "collected": 0.8, "stale": 0.6, "unverified": 0.4, "sample": 0.2}
KNOWN_PREREQ_STATES = {"completed", "not completed", "mastered", "gap"}
LABELS = {
    "evidence": "Assessments behind the addressed gaps",
    "match": "Strength of the syllabus-to-NPTEL matches",
    "prerequisites": "Prerequisite information",
    "availability": "Run dates",
    "freshness": "NPTEL data verification",
    "calibration": "Similarity thresholds checked against faculty labels",
}
ADVICE = {
    "evidence": "Record more topic-level assessments for the gap topics.",
    "match": "Check the matches on the NPTEL matching page; weak matches lower confidence.",
    "prerequisites": "Record this course's prerequisites (or evidence for prerequisite topics).",
    "availability": "Record the course's run dates.",
    "freshness": "Verify the NPTEL record against the official listing.",
    "calibration": "Have faculty label at least the minimum number of matches and evaluate the thresholds.",
}


def compute(details: dict, *, thresholds_calibrated: bool) -> dict:
    matched = details.get("matched_gaps", [])
    evidence = (sum(min(1.0, m.get("assessments", 0) / 3) for m in matched) / len(matched)) if matched else 0.0
    match = (sum(BAND_STRENGTH.get(m.get("band"), 0.0) for m in matched) / len(matched)) if matched else 0.0
    pre = details.get("prerequisites", [])
    prerequisites = (sum(1 for p in pre if p.get("state") in KNOWN_PREREQ_STATES) / len(pre)) if pre else 0.3
    availability = 0.3 if details.get("availability", {}).get("status") == "unknown" else 1.0
    freshness = FRESHNESS.get(details.get("freshness", {}).get("status"), 0.4)
    calibration = 1.0 if thresholds_calibrated else 0.6
    comps = {"evidence": evidence, "match": match, "prerequisites": prerequisites, "availability": availability,
             "freshness": freshness, "calibration": calibration}
    value = sum(comps.values()) / len(comps)
    level = "high" if value >= 0.75 else "medium" if value >= 0.5 else "low"
    weakest = sorted(comps, key=lambda k: comps[k])[:3]
    return {"value": round(value, 4), "level": level,
            "components": [{"key": k, "label": LABELS[k], "value": round(v, 4)} for k, v in comps.items()],
            "to_raise": [ADVICE[k] for k in weakest if comps[k] < 1.0],
            "note": "Heuristic confidence in the data behind this recommendation, not a probability."}
