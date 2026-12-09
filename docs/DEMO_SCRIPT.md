# Demo script (about 15 minutes)

A walk-through for the project review. It uses the SAMPLE data, so every screen shows the SAMPLE DATA badge. Say so at the start: the sample records are fictional and only show that the features work.

## Before the demo (once, the day before)

1. Run `run.bat test`: it should end with "N of N checks passed".
2. Make sure the embedding model is installed (`run.bat` prints "Embedding model: installed"). Otherwise follow `docs/OFFLINE_MODEL.md`.
3. Load the sample data if it is not there: set `SAMPLE_USER_PASSWORD` in `.env`, then run `.venv\Scripts\python.exe database\seed_sample_data.py`.
4. As `sample_faculty1`, open **NPTEL matching** and run matching for SMP201 once, then generate recommendations for Sample Student 1 on **Recommendations**. This avoids waiting for the model during the demo.
5. Start the app with `run.bat` and keep the window open.

Accounts: `sample_admin`, `sample_faculty1`, `sample_faculty2`, `sample_student1` … `sample_student3`, all with the password from `.env`.

## 1. The problem and the architecture (1 min)

Landing page: show the live system status (schema version, foreign keys, WAL, sample data present). Points to make:
- It runs locally: Flask, SQLite and a local sentence-transformers model.
- No paid APIs, and no data leaves the PC.

## 2. Admin (2 min) — `sample_admin`

- **Dashboard:** every number comes from database queries; "Show the numbers" gives the table behind each chart.
- **NPTEL courses:** data comes from manual entry or import only, each course with a verification date; stale and sample records are marked.
- **Honours rules:** the placeholder is "Awaiting institutional confirmation". The system never invents eligibility thresholds.
- **Activity log:** every action is recorded.

## 3. Faculty: syllabus to matching (3 min) — `sample_faculty1`

- **Syllabi:** an uploaded PDF becomes a *draft*. Faculty review it against the extracted text, then approve. Approved versions are immutable.
- **NPTEL matching:** the top matches per topic with similarity and a strong/partial/weak band. Similarity is evidence, not proof, and the thresholds are marked "uncalibrated" until faculty labels exist. Label one match to show how ground truth is collected.
- **Compare versions:** compare two versions of SMP201 to show added, removed, reworded and moved topics, and mapping changes. Use **Revise** first if only one version exists.

## 4. Competency and recommendations (4 min)

- **Competency:** mastery comes only from topic-level assessments. Topics without assessments show "Insufficient evidence", never a guess from CGPA.
- **Recommendations** (Sample Student 1):
  - The score is a heuristic ranking, not a probability.
  - Open **Explain this recommendation**: the explanation covers the matched gaps with similarities, the weight breakdown, a confidence score with its six components, and the uncertainty flags (no run dates, sample NPTEL data).
  - **Why not?** for another course.
- **Learning path:** prerequisite order, with unknown dates flagged.
- **Faculty feedback:** accept the course, with an optional reason. The note shows that feedback is stored for evaluation only until an admin enables weight updates and enough feedback exists.

## 5. Student view (2 min) — `sample_student1`

- Dashboard cards and charts.
- The explanation, and the 1–5 rating of how useful it was.
- The Honours result, rule by rule, and advisory only.

## 6. Evaluation and honesty (2 min) — back as admin

- **Evaluation:** every metric shows its sample size, and P@K, NDCG@K, kappa and the mean rating are withheld below 10 judgements. The metric code is verified against textbook values (NDCG 0.961, kappa 0.4) in the test suite.
- **Matching & model:** feedback-based weight updates are off by default, bounded at ±20% per update, logged, and reversible with **Activate** on an earlier set.

## Likely questions

| Question | Short answer |
|---|---|
| Is the score a probability? | No: it is a weighted sum of factors with admin-set weights, shown with its breakdown. |
| How accurate is the matching? | It is measured by P/R/F1 against faculty labels; the report withholds the numbers until 20 labelled pairs exist. |
| Does it learn from feedback? | Only when enabled, with at least 30 validated records (configurable) that include both accepts and rejects. Each update is bounded, logged and reversible, and is tested in `test_feedback.py`. |
| What if the model is missing? | Matching shows a clear error with the offline install steps; everything else keeps working. |
| Where do the Honours rules come from? | From the institution's document, entered by an admin. Until then the result is "Awaiting institutional confirmation". |
| How is it tested? | Run `.venv\Scripts\python.exe -m pytest -q`. It includes end-to-end, authorization-sweep and metric-fixture tests; the current count is in `docs/STATUS.md`. |
