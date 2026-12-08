# Phases

There are 15 phases, numbered **P0–P14**. P0 is requirements and architecture (this phase); P1 is the database. See `ASSUMPTIONS.md` A-01 for the numbering.

**Rules for every phase:**
- Before starting, restate the scope, files, dependencies and acceptance criteria.
- After finishing: run pytest and show the output, check the logs, verify the DB, check frontend↔backend integration, update STATUS.md and list incomplete items.
- **Wait for your confirmation before starting the next phase.**

---

## P0: Requirements and architecture (current)
- **Scope:** analyse the synopsis; produce the traceability matrix, checklist, dependencies, open questions, architecture and phase plan.
- **Files:** `docs/SYNOPSIS_ANALYSIS.md`, `TRACEABILITY_MATRIX.md`, `FEATURE_CHECKLIST.md`, `DEPENDENCIES.md`, `OPEN_QUESTIONS.md`, `ARCHITECTURE.md`, `PHASES.md`, `suggestions.md`, `STATUS.md`, `ASSUMPTIONS.md`.
- **Dependencies:** none.
- **Acceptance:** every synopsis statement maps to at least one requirement ID; open questions are listed with defaults; you approve.
- **Tests:** none (no code).

## P1: Database foundation and project skeleton
- **Scope:**
  - Folder structure, `requirements.txt`, `.env.example`, `.gitignore`.
  - `schema.sql` covering all tables in ARCHITECTURE §6–7.
  - Connection factory (FK ON, WAL, busy_timeout), transaction helper, migration runner.
  - `init_db.py`.
  - Sample seed script (`is_sample=1`).
  - Minimal Flask app factory with a `/api/health` endpoint.
- **Files:** `backend/app.py`, `config.py`, `backend/database/db.py`, `database/schema.sql`, `database/init_db.py`, `database/migrations/001_initial.sql`, `database/seed_sample_data.py`, `run.py`, `backend/tests/test_db.py`.
- **Dependencies:** P0, Q-16 (libraries), Q-17 (git).
- **Acceptance:**
  - `python database/init_db.py` creates the DB from scratch, and running it again does not damage it.
  - PRAGMAs are verified.
  - FK violations are rejected.
  - The seed can be loaded and removed.
  - `/api/health` reports the DB state.
- **Tests:** schema creation; PRAGMA values; FK enforcement; migration runs once; seed rows all have `is_sample=1`; empty-DB health check.

## P2: Authentication, roles and security baseline
- **Scope:**
  - Login and logout, password hashing, sessions and cookie flags.
  - CSRF, login rate limit, role decorators, activity log.
  - Central error handler.
  - First-admin creation command (no hardcoded password).
  - `login.html`.
- **Files:** `backend/routes/auth.py`, `backend/services/auth_service.py`, `backend/utils/security.py`, `backend/utils/errors.py`, `backend/services/audit_service.py`, `database/create_admin.py`, `frontend/login.html`, `frontend/js/api.js`, `backend/tests/test_auth.py`.
- **Dependencies:** P1.
- **Acceptance:**
  - The three roles reach only their own routes.
  - A request that changes state without a CSRF token gets 403.
  - The 6th failed login within the window is blocked.
  - Errors show no stack trace.
  - Every login is logged.
- **Tests:** good and bad login; lockout; CSRF missing or invalid; role matrix (every protected route × every role); session fixation (session cleared on login); generic error body.

## P3: Academic data
- **Scope:**
  - CRUD for departments, programs, periods, courses, faculty profiles, students, enrolments and grades.
  - Grade-point table and CGPA computation (Q-03).
  - CSV import with preview and per-row errors.
  - Faculty teaching needs.
  - Admin pages.
- **Files:** `routes/admin.py`, `routes/faculty.py`, `services/academic_service.py`, `models/academic.py`, `utils/validation.py`, `frontend/admin/*.html`, `frontend/js/admin.js`, `tests/test_academic.py`, `tests/test_imports.py`.
- **Dependencies:** P2, Q-03, Q-06.
- **Acceptance:**
  - Imports reject bad rows with reasons and write nothing on error (transaction).
  - CGPA matches hand-computed fixtures.
  - The UI lists real DB rows.
- **Tests:** empty CSV, wrong headers, duplicate roll numbers, invalid grade, FK to a missing course, CGPA edge cases (0 credits, F grades), authorization.

## P4: Syllabus management and PDF extraction
- **Scope:**
  - Versioned syllabi (immutable once approved).
  - PDF upload with magic-byte check, size limit and safe filename.
  - PyMuPDF extraction into **draft** topics; extraction failures are reported.
  - Faculty review and edit screen; approval.
  - Manual entry.
  - Learning outcomes (COs) and topic↔CO links.
