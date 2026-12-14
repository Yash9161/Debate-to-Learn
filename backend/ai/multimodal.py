"""Multimodal evidence: pure functions that turn speech, image and score-history signals into numbers
a recommendation can use and a person can read.

Modalities used by DeepLearnEdu (Q-14, A-05, extended 2026-12-14):
  * text        - syllabus topics vs the course outline (alignment runs, all-MiniLM-L6-v2)
  * speech      - what is said in the course's introduction video (speech model -> text -> all-MiniLM-L6-v2)
  * visual      - what is shown in it: key frames / thumbnail (CLIP image vectors vs topic text)
  * history     - the student's score history per topic (is it falling, steady or rising?)
  * records     - structured data: prerequisites, availability, data freshness
  * faculty     - faculty teaching needs

Nothing here guesses a missing value: every function returns None when its input is missing, and the
caller leaves that modality out (and says so) instead of filling it in.
"""
from __future__ import annotations

import re
from datetime import date

import numpy as np

# Zero-shot descriptions of what an introduction video's frames look like. Fixed, neutral wording;
# the result is shown as "the image model thinks the frames mostly show ...", never as a fact.
VISUAL_LABELS = {
    "talking_head": "a teacher talking to the camera",
    "slides": "a presentation slide with text",
    "equations": "handwritten mathematical equations",
    "code": "computer program code on a screen",
    "diagram": "a technical diagram or flowchart",
    "chart": "a graph or chart with data",
    "lab": "a laboratory experiment or machine",
    "title_card": "a title card with a logo",
}

MODALITY_LABELS = {
    "text": "Syllabus text ↔ course outline",
    "speech": "Intro video: what is said",
    "visual": "Intro video: what is shown",
    "history": "Your score history",
    "records": "Records: prerequisites, dates, data quality",
    "faculty": "Faculty teaching needs",
}


def chunk_segments(segments: list[dict], *, target_words: int = 60) -> list[dict]:
    """Join speech segments ({start, end, text}) into pieces of about `target_words` words."""
    out, buf, start, end = [], [], None, None
    for s in segments:
        text = " ".join((s.get("text") or "").split())
        if not text:
            continue
        if start is None:
            start = s.get("start")
        end = s.get("end")
        buf.append(text)
        if sum(len(b.split()) for b in buf) >= target_words:
            out.append({"start": start, "end": end, "text": " ".join(buf)})
            buf, start, end = [], None, None
    if buf:
        out.append({"start": start, "end": end, "text": " ".join(buf)})
    return out


