# Feature Checklist

Each item links to a requirement ID in `TRACEABILITY_MATRIX.md`. Items marked **(I)** are inferred and need confirmation; items marked **(Q-nn)** depend on an open question.

Nothing is ticked yet. An item is ticked only when it meets the Definition of Done in `CLAUDE.md`.

## Student
- [x] Log in and out; change own password (BRF-04, BRF-05) — P2
- [x] View profile: department, semester, program (SYN-05) — P3
- [x] View academic records: courses, grades, CGPA. The CGPA formula is per Q-03 (SYN-05) — P3
- [x] View topic-level competency status, or "Insufficient evidence" (SYN-14, BRF-11) — P7
- [x] View the list of competency gaps (SYN-14) — P7
- [x] View recommended NPTEL courses with a heuristic confidence score (SYN-16, SYN-18) — P8/P10
- [x] View the explanation for each recommendation: factors, weight breakdown, data freshness, uncertainty (SYN-19, SYN-20, BRF-13) — P10
- [x] View the "why not recommended" explanation for any other NPTEL course (SYN-19) — P10
- [x] View a learning path in prerequisite order (SYN-17) — P9
- [x] View the Honours eligibility recommendation, rule by rule, with an "Awaiting institutional confirmation" note while the rules are placeholders (SYN-11, BRF-14) — P10
- [x] View a dashboard: CGPA, gaps, recommendations, Honours and path at a glance, with charts (SYN-10) — P11
- [ ] See the "SAMPLE DATA" badge wherever sample records are shown (BRF-07)
- [x] (I) Rate explanation quality (1–5), used for the SYN-27 metric — P13

## Faculty
- [x] Log in and out (BRF-04) — P2
- [x] Manage own profile: expertise, courses taught (SYN-01) — P3
- [x] Record teaching needs: topics or courses wanting NPTEL support (SYN-09) (Q-12) — P3
- [x] Upload a syllabus PDF, validated for type, magic bytes and size (SYN-03, BRF-06) — P4
- [x] Review the extracted draft topics: edit, add, delete, then **approve** (BRF-09) — P4
- [x] See a clear error when extraction fails, with manual topic entry as the fallback (BRF-09) — P4
- [x] Enter a syllabus manually, without a PDF (SYN-03) — P4
- [x] Manage learning outcomes (COs) per course version (SYN-04) — P4
- [x] Enter or import topic-level assessment evidence for students (SYN-05) (Q-02) — P7
- [x] View topic↔NPTEL alignments with similarity score and strong/partial/weak band (SYN-12) — P6
- [x] Label alignments as correct or incorrect; these labels form the evaluation set (BRF-10, SYN-24) — P6
- [x] Define prerequisite edges between courses and topics, with warnings for cycles and missing data (SYN-21, BRF-17) — P8
- [x] Review student recommendations: **accept / reject / correct**, with a reason (SYN-22) — P12
- [x] Compare curriculum versions across academic periods (SYN-13) — P12
- [x] View the class gap summary (I) — P7
- [x] View a dashboard: courses, class competency chart, most common gaps, labels and flags (SYN-10, I) — P11

## Admin
- [x] Manage users: create, deactivate, reset password, assign role (BRF-22) — P3
- [x] Manage departments, programs, semesters and academic periods (SYN-02) (Q-06) — P3
- [x] Import NPTEL courses and modules from CSV/Excel, preview them, and see per-row validation errors (SYN-06, BRF-08) — P5
- [x] Add and edit NPTEL courses manually, including `last_verified_date` and the verified/sample flag (BRF-08) — P5
- [x] Import students, courses and grades from CSV (SYN-05) (I) — P3
- [x] Configure similarity thresholds (BRF-10) — P6
- [x] Configure recommendation weights (BRF-12) — P8
- [x] Configure Honours rules, with a status per rule (BRF-14) — P10
- [x] Configure the feedback-learning switch and minimum sample size (BRF-15) — P12
- [x] View the activity/audit log (BRF-06) — P2
- [x] View a system dashboard: users, data, freshness, evidence, runs, paths, matching, Honours, 14-day activity (BRF-19, I) — P11
- [x] Check model status: loaded, missing, offline-install instructions (BRF-18) — P6
- [x] Run the evaluation report: P/R/F1, P@K, NDCG@K, path feasibility, agreement (SYN-24…28) — P13
- [ ] Load or clear sample (seed) data (BRF-07)