- **Files:** `routes/syllabus.py`, `services/syllabus_service.py`, `services/pdf_service.py`, `utils/files.py`, `models/syllabus.py`, `frontend/faculty/syllabus*.html`, `tests/test_pdf.py`, `tests/test_syllabus.py`, `tests/fixtures/*.pdf`.
- **Dependencies:** P3, Q-04, Q-09.
- **Acceptance:**
  - A non-PDF file renamed to `.pdf` is rejected.
  - A scanned or empty PDF shows "no extractable text".
  - Draft topics never appear in alignment inputs.
  - Editing an approved version is refused (a new version is created instead).
- **Tests:** magic bytes, oversize file, path traversal in the filename, encrypted PDF, empty PDF, approve flow, immutability, authorization.

## P5: NPTEL data
- **Scope:**
  - Manual CRUD and CSV/Excel import for NPTEL courses and modules.
  - Preview, validation, `last_verified_date` and verified/sample flags.
  - A freshness indicator.
- **Files:** `routes/nptel.py`, `services/nptel_import_service.py`, `models/nptel.py`, `frontend/admin/nptel.html`, `tests/test_nptel_import.py`, `database/templates/nptel_import_template.csv`.
- **Dependencies:** P2, Q-05.
- **Acceptance:**
  - The import template round-trips.
  - Invalid rows are reported.
  - Nothing is created without a source.
  - Stale records (older than the configured age) are flagged.
- **Tests:** CSV and XLSX imports, missing columns, bad dates, duplicates (upsert rules), empty file, authorization.

## P6: Semantic matching
- **Scope:**
  - Embedder with local model, offline fallback and status endpoint.
  - Embedding cache.
  - Cosine alignment between approved topics and NPTEL modules and courses.
  - Configurable thresholds and bands.
  - Faculty labelling UI.
  - P/R/F1 calculation against labels.
- **Files:** `ai/embedder.py`, `ai/similarity.py`, `services/alignment_service.py`, `routes/alignment.py`, `ai/metrics.py` (alignment part), `frontend/faculty/alignment.html`, `docs/OFFLINE_MODEL.md`, `tests/test_similarity.py`, `tests/test_embedder_fallback.py`.
- **Dependencies:** P4, P5, Q-08.
- **Acceptance:**
  - With the model missing, the endpoint returns a clear 503 and the rest of the app works.
  - Bands follow the configured thresholds.
  - P/R/F1 match a hand-computed fixture.
  - The UI says "similarity = evidence, not equivalence".
- **Tests:** a fake embedder (deterministic vectors) for unit tests; one optional integration test with the real model (skipped if absent); threshold edge values; empty topic set.

## P7: Competency assessment
- **Scope:**
  - Topic evidence import (Q-02).
  - Mastery per student per topic.
  - "Insufficient evidence" state.
  - Gap list per student against the curriculum.
- **Files:** `ai/competency.py`, `services/competency_service.py`, `routes/evidence.py`, `tests/test_competency.py`.
- **Dependencies:** P3, P4, Q-02, Q-09.
- **Acceptance:**
  - A student with only CGPA shows "Insufficient evidence" on every topic.
  - Mastery matches the fixtures.
  - Gaps come only from topics with evidence below the threshold.
- **Tests:** no evidence, partial evidence, score > max (rejected), unknown topic id, authorization (a student can see only themselves).

## P8: Recommendation engine
- **Scope:**
  - Candidate generation from alignments to gap topics.
  - Factors: coverage, prerequisite fit, redundancy penalty, availability, freshness, faculty priority.
  - Configurable weight sets.
  - Prerequisite subgraph (NetworkX) with cycle and missing-data checks.
  - Recommendation runs stored with factor values.
- **Files:** `ai/ranking.py`, `ai/kg_builder.py` (prerequisite part), `services/recommendation_service.py`, `routes/recommendations.py`, `routes/prerequisites.py`, `tests/test_ranking.py`, `tests/test_prereq_graph.py`.
- **Dependencies:** P5, P6, P7.
- **Acceptance:**
  - Scores are reproducible from the stored factors and weights.
  - A cycle is reported and never silently broken.
  - Nothing is recommended when there are no gaps or no evidence, and the reason is stated.
  - The label "score" never says "probability".
- **Tests:** weights summing and normalising, zero weights, cycles, missing prerequisites, no NPTEL data, ties.

## P9: Learning paths and the full Knowledge Graph
- **Scope:**
  - Full KG build (all node and edge types).
  - Topologically ordered learning paths that respect availability.
  - KG API.
  - Optional visualization (the library needs approval).