def chunk_text(text: str, *, target_words: int = 60) -> list[dict]:
    """A transcript without timings (uploaded or published text) split into pieces of about `target_words` words."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text or "") if s.strip()]
    return chunk_segments([{"start": None, "end": None, "text": s} for s in sentences], target_words=target_words)


# Words that appear in almost every course introduction and say nothing about its subject.
INTRO_STOP_WORDS = frozenset("""
course courses lecture lectures lesson lessons module modules week weeks welcome today hello hi cover covers covered
covering start started starting begin learn learning study studying discuss discussed topic topics introduction
introduce part parts look let lets going okay ok thank thanks nptel deeplearnedu test file video videos class
""".split())


def key_terms(texts: list[str], *, k: int = 8) -> list[str]:
    """Most distinctive words and two-word phrases of a transcript (TF-IDF over its pieces)."""
    texts = [t for t in texts if t and t.strip()]
    if not texts:
        return []
    from sklearn.feature_extraction.text import TfidfVectorizer

    try:
        from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
        vec = TfidfVectorizer(stop_words=sorted(ENGLISH_STOP_WORDS | INTRO_STOP_WORDS), ngram_range=(1, 2), min_df=1, max_features=2000,
                              token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z\-]{2,}\b")
        m = vec.fit_transform(texts)
    except ValueError:  # only stop words
        return []
    scores = np.asarray(m.sum(axis=0)).ravel()
    terms = vec.get_feature_names_out()
    picked: list[str] = []
    for i in np.argsort(-scores):
        t = terms[i]
        if any(t in p or p in t for p in picked):
            continue
        picked.append(t)
        if len(picked) == k:
            break
    return picked


def clip_scale(sim: float | None, floor: float, ceiling: float) -> float | None:
    """Image models give low raw image-text similarities (about 0.15-0.35); map [floor, ceiling] to [0, 1]."""
    if sim is None:
        return None
    if ceiling <= floor:
        raise ValueError("clip_ceiling must be greater than clip_floor")
    return float(min(1.0, max(0.0, (sim - floor) / (ceiling - floor))))


def visual_label_shares(frame_vecs: np.ndarray, label_vecs: np.ndarray, keys: list[str]) -> list[dict]:
    """For each frame, the closest label; returns [{key, label, share}] sorted by share (frames voting)."""
    if frame_vecs.size == 0 or label_vecs.size == 0:
        return []
    best = (frame_vecs @ label_vecs.T).argmax(axis=1)
    counts = np.bincount(best, minlength=len(keys))
    total = counts.sum()
    out = [{"key": keys[i], "label": VISUAL_LABELS[keys[i]], "share": round(float(c) / total, 4)}
           for i, c in enumerate(counts) if c > 0]
    return sorted(out, key=lambda x: -x["share"])


def max_cosine(query: np.ndarray, pool: np.ndarray) -> np.ndarray:
    """query: (q, d), pool: (p, d), both L2-normalised. Returns the best similarity for each query row."""
    if query.size == 0 or pool.size == 0:
        return np.zeros(query.shape[0] if query.ndim == 2 else 0, dtype=np.float32)
    return (query @ pool.T).max(axis=1)


def _to_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def score_trend(points: list[dict], *, min_points: int) -> dict | None:
    """points: [{assessed_on, score, max_score}] for one student and topic.

    Uses only dated assessments, in date order. Returns None below `min_points` (not enough history).
    change = last share - first share (e.g. -0.3 means 30 percentage points lower than the first)."""
    dated = sorted(((d, p["score"] / p["max_score"]) for p in points
                    if (d := _to_date(p.get("assessed_on"))) and p.get("max_score")), key=lambda x: x[0])
    if len(dated) < max(2, min_points):
        return None
    shares = [s for _, s in dated]
    xs = np.arange(len(shares), dtype=float)
    slope = float(np.polyfit(xs, np.array(shares), 1)[0])
    change = shares[-1] - shares[0]
    direction = "falling" if change <= -0.05 else "rising" if change >= 0.05 else "steady"
    return {"n": len(shares), "first": round(shares[0], 4), "last": round(shares[-1], 4), "change": round(change, 4),
            "slope_per_assessment": round(slope, 4), "direction": direction,
            "from": dated[0][0].isoformat(), "to": dated[-1][0].isoformat()}


def trend_boost(trend: dict | None, *, max_boost: float) -> float:
    """A falling history makes a gap more urgent: boost = how far it fell, capped. Rising/steady/unknown: 0."""
    if not trend or trend["direction"] != "falling":
        return 0.0
    return round(min(max_boost, -trend["change"]), 4)


def fuse(speech: float | None, visual: float | None, *, speech_share: float) -> float | None:
    """Weighted mean of the available video signals. If one is missing the other is used alone; both missing -> None."""
    if speech is None and visual is None:
        return None
    if visual is None:
        return float(speech)
    if speech is None:
        return float(visual)
    return float(speech_share * speech + (1 - speech_share) * visual)


def video_factor(gaps: list[dict], fused: dict[int, float | None]) -> float | None:
    """Need-weighted mean of the fused video evidence over the student's gap topics.

    gaps: [{topic_id, need, boost}]; weight of a gap = need * (1 + boost). Gaps with no video value are
    left out; if no gap has one, the course has no video evidence (None)."""
    num = den = 0.0
    for gp in gaps:
        v = fused.get(gp["topic_id"])
        if v is None:
            continue
        w = gp["need"] * (1 + gp.get("boost", 0.0))
        num += w * max(0.0, v)
        den += w
    return round(num / den, 6) if den > 0 else None
