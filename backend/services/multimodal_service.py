"""Multimodal evidence for one recommendation run.

Joins four kinds of input that the text-only pipeline did not use:
  * speech  - transcript pieces of each candidate course's analysed introduction video (or uploaded /
              published transcript, or the YouTube description), compared with each gap topic using the
              text model (all-MiniLM-L6-v2, cached vectors)
  * visual  - key frames / thumbnail vectors, compared with each gap topic's text using the image model
              (CLIP); raw image-text similarity is rescaled with multimodal.clip_floor / clip_ceiling
  * history - the student's dated score history per gap topic (falling scores make a gap count more)
  * the existing text, records and faculty signals (computed in recommendation_service)

Rules: a missing model never triggers a download here (only analysis does that); a course without
analysed media gets no multimodal factor (None), so its score is unchanged; every skipped step is named.
"""
from __future__ import annotations

import numpy as np

from backend.ai import multimodal as mm
from backend.models import settings
from backend.services import embedding_service, media_service


def config(conn) -> dict:
    keys = ("weight", "speech_share", "clip_floor", "clip_ceiling", "trend_min_points", "trend_max_boost")
    out = {k: float(settings.get(conn, f"multimodal.{k}")) for k in keys}
    out["trend_min_points"] = int(out["trend_min_points"])
    return out


def model_ready(model) -> tuple[bool, str | None]:
    """True if the model is loaded or its files are on disk (no download is started from a recommendation run)."""
    if model is None:
        return False, "no model is configured"
    try:
        st = model.status()
    except Exception as exc:  # a broken model object must not break recommendations
        return False, f"its status could not be read ({type(exc).__name__})"
    if st.get("state") == "ready" or (st.get("files_present") and st.get("state") != "unavailable"):
        return True, None
    return False, st.get("reason") or f"its files are not installed in models/{st.get('model_dir', '')}"


def trends(conn, student_id: int, topic_ids: list[int], *, min_points: int) -> dict[int, dict]:
    out = {}
    for tid in topic_ids:
        pts = [dict(r) for r in conn.execute(
            "SELECT score, max_score, assessed_on FROM topic_evidence WHERE student_id = ? AND topic_id = ?",
            (student_id, tid))]
        t = mm.score_trend(pts, min_points=min_points)
        if t:
            out[tid] = t
    return out