## AI engine
- [x] Load all-MiniLM-L6-v2 from local `models/`, with a one-time download fallback (BRF-18) — P6
- [x] Cache embeddings in SQLite, keyed by model and text hash (I) — P6
- [x] Use cosine similarity between approved topics and NPTEL modules or courses (SYN-12) — P6
- [x] Assign strong/partial/weak bands from configurable thresholds (BRF-10) — P6
- [x] Compute competency per student per topic from evidence, or return "Insufficient evidence" (SYN-14, BRF-11) — P7
- [x] Score candidate courses on coverage of gaps, prerequisite fit, redundancy penalty, availability and freshness, with configurable weights (SYN-15, BRF-12) — P8
- [x] Compute a confidence score from data completeness, similarity strength and evidence count. It is heuristic (SYN-18) (Q-11) — P10
- [x] Generate explanations from stored factor values only, never free text from an LLM (SYN-19, BRF-13) — P10
- [x] Explain why a course was not recommended (SYN-19) — P10
- [x] Re-weight from feedback once the minimum sample size is met, with tests (SYN-23, BRF-15) (Q-13) — P12
- [x] Run the evaluation metric functions (SYN-24…28) — P13 (textbook fixtures in `test_metrics.py`)

## Knowledge graph
- [x] Node and edge tables in SQLite (see `ARCHITECTURE.md` §6) (SYN-07) — P9
- [x] Build a NetworkX DiGraph from the DB (SYN-07, SYN-08) — P9
- [x] Detect cycles in prerequisite edges and report them (BRF-17) — P8
- [x] Detect missing prerequisite data: course has no prerequisite info, or an NPTEL prerequisite is not mapped (BRF-17) — P8
- [x] Order learning paths topologically (SYN-17) — P9
- [x] Graph visualization in the UI (I). Needs a library; ask before adding it (BRF-01) — P9 (plain SVG explorer, no library)
- [x] Temporal diff between two curriculum versions (SYN-13) — P12 (comparison of stored versions; no graph-level time series)

## Security
- [x] Password hashing (werkzeug) (BRF-05) — P2
- [x] Session cookies: HttpOnly, SameSite=Lax; Secure when served over HTTPS (BRF-06) — P2
- [x] CSRF token on all state-changing requests (BRF-06) — P2
- [x] Role decorators on every route, with tests (BRF-04) — P2
- [x] Login rate limit (BRF-06) — P2
- [x] Server-side input validation (BRF-06) — P2–P13, reviewed in `SECURITY_REVIEW.md`
- [x] Uploads: `secure_filename`, `%PDF-` magic bytes, size limit, storage outside static paths (BRF-06) — P4
- [x] Activity logging (BRF-06) — P2–P13, reviewed in `SECURITY_REVIEW.md`
- [x] Generic error pages and JSON errors, with no stack traces shown (BRF-06) — P2
- [x] Secrets in `.env`; `.env.example` committed (BRF-05) — P2

## Portability
- [x] `requirements.txt` with pinned versions; CPU-only torch instructions (BRF-03) — P14, plus full `requirements-lock.txt`
- [x] `run.bat`: creates the venv if missing, installs, initializes the DB, starts the server (BRF-03) — P14
- [x] `run.py` cross-platform entry point (BRF-21) — P1/P14
- [x] Relative paths only; no machine-specific paths (BRF-03) — P14 (`test_portability.py`)
- [x] Offline model install documented (`models/` folder) (BRF-18) — P6
- [x] README install guide for a clean Windows PC (BRF-03) — P14 (`docs/INSTALL_WINDOWS.md`)
- [ ] Fresh-machine install test (P14) — fresh-copy test on the development PC passed; a second clean PC still to be tried
