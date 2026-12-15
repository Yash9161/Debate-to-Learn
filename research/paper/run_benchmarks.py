"""Reproduce every number in Section VII of the DeepLearnEdu IEEE paper.

Reads a DeepLearnEdu database READ-ONLY (by default the demo database built by
database/demo/build_demo_db.py) and writes results.json next to this file.

  python research/paper/run_benchmarks.py [--db PATH] [--model models/all-MiniLM-L6-v2] [--out PATH]

Needs requirements.txt plus requirements-research.txt (rank-bm25, scipy).

Benchmarks (label-free, ground truth = the course a query was taken from):
  A  topic -> course: each weekly module is a query; documents are course title + description (outline withheld).
  B  syllabus -> course: even weeks are the query; documents are title + description + odd weeks.
     Also runs the app's own Auto match scoring (backend/ai/course_match.py) and a BM25 + outline-coverage
     reciprocal-rank fusion.
  C  factor influence of the six-factor ranker on the stored student_course_features rows.
Plus the similarity-band check against the stored alignment labels.

Nothing here writes to the database. The student data in the demo database is synthetic; say so when quoting C.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from backend.ai import course_match as cm  # noqa: E402
from backend.ai import features as feat  # noqa: E402
from backend.ai.metrics import majority_label, precision_recall_f1  # noqa: E402
from backend.services.alignment_service import _target_text  # noqa: E402

SEED = 42


def ranks_metrics(order: list[int], target: int, k: int = 5) -> dict:
    r = order.index(target) + 1
    hit = 1.0 if r <= k else 0.0
    return {"rank": r, "rr": 1 / r, "hit5": hit, "p5": hit / k, "ndcg5": 1 / math.log2(r + 1) if r <= k else 0.0}


def summarize(res: dict, ref: str) -> dict:
    from scipy.stats import wilcoxon
    rng = np.random.default_rng(SEED)
    out = {}
    for name, rows in res.items():
        a = {m: np.array([x[m] for x in rows]) for m in ("p5", "hit5", "ndcg5", "rr")}
        idx = rng.integers(0, len(rows), (1000, len(rows)))
        lo, hi = np.percentile(a["ndcg5"][idx].mean(1), [2.5, 97.5])
        row = {m: round(float(v.mean()), 4) for m, v in a.items()}
        row.update(n=len(rows), ndcg_ci=[round(float(lo), 4), round(float(hi), 4)],
                   median_rank=float(np.median([x["rank"] for x in rows])))
        if name != ref:
            row["wilcoxon_p_vs_ref"] = float(wilcoxon([x["rr"] for x in res[ref]], a["rr"]).pvalue)
        out[name] = row
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=str(ROOT / "database" / "demo" / "deeplearnedu-demo.db"))
    ap.add_argument("--model", default=str(ROOT / "models" / "all-MiniLM-L6-v2"))
    ap.add_argument("--out", default=str(Path(__file__).with_name("results.json")))
    args = ap.parse_args(argv)

    from rank_bm25 import BM25Okapi
    from scipy.stats import kendalltau
    from sentence_transformers import SentenceTransformer
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

    conn = sqlite3.connect(f"file:{Path(args.db).as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    courses = [dict(r) for r in conn.execute(
        "SELECT id, title, description, provider FROM nptel_courses WHERE hidden = 0 ORDER BY id")]
    mods: dict[int, list[str]] = defaultdict(list)
    for m in conn.execute("SELECT course_id, title, topics_text FROM nptel_modules ORDER BY course_id, COALESCE(week_no, 999), id"):
        mods[m["course_id"]].append(f"{m['title']}. {m['topics_text']}" if m["topics_text"] else m["title"])
    runs = {r[0]: r[1] for r in conn.execute("SELECT course_id, COUNT(*) FROM nptel_runs GROUP BY course_id")}

    model = SentenceTransformer(args.model, device="cpu")
    enc = lambda t: np.asarray(model.encode(t, batch_size=64, normalize_embeddings=True,  # noqa: E731
                                            show_progress_bar=False), dtype=np.float32)
    tok = lambda s: [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in ENGLISH_STOP_WORDS and len(w) > 1]  # noqa: E731
    order_of = lambda scores, ids: [ids[j] for j in np.argsort(-np.asarray(scores), kind="stable")]  # noqa: E731

    def baselines(queries, ids, docs):
        qt, tg = [q for q, _ in queries], [t for _, t in queries]
        pop = sorted(ids, key=lambda i: (-runs.get(i, 0), i))
        res = {"Popularity": [ranks_metrics(pop, t) for t in tg]}
        v = TfidfVectorizer(stop_words="english", sublinear_tf=True)
        dm = v.fit_transform(docs)
        s = (v.transform(qt) @ dm.T).toarray()
        res["TF-IDF"] = [ranks_metrics(order_of(s[i], ids), t) for i, t in enumerate(tg)]
        bm = BM25Okapi([tok(d) for d in docs], k1=1.5, b=0.75)
        res["BM25"] = [ranks_metrics(order_of(bm.get_scores(tok(q)), ids), t) for q, t in queries]
        t0 = time.time()
        dv, qv = enc(docs), enc(qt)
        secs = time.time() - t0
        s = qv @ dv.T
        res["MiniLM (text)"] = [ranks_metrics(order_of(s[i], ids), t) for i, t in enumerate(tg)]
        return res, secs, bm, qv

    results: dict = {}
    has_text = lambda c, n: c["description"] and len(c["description"]) > 40 and len(mods[c["id"]]) >= n  # noqa: E731

    # ---- A
    el = [c for c in courses if has_text(c, 4)]
    ids = [c["id"] for c in el]
    qs = [(m, c["id"]) for c in el for m in mods[c["id"]]]
    resA, secs, _, _ = baselines(qs, ids, [f"{c['title']}. {c['description']}" for c in el])
    short = {}
    for name in ("TF-IDF", "BM25", "MiniLM (text)"):
        v = [x for x, (q, _) in zip(resA[name], qs) if len(q.split()) <= 8]
        short[name] = {"n": len(v), "hit5": round(float(np.mean([x["hit5"] for x in v])), 4)}
    results["A"] = {"courses": len(el), "providers": sorted({c["provider"] for c in el}), "queries": len(qs),
                    "embed_seconds": round(secs, 1), "summary": summarize(resA, "MiniLM (text)"), "short_queries": short}

    # ---- B
    el = [c for c in courses if has_text(c, 6)]
    ids = [c["id"] for c in el]
    odd = {c["id"]: mods[c["id"]][0::2] for c in el}
    even = {c["id"]: mods[c["id"]][1::2] for c in el}
    qs = [(" ".join(even[c["id"]]), c["id"]) for c in el]
    resB, _, bm, qv = baselines(qs, ids, [f"{c['title']}. {c['description']} " + " ".join(odd[c["id"]]) for c in el])
    desc = enc([f"{c['title']}. {c['description']}" for c in el])
    weeks = {c["id"]: enc(odd[c["id"]]) for c in el}
    out_o, out_m, out_f = [], [], []
    for i, c in enumerate(el):
        tv = enc(even[c["id"]])
        o = np.array([cm.outline_coverage(tv, weeks[d["id"]])[0] for d in el])
        m = [cm.combine({"text": float(desc[j] @ qv[i]), "outline": o[j], "image": None},
                        {"text": 0.3, "outline": 0.6, "image": 0.1}) for j in range(len(el))]
        b = bm.get_scores(tok(qs[i][0]))
        rb = np.empty(len(ids)); rb[np.argsort(-b, kind="stable")] = np.arange(1, len(ids) + 1)
        ro = np.empty(len(ids)); ro[np.argsort(-o, kind="stable")] = np.arange(1, len(ids) + 1)
        out_o.append(ranks_metrics(order_of(o, ids), c["id"]))
        out_m.append(ranks_metrics(order_of(m, ids), c["id"]))
        out_f.append(ranks_metrics(order_of(1 / (60 + rb) + 1 / (60 + ro), ids), c["id"]))
    resB.update({"MiniLM outline coverage": out_o, "Auto match (text+outline)": out_m, "RRF (BM25, outline)": out_f})
    results["B"] = {"courses": len(el), "queries": len(qs), "summary": summarize(resB, "Auto match (text+outline)")}

    # ---- C factor influence
    w = {k: float(json.loads(conn.execute("SELECT value_json FROM config_settings WHERE key = ?",
                                          (f"v2.weight.{k}",)).fetchone()[0])) for k in feat.FEATURES}
    groups: dict = defaultdict(list)
    for r in conn.execute("SELECT student_id, course_id, nptel_course_id, features_json FROM student_course_features"):
        groups[(r[0], r[1])].append((r[2], json.loads(r[3])))

    def rank(g, wt):
        sc = [(feat.day_one(f, wt)[0], nid) for nid, f in g]
        return [nid for s, nid in sorted(sc, key=lambda x: (-(x[0] if x[0] is not None else -1), x[1]))]

    multi = [g for g in groups.values() if len(g) >= 2]
    infl = {}
    for k in feat.FEATURES:
        w2 = {**w, k: 0.0}
        changed, taus = 0, []
        for g in multi:
            a, b = rank(g, w), rank(g, w2)
            changed += a[0] != b[0]
            if len(g) >= 3:
                pa = {n: i for i, n in enumerate(a)}
                t = kendalltau([pa[n] for n in b], list(range(len(b)))).statistic
                if not np.isnan(t):
                    taus.append(t)
        infl[k] = {"available_share": round(float(np.mean([f[k] is not None for g in groups.values() for _, f in g])), 4),
                   "top1_changed_share": round(changed / len(multi), 4) if multi else None,
                   "mean_kendall_tau": round(float(np.mean(taus)), 4) if taus else None}
    conf = [r[0] for r in conn.execute("SELECT confidence FROM recommendations_v2")]
    compl = [r[0] for r in conn.execute("SELECT completeness FROM student_course_features")]
    results["C"] = {"weights": w, "queries": len(multi), "candidates": sum(len(g) for g in groups.values()),
                    "influence": infl, "mean_completeness": round(float(np.mean(compl)), 4) if compl else None,
                    "confidence": {"mean": round(float(np.mean(conf)), 2), "min": min(conf), "max": max(conf)} if conf else None}

    # ---- similarity bands vs stored labels (synthetic in the demo database)
    thr = conn.execute("SELECT strong, partial, weak FROM similarity_thresholds WHERE active = 1").fetchone()
    grouped: dict = defaultdict(list)
    for r in conn.execute("SELECT topic_id, target_type, target_id, label FROM alignment_labels"):
        grouped[(r[0], r[1], r[2])].append(r[3])
    topic = {r[0]: r[1] for r in conn.execute("SELECT id, text FROM topics")}
    mod = {r[0]: r for r in conn.execute("SELECT id, title, topics_text FROM nptel_modules")}
    crs = {r[0]: r for r in conn.execute("SELECT id, title, description FROM nptel_courses")}
    pairs = []
    for (tid, ttype, xid), labels in grouped.items():
        lab = majority_label(labels)
        tgt = (mod if ttype == "nptel_module" else crs).get(xid)
        if lab is None or tid not in topic or tgt is None:
            continue
        text = _target_text(ttype, tgt)
        pairs.append((topic[tid], text, lab in ("match", "partial")))
    if pairs and thr is not None:
        s = (enc([p[0] for p in pairs]) * enc([p[1] for p in pairs])).sum(1)
        results["bands"] = {"n": len(pairs), "positives": sum(p[2] for p in pairs),
                            **{b: precision_recall_f1([(float(x), p[2]) for x, p in zip(s, pairs)], thr[b])
                               for b in ("strong", "partial", "weak")}}

    Path(args.out).write_text(json.dumps(results, indent=1), encoding="utf-8")
    print(json.dumps({k: (v.get("summary") if isinstance(v, dict) and "summary" in v else v) for k, v in results.items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