def _unit(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return v / n


def course_evidence(conn, gaps: list[dict], candidates: list[int], *, text_embedder, vision, cfg: dict) -> dict:
    """gaps: [{topic_id, text, need, boost}]. Returns {"courses": {cid: {...}}, "notes": [...], "models": {...}}."""
    notes: list[str] = []
    ev = media_service.video_evidence(conn, candidates)
    text_ok, text_why = model_ready(text_embedder)
    vis_ok, vis_why = model_ready(vision)
    models = {"text": {"name": getattr(text_embedder, "name", None), "ready": text_ok, "reason": text_why},
              "vision": {"name": getattr(vision, "name", None), "ready": vis_ok, "reason": vis_why}}
    has_speech = any(e["segments"] for e in ev.values())
    has_frames = any(e["frames"].size for e in ev.values())
    if has_speech and not text_ok:
        notes.append(f"Speech evidence was skipped: the text model is not available ({text_why}).")
    if has_frames and not vis_ok:
        notes.append(f"Picture evidence was skipped: the image model is not available ({vis_why}).")

    gap_texts = [g["text"] for g in gaps]
    gap_text_vecs = gap_clip_vecs = None
    try:
        if has_speech and text_ok and gap_texts:
            gap_text_vecs = _unit(embedding_service.embed(conn, text_embedder, gap_texts))
    except Exception as exc:
        notes.append(f"Speech evidence was skipped: the text model failed ({type(exc).__name__}).")
    try:
        if has_frames and vis_ok and gap_texts:
            gap_clip_vecs = _unit(embedding_service.embed(conn, vision.text_embedder(), gap_texts))
    except Exception as exc:
        notes.append(f"Picture evidence was skipped: the image model failed ({type(exc).__name__}).")

    courses: dict[int, dict] = {}
    for cid in candidates:
        e = ev.get(cid)
        if not e:
            courses[cid] = {"has_media": False, "media": [], "factor": None, "gaps": [], "speech_used": False,
                            "visual_used": False}
            continue
        speech = visual = None
        best_idx = None
        if gap_text_vecs is not None and e["segments"]:
            try:
                seg_vecs = _unit(embedding_service.embed(conn, text_embedder, [s["text"] for s in e["segments"]]))
                sims = gap_text_vecs @ seg_vecs.T
                speech, best_idx = sims.max(axis=1), sims.argmax(axis=1)
            except Exception as exc:
                notes.append(f"Speech evidence for course {cid} was skipped ({type(exc).__name__}).")
        if gap_clip_vecs is not None and e["frames"].size:
            if e["frame_model"] != vision.name or e["frames"].shape[1] != gap_clip_vecs.shape[1]:
                notes.append(f"Pictures of course {cid} were analysed with another image model; analyse them again.")
            else:
                visual = mm.max_cosine(gap_clip_vecs, _unit(e["frames"]))
        rows, fused = [], {}
        for i, g in enumerate(gaps):
            s = round(float(max(0.0, speech[i])), 4) if speech is not None else None
            v = mm.clip_scale(float(visual[i]), cfg["clip_floor"], cfg["clip_ceiling"]) if visual is not None else None
            v = round(v, 4) if v is not None else None
            f = mm.fuse(s, v, speech_share=cfg["speech_share"])
            fused[g["topic_id"]] = f
            moment = None
            if best_idx is not None:
                seg = e["segments"][int(best_idx[i])]
                words = seg["text"].split()
                moment = {"text": " ".join(words[:40]) + ("…" if len(words) > 40 else ""), "start": seg["start"],
                          "media_id": seg["media_id"]}
            rows.append({"topic_id": g["topic_id"], "text": g["text"], "speech": s, "visual": v,
                         "fused": round(f, 4) if f is not None else None, "boost": g.get("boost", 0.0), "moment": moment})
        courses[cid] = {"has_media": True, "media": e["media"], "factor": mm.video_factor(gaps, fused), "gaps": rows,
                        "speech_used": speech is not None, "visual_used": visual is not None}
    return {"courses": courses, "notes": notes, "models": models}


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def modalities(item: dict, mmc: dict | None, trend_by_topic: dict[int, dict], cfg: dict) -> list[dict]:
    """The 'How the AI decided' list: one entry per kind of input, in plain words, from computed values only."""
    f = item["factors"]
    matched = item["matched_gaps"]
    total = len(matched) + len(item["unmatched_gaps"])
    out = [{"key": "text", "label": mm.MODALITY_LABELS["text"], "status": "used", "value": f["coverage"],
            "summary": f"The course outline matches {len(matched)} of your {total} weak topic(s)"
                       + (f"; the closest match has similarity {max(m['similarity'] for m in matched):.2f}." if matched else ".")}]
    gaps_with_trend = [g for g in item["matched_gaps"] + item["unmatched_gaps"] if g["topic_id"] in trend_by_topic]
    if mmc and mmc["has_media"]:
        kinds = sorted({m["kind"] for m in mmc["media"]})
        sp = [r["speech"] for r in mmc["gaps"] if r["speech"] is not None]
        vi = [r["visual"] for r in mmc["gaps"] if r["visual"] is not None]
        best = max((r for r in mmc["gaps"] if r["speech"] is not None), key=lambda r: r["speech"], default=None)
        out.append({"key": "speech", "label": mm.MODALITY_LABELS["speech"], "status": "used" if sp else "not_available",
                    "value": round(max(sp), 4) if sp else None,
                    "summary": (f"The intro video's words best match '{best['text']}' (similarity {best['speech']:.2f})."
                                if best else "The analysed media has no usable speech or text for this run."),
                    "moment": best["moment"] if best else None})
        vbest = max((r for r in mmc["gaps"] if r["visual"] is not None), key=lambda r: r["visual"], default=None)
        out.append({"key": "visual", "label": mm.MODALITY_LABELS["visual"], "status": "used" if vi else "not_available",
                    "value": round(max(vi), 4) if vi else None,
                    "summary": (f"Its pictures look most like '{vbest['text']}' (picture match {_pct(vbest['visual'])}; "
                                f"image-model scores are rough and not yet checked against faculty labels)."
                                if vbest else "No analysed pictures could be compared for this run."),
                    "media_kinds": kinds})
    else:
        for key in ("speech", "visual"):
            out.append({"key": key, "label": mm.MODALITY_LABELS[key], "status": "no_data", "value": None,
                        "summary": "No introduction video, transcript or picture has been analysed for this course yet, "
                                   "so this input is left out (the score does not use it)."})
    if gaps_with_trend:
        falling = [g["text"] for g in gaps_with_trend if trend_by_topic[g["topic_id"]]["direction"] == "falling"]
        summary = (f"Your scores are falling in {', '.join(falling)}, so " + ("these topics count more in the video match."
                   if mmc and mmc["factor"] is not None else "these topics are more urgent (no video match to weight yet).")
                   if falling else f"Your scores are steady or rising in the {len(gaps_with_trend)} topic(s) with enough dated "
                                   "assessments; nothing is boosted.")
        out.append({"key": "history", "label": mm.MODALITY_LABELS["history"], "status": "used", "value": None,
                    "summary": summary,
                    "trends": [{"topic_id": g["topic_id"], "text": g["text"], **trend_by_topic[g["topic_id"]]}
                               for g in gaps_with_trend]})
    else:
        out.append({"key": "history", "label": mm.MODALITY_LABELS["history"], "status": "no_data", "value": None,
                    "summary": f"Fewer than {cfg['trend_min_points']} dated assessments per weak topic, so no trend is "
                               "shown (nothing is guessed)."})
    out.append({"key": "records", "label": mm.MODALITY_LABELS["records"], "status": "used",
                "value": round((f["prereq_fit"] + f["availability"] + f["freshness"]) / 3, 4),
                "summary": f"Prerequisite fit {f['prereq_fit']:.2f}, availability: {item['availability']['label']}, "
                           f"data: {item['freshness']['label']}."})
    out.append({"key": "faculty", "label": mm.MODALITY_LABELS["faculty"], "status": "used" if f["faculty_priority"] > 0 else "no_data",
                "value": f["faculty_priority"],
                "summary": "Faculty flagged a topic this course covers as needing support." if f["faculty_priority"] > 0
                           else "No faculty teaching need is recorded for the topics this course covers."})
    return out