- **Files:** `ai/kg_builder.py`, `ai/paths.py`, `services/path_service.py`, `routes/kg.py`, `frontend/faculty/kg.html`, `tests/test_paths.py`, `tests/test_kg.py`.
- **Dependencies:** P8, Q-16.
- **Acceptance:**
  - The graph's node and edge counts match the DB.
  - Every generated path is feasible, or its infeasibility is explained.
  - The path updates after the data changes.
- **Tests:** DAG ordering, unavailable course, unmet external prerequisite, empty graph.

## P10: Explainability and Honours
- **Scope:**
  - Explainer from the stored factors (matched and unmatched topics, gaps addressed, prerequisite fit, availability, weight breakdown, freshness).
  - Heuristic confidence and uncertainty flags.
  - "Why not" explanations.
  - Honours rules engine with placeholder rules.
- **Files:** `ai/explainer.py`, `ai/confidence.py`, `services/honours_service.py`, `routes/honours.py`, `tests/test_explainer.py`, `tests/test_honours.py`.
- **Dependencies:** P8, P9, P3, Q-01, Q-11.
- **Acceptance:**
  - Every number in an explanation matches a stored value; this is checked by a test.
  - When rules are unconfirmed, Honours shows "Awaiting institutional confirmation" and no verdict.
  - Incomplete data raises uncertainty flags.
- **Tests:** explanation consistency, missing evidence, placeholder rules, a confirmed rule set fixture, rule operators.

## P11: Dashboards
- **Scope:**
  - Student, faculty and admin dashboards (Bootstrap + Chart.js), all values from the API.
  - SAMPLE DATA badges.
  - Empty states.
- **Files:** `frontend/student/*.html`, `frontend/faculty/*.html`, `frontend/admin/*.html`, `frontend/js/*.js`, `frontend/css/app.css`, `routes/dashboard.py`, `tests/test_dashboard_api.py`.
- **Dependencies:** P3–P10.
- **Acceptance:**
  - No hardcoded numbers; checked by a grep for literals in the JS plus a review.
  - Every button has a working handler.
  - An empty DB shows empty states, not errors.
- **Tests:** dashboard API on an empty DB, on sample data, and per role; a manual UI checklist.

## P12: Feedback and curriculum comparison
- **Scope:**
  - Faculty accept, reject and correct with a reason.
  - Feedback storage.
  - Feedback-based re-weighting gated by the minimum sample size (Q-13).
  - Curriculum version diff (topics and alignments) across periods.
- **Files:** `services/feedback_service.py`, `ai/feedback_learning.py`, `services/curriculum_compare_service.py`, `routes/feedback.py`, `routes/curriculum.py`, `frontend/faculty/review.html`, `frontend/faculty/compare.html`, `tests/test_feedback.py`, `tests/test_compare.py`.
- **Dependencies:** P8, P10, P4.
- **Acceptance:**
  - Below the minimum N, no weights change and the UI says "stored for evaluation".
  - Above N, a new weight set is created, the change is logged and can be reverted.
  - The comparison never modifies either version.
- **Tests:** N−1 and N boundary, all-reject, conflicting feedback, comparing identical versions, comparing a course with no version.

## P13: Integration, evaluation, security hardening, docs
- **Scope:**
  - Evaluation report (P/R/F1, P@K, NDCG@K, path feasibility, explanation rating, agreement κ) with sample sizes.
  - End-to-end tests.
  - Security review against the checklist.
  - README, user guide and API docs.
- **Files:** `services/evaluation_service.py`, `ai/metrics.py`, `routes/evaluation.py`, `tests/test_e2e.py`, `tests/test_metrics.py`, `docs/USER_GUIDE.md`, `docs/API.md`, `docs/SECURITY_REVIEW.md`.
- **Dependencies:** all of P1–P12.
- **Acceptance:**
  - Metrics match textbook fixtures.
  - The full test suite is green.
  - The security checklist items are verified.
  - STATUS.md is accurate.
- **Tests:** metric fixtures (known NDCG values), the end-to-end demo script, an authorization sweep.

## P14: Windows deployment
- **Scope:**
  - `run.bat` (Python version check, venv, pip install, init DB, start).
  - Offline install bundle instructions (wheels + model).
  - Clean-PC install test.
  - Demo script.
- **Files:** `run.bat`, `run.py`, `README.md`, `docs/INSTALL_WINDOWS.md`, `docs/OFFLINE_MODEL.md`, `docs/DEMO_SCRIPT.md`.
- **Dependencies:** P13, Q-07, Q-08.
- **Acceptance:**
  - On a fresh Windows PC with only Python installed, `run.bat` brings the app up.
  - The offline path works with the network disabled.
  - No absolute paths in the repo.
- **Tests:** a grep for absolute paths; a fresh-venv install log; a smoke test script.
