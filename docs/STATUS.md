# Status

Last updated: 2026-12-09, end of **Phase 15 (course catalogue collection, user-requested)**. All planned phases are done; see the open items under each requirement.

**2026-12-15, master plan phase A (cleanup):** the v1 recommendation engine, v1 feedback learning and the LightGBM learned ranker were removed; every v1 record is kept in `legacy_*` tables (migration 027). The learning path was rebuilt on the v2 courses. Requirements that depended on v1 and are not yet rebuilt on v2 are marked below: SYN-19 "why not", SYN-22, SYN-23, SYN-25, SYN-27, SYN-28, BRF-13. Test run on Linux (cloud), Python 3.13: **638 passed, 7 skipped, 1 failed**; the failure is `test_real_embedder_reports_missing_model`, which needs the `sentence-transformers` package, which could not be installed there (the PyTorch download host is blocked). It failed the same way on `develop` before this change.

Test run: `.venv\Scripts\python.exe -m pytest -q` → **472 passed** (includes `node --check` of every frontend script) (includes one integration test with the real all-MiniLM-L6-v2 model; it is skipped automatically if the model is not installed) (Python 3.13.7, SQLite 3.50.4).

Fresh-copy install test (P14), on the development PC:
- Copied only the files git delivers (no `.venv`, `.env`, database or model) into a new folder whose path contains spaces.
- `run.bat setup`: created `.venv` with Python 3.13, installed all 66 locked packages, created `.env` with a new random key, applied all 13 migrations. Took 9.4 minutes; pip reused wheels cached on this PC, so a first download on a new PC will take longer (not measured).
- `run.bat test` without the model and with downloads off: 14 of 14 checks passed, matching reported "Embedding model unavailable … downloading is turned off".
- `run.bat test` after copying the model folder by hand (offline method), downloads still off: 16 of 16 checks passed (matching, recommendations, explanation).
- The server started from the fresh copy and answered `/api/health` (status ok) and `/login.html` (200).
- **Not done:** an install on a second, clean PC. The presentation PC runs Python 3.13 (confirmed by the user), the version tested here; Python 3.12 is supported by the pins but was not run.

Manual browser check (P13), 1280×900, nothing written to the real data:
- Migration 013 applied to the real database (backup taken first).
- Admin "Evaluation" page: matching 1 labelled pair (minimum 20), thresholds uncalibrated; ranking, explanation quality and agreement all show "Insufficient data" with their sample sizes (0); path feasibility shows 1 non-empty path, 100% feasible incl. unknowns. Sample-data warning shown.
- Student explanation: the "How useful was this explanation?" box appears; saving without a rating shows "Rating is required." and nothing is stored.
- No server or console errors.

Manual browser check (P12), 1280×900, nothing written to the real data:
- Migration 012 applied to the real database (backup taken first); the existing data, including the user-created version "r", is unchanged.
- Compare page (sample_faculty1), SMP201 SAMPLE-R2025-v1 → r: 7 unchanged, 0 moved/reworded/added/removed, outcomes unchanged; "Version r has not been matched with NPTEL, so mapping changes cannot be shown for it."
- Recommendations page: the feedback panel shows on each recommended course; "Better course" appears only for Correct; saving a correction without a reason shows "Give a reason…" and nothing is stored (feedback total still 0); the "stored for evaluation only … switched off" note is shown.
- Admin "Matching & model": the feedback panel shows 0 records, the switch is off, the minimum is 30, and "Create weight set from feedback" is disabled; each inactive weight set gets an "Activate" button.
- Fixed: a stray "null" text in the admin feedback panel.
- No server or console errors.

Manual browser check (P11), 1280×900:
- sample_student1: CGPA 8.00, 2 topic gaps (2 met, 3 without evidence), 1 recommended course (confidence 43/100), Honours "Not determined", path "Feasible with unknowns (outdated)". Evidence coverage 57% (4 of 7 topics). The figures match the detail sections below the dashboard.
- sample_faculty1: 1 course, 3 enrolments, 2 student-topic gaps, most common gaps "Heaps and priority queues" (30%) and "Stacks and queues" (40%), 1 labelled match, 2 flagged topics.
- sample_admin: 7 users, 3 courses, 3 NPTEL courses, 4 evidence records, syllabus/NPTEL/activity/path charts, the "SAMPLE DATA" note.
- Every chart has a "Show the numbers" table.
- Fixed stale copy on the faculty page: topic flags already feed the faculty-priority factor (since P8).
- No server or console errors.

Manual browser check (P10), real-model data:
- sample_student1 explanation: both gaps with exact similarities (0.90 strong, 0.63 partial), neutral prerequisite fit 0.50, unknown run dates, sample data, 53% redundancy; weight shares add up.
- Confidence 43/100 (low), with components and how to raise it.
- "Why not" for the Relational Databases course: not a candidate; closest gap "Stacks and queues" at 0.33, below weak 0.35.
- Honours: "Cannot be determined … Awaiting institutional confirmation" (placeholder, no rules).
- Admin Honours rules page renders.
- Fixed: the path card now reloads after recommendations are refreshed.
- No server or console errors.

Manual browser check (P9):
- sample_student1 built a path from the real-model recommendations: 1 step, "Feasible with unknowns" (sample run has no dates), shown honestly.
- Faculty knowledge graph: "Counts match the database" (49 nodes, 81 edges); focusing "Heaps and priority queues" draws its version, CO2, student evidence and NPTEL alignments (0.63, 0.61).
- Bug found and fixed: a JS syntax error blanked the KG page. A new test now runs `node --check` on all frontend scripts and checks that every script tag points to a real file.
- No server errors.

Manual browser check (P8), real-model matching from P6:
- sample_student1 generated recommendations. #1 was "SAMPLE – Data Structures Primer", addressing both gaps: Stacks and queues (40%) matched "Stacks, queues and deques" at 0.90 strong; Heaps (30%) matched "Heaps" at 0.63 partial.
- Uncertainty shown: no prerequisite data, unknown availability, sample data, single-assessment gaps.
- Score 0.50, labelled heuristic.
- No server errors.

Manual browser check (P7):
- Student page: 7 topics, 2 met, 2 gaps (lowest first), 3 "Insufficient evidence" with no score.
- Faculty class summary matches the student view.
- A CO2 score of 12/20 entered through the form was applied to its 3 linked topics as 60% "via CO2", then deleted.
- Bug found and fixed: the class summary picked a newer approved copy without evidence. It now uses the same rule as the student view, plus a version selector (regression test added).
- No server errors.

Manual browser check (P6), with the real model:
- As sample_faculty1, matched the approved sample syllabus. First run ≈18 s, mostly loading PyTorch.
- Correct pairs scored 0.84–0.90 (strong) and unrelated ones ≈0.24–0.33 (none); e.g. "Stacks and queues" ↔ "Heaps" 0.47 (weak).
- Label set and removed.
- Your non-sample approved version "r" was refused (no real NPTEL data; sample NPTEL never used for real syllabi).
- Admin AI page: model ready, thresholds "uncalibrated", evaluation shows "Insufficient labels" (0 pairs).
- No server errors.

Manual browser check (P5), as sample_admin, nothing written:
- The NPTEL page lists the 3 sample courses with "Sample (not real data)" and "Run dates not recorded" badges.
- The detail view shows runs and modules; a sample course shows "can never be marked verified".
- Import preview of NPTEL courses: a new row passes, and a row trying to update a sample course without the sample flag is rejected on line 3 / is_sample.
- The Excel template downloads (.xlsx).
- The DB is unchanged afterwards; no server errors.

Manual browser check (P4), as sample_faculty2:
- Uploaded a 2-page test PDF; it became a draft with 9 topics, 2 outcomes and the warning "Unit 4 has no topics".
- The PDF's text shows beside the editor.
- An unknown outcome code shows the error "Topic 2: unknown outcome code(s) CO7".
- Saving linked CO1 to topic 1; the original PDF downloads.
- Deleting the draft removed the version and its stored file.
- Approval was not clicked in the real DB (an approved version cannot be deleted); it is covered by tests.
- No server errors.

Manual browser check (P3):
- Institution, students, import, faculty and student pages load real DB rows with SAMPLE DATA badges.
- A duplicate department code (different letter case) is rejected in the form.
- Student record CGPA is 8.00 for an A in a 4-credit course; a student with only an F shows "Not available" plus 1 backlog.
- An import preview with 2 bad rows lists them by line and column, and nothing is written (Import stays disabled).
- The faculty page offers only the 7 approved topics (draft topics hidden).
- A student gets 403 on the student list.
- No server errors.

Manual browser check (P2):
- Failed sign-in shows a generic error.
- Sample admin signs in and lands on the admin page; the SAMPLE DATA badge and the activity log appear.
- Change password with a wrong current password shows the server's error.
- `/student/` redirects the admin to their own page.
- After sign-out, `/admin/` redirects to login and the API returns 401.
- No CSP violations and no server errors.

"Schema ready" means the tables and constraints exist and are tested, but there is no service, API or UI for the feature yet. That still counts as *Not implemented* or *Partially implemented* until the owning phase is done.

## User-requested additions (not in the synopsis)

| ID | Requirement | Status | Notes |
|---|---|---|---|
| USR-01 | Collect NPTEL and free courses from websites, store them, recommend from them (requested 2026-12-09) | Implemented and tested | P15. Sources: **NPTEL** (3,482 courses, weekly outlines, runs) and **MIT OpenCourseWare** (2,585 self-paced courses), the only checked sites whose robots.txt and terms allow it. Not collected: edX and Coursera (terms forbid it), Khan Academy (bot challenge), SWAYAM (terms unreadable). robots.txt obeyed, ≥ 1 s between requests, scheduled refresh (default 7 days) plus "Collect now". Records are unverified with source URL and date ("collected" freshness, below human-verified); hand-entered and CSV records never overwritten. Live check: 3,482 + 15 NPTEL detail pages and 15 OCW pages read with no errors; the full collection was started on the real database on 2026-12-09. Real-data check on a database copy: a real syllabus (stacks/queues, BSTs, graph traversal, hashing) matched against 3,482 collected NPTEL courses in 77 s and gave 5 recommendations. That first check showed title-level mistakes ("Queueing Theory" ranked #1 for "Stacks and queues", similarity 0.65), so matching was changed to use weekly lessons instead of bare titles (A-80). Re-run on a fresh copy (1,404 NPTEL outlines collected, 13,601 weekly modules): all 5 recommendations were data-structures/algorithms courses matched on specific weeks (e.g. week 6 "Stacks, Queues, Heaps, Trees and Graphs", 0.69). Faculty labels and threshold evaluation are still needed before trusting the bands; a first matching run against the full catalogue takes about 6 minutes (cached afterwards). Course pages that NPTEL itself marks "Course description: not available yet" (no details, no lessons) are recorded as read with no data and re-read after `catalog.details_max_age_days`; 4 such pages were found in the first collection. Since 2026-12-15 the collector also keeps NPTEL's new run-code-only courses (`noc27_*`) and reads the announced next run and its exam date (A-96). Tests: `test_catalog.py` (27) |
| USR-02 | Multimodal AI: read each course's introduction video (speech and pictures), uploaded audio, pictures and transcripts, YouTube details and the student's score history, use them in recommendations and explain it in the UI (requested 2026-12-14) | Implemented not fully tested | Migration 018 (`course_media`, `media_segments`, `media_frames`, `multimodal.*` settings). Sources: NPTEL site (course page → first lecture → published MP4, robots.txt checked, first 300 s read), upload (magic bytes checked), YouTube Data API (title/description/thumbnail only, optional key). Speech: faster-whisper base; pictures: CLIP ViT-B/32; both optional and never downloaded during a recommendation run. Recommendations gain an optional "intro video match" factor (weight 0.15) only for courses with analysed media, so other scores are unchanged; falling score history (≥ 3 dated assessments) raises a gap's weight inside that factor by up to 25%. Every recommendation carries a "How the AI decided" list (text, speech, visual, history, records, faculty) shown on the student and faculty pages; admin page *Multimodal AI*. Tests: `test_multimodal.py` (27) with fake speech/image models and a real generated video read through PyAV. Checked in the running app on a fixture database with fake models. **Not yet done:** the real speech and image models (waiting for the user's approval of the new packages), a real NPTEL page from the user's PC, picture-score calibration against faculty labels. |
| USR-03 | College data for v2: 10 faculty, 100 students, 10 NPTEL-based subjects, kept as real data in the main database with a backup first and a reversible seed (requested 2026-12-14) | Implemented and tested | `database/seed_college.py` (`--check`, `--apply`, `--remove`), `backend/services/seed_service.py`, spec `database/seed/college_v2.json`, migration 019 (`seed_batches`, `seed_rows`; approved syllabi of a seeded subject become deletable only while its batch is being removed). Subjects: the college's 6 NPTEL electives MCSE311-323 plus 4 from the same field (A-87); each syllabus is the NPTEL weekly outline already in the catalogue, approved on import; the seed stops if a course or outline is missing. 300 enrolments in a new 2026-27 odd period and about 6,800 weekly quiz marks for weeks 1-8, three topics a week (generated, fixed random seed; later topics stay "insufficient evidence" on purpose). Tests: `test_seed_college.py` (14). Checked on a copy of the real database (see PR). |
| USR-04 | v2: faculty add and describe their courses (description, picture) and **Auto match** them to NPTEL / MIT courses, stored with keep/remove (requested 2026-12-14) | Implemented and tested | Migration 021 (`courses.description`, `courses.image_path`, `course_matches`, `course_match.*` settings). Pages *My courses* (faculty, own courses only) and *Course matching* (admin, every course). Auto match: first pass on title + description over every visible external course, then the approved syllabus topics against the weekly outlines of the 40 closest (weights outline 0.6 / text 0.3 / picture 0.1, renormalised when a part is missing; draft topics never used). Picture compared with analysed video frames and the external title by the image model, only when both exist. Re-running keeps kept/removed decisions; removed courses are not suggested again. Faculty can add a course they teach (created in their department, assigned to them). Tests: `test_course_match.py` (15). Checked in the running app with fake models on a fixture database; **not yet checked with the real MiniLM/CLIP models or the real catalogue**. |
| USR-05 | v2: knowledge base in SQLite + the six "why this course" features per student, subject and matched course, with a day-one ranking (requested 2026-12-14) | Implemented and tested | Migration 022 (`kb_edges`, `student_course_features`, `v2.weight.*`, `v2.cover_threshold`). `backend/services/kb_service.py`, `backend/ai/features.py`, routes `/api/v2/...`. Features are null when their data is missing (no media, no prerequisite edges, no dated history, no weak topics) and the day-one score renormalises over the rest. 2-hop paths come from the KB with NetworkX. "Students and their best-fitting course" table on *My courses* / *Course matching*. The learned LightGBM ranker is a later PR and is not claimed here. Tests: `test_kb_features.py` (12). |
| USR-06 | v2: faculty and admin run recommendations per subject, publish selected or all, rerun (keeps history and decisions) and decline with a reason; filters by subject, faculty, student name, USN and status (requested 2026-12-14) | Implemented and tested | Migration 023 (`recommendations_v2`, `recommendation_events`, one open row per student and subject). `backend/services/v2_recommendation_service.py`, `backend/routes/v2_run.py`. Pages *Run & publish* (faculty) and *Recommendations* (admin), `js/v2-run.js`. Confidence is a data-quality indicator, not a probability. Student accept / request change and the lock are the next PR and are not claimed here. Tests: `test_v2_run.py` (19). |
| USR-07 | v2: student accepts the published course or requests a change with a reason; accepted course locked (only an admin changes it, with a logged reason); faculty Requests tab with "Rerun for this student"; student course detail page (requested 2026-12-14) | Implemented and tested | Migration 024 (`unlocked_by`, lock triggers). Service functions in `backend/services/v2_recommendation_service.py`, routes in `backend/routes/v2_run.py`. Student *Subjects* tab and pop-up (`js/student-v2.js`), `/student/course.html` (`js/v2-course.js`), Requests card and admin *Change course* on the Run & publish / Recommendations pages. Not done: faculty notes and links per course (no field exists yet); the intro video is a link, not embedded (the CSP blocks frames). Tests: `test_v2_accept.py` (14). |
| USR-08 | v2: "why this course" (radar of the six reasons, one sentence each, 2-hop path you → weak topic → week) (requested 2026-12-14). The LightGBM learned ranker of the same request was **removed** on 2026-12-15 (master plan, phase A, approved by Yash) | Implemented and tested | `GET /api/v2/recommendations/<id>/why`; contributions are fixed-weight points. Rows ranked by the old model show the fixed-weight breakdown with a note (`test_v2_why.py`). Old models kept in `legacy_ranker_models`; `lightgbm` removed from the requirements |
| USR-09 | v2: simpler UI (Admin → Advanced holds weights, thresholds, model status and evaluation; faculty home with three cards My courses / Run & publish / Requests; student home with My courses / New recommendation / Why this course) and a commented Jupyter notebook of the pipeline (requested 2026-12-14) | Implemented and tested | `backend/services/advanced_service.py`, `/api/admin/advanced-settings`, `admin/advanced.html`, nav group "Advanced". Cards in `faculty-home.js` and `student-home.js`, all figures from the API. `notebooks/deeplearnedu_multimodal_recommender.ipynb` runs the app's own services on the fictional fixture world in a temporary database and is saved with its outputs. Faculty still keep their Evaluation page, because faculty-labelled examples are a synopsis requirement. Tests: `test_advanced_settings.py` (12), `test_notebook.py` (1). |
| USR-10 | A complete demo data set for presenting every feature, and a guide to the app and the demo (requested 2026-12-15) | Implemented and tested | `database/demo/` (builder, CLI `build` / `check` / `remove`, `--from-real`), `run.bat demo`, `docs/DEMO_GUIDE.md`. Separate database file; the real database path is refused and only read with `--from-real`; rebuilds are identical and back up the previous file; a failed build leaves the previous demo untouched. Real: 532-course NPTEL / MIT OCW snapshot, VTU 2022 CSE courses, VTU grade scale and rules. Synthetic and labelled in the app: people, grades, decisions (A-97). Built through the API as the real users, so the activity log is real. Tests: `test_demo_data.py` (25). Checked by hand on the built demo database: every admin, faculty and student page opened, no console errors or failed API calls. Not checked: `run.bat demo` on Windows, `--from-real` on the real 6,067-course database. Intro-video analysis has no demo data (A-97). |
| USR-11 | Master plan phase A (2026-12-15): remove the v1 engine, v1 feedback learning and the LightGBM ranker; keep every record (`legacy_*` tables, migration 027); move the UI audit screenshots out of the repository (`docs/ui-audit/`) | Implemented and tested | `test_db.py::test_retiring_v1_keeps_every_record` checks every v1 table keeps its rows and foreign keys after the rename. Pages removed: faculty Recommendations (v1). Student page tabs: Overview, Subjects, Record, Topics, Path, Minor Degree |
| USR-12 | Simpler admin side, recommendations by USN and by class, Notifications with tickets for every role (requested 2026-12-15) | Implemented and tested | Menu trimmed (A-99); Course matching is a tab of *Courses* with Auto match → Keep (saved at once), Pick from the list, and Enter by hand (creates the online course, kept, not verified); kept courses listed with Remove and admin "Mark checked". Overview cards say in plain words what each number means. *Recommendations*: Single student (type a USN; name, branch and faculty fill in), Class (year, semester, branch, tick students or All, Run, then Publish per row or Publish selected), By subject. Notifications page for admin and faculty, a section on the student page, and a bell with the unread count; tickets enforced in `notification_service.py` (A-101); migration 028 (`messages`). Tests: `test_notifications.py` (22), `test_cohort.py` (21), 3 new in `test_course_match.py`. Clicked through in the running app on a copy of the demo database with a stand-in text model (the real model cannot be installed in the cloud test machine); **not yet clicked through on Windows with the real model**. |

## Synopsis requirements

| Req ID | Requirement (short) | Status | Notes |
|---|---|---|---|
| SYN-01 | Faculty profiles | Implemented and tested | Admin create/edit, teaching assignments, faculty self-edit (designation, expertise), CSV import |
| SYN-02 | Courses | Implemented and tested | Departments, programs, periods, courses: CRUD + CSV import; read for all signed-in users, write admin only |
| SYN-03 | Versioned syllabi | Implemented and tested | Draft → review → approve, plus revise-from-approved (parent link) and delete draft; PDF upload or manual entry; faculty pages. Approved versions are frozen (DB triggers + service) |
| SYN-04 | Learning outcomes | Implemented and tested | COs per version (extracted from PDF lines like 'CO1:' or entered), linked to topics |
| SYN-05 | Student records | Partially implemented | Done: student profiles, enrolments, grades, configurable grade scales, CGPA/SGPA (Q-03 default formula), CSV import, own-record view. Topic-level evidence (Q-02) is P7. The official grade scale and formula are still unconfirmed |
| SYN-06 | NPTEL courses and modules | Implemented and tested | Manual entry, runs (availability), modules, verification + freshness, CSV/Excel import with create-or-update. **Real NPTEL dataset still needed (Q-05)**; only fictional samples are loaded |
| SYN-07 | Academic Knowledge Graph | Implemented and tested | NetworkX MultiDiGraph of 10 node types / 13 edge types from the DB (approved syllabi only; latest matching run; human prerequisites); counts verified against independent SQL; health report; explorer page (SVG, no library) |
| SYN-08 | Dynamic pipeline | Implemented and tested | Graph rebuilt from current DB on every request; paths flagged 'outdated' when recommendations change and rebuilt on demand |
| SYN-09 | Faculty teaching needs | Implemented and tested | Faculty flag approved topics with a priority and note (Q-12 default). Use in ranking is P8 |
| SYN-10 | Student dashboard | Implemented and tested | P11: stat cards (CGPA, gaps, recommendations, Honours, path) and SGPA / competency charts, all from `/api/dashboard/student`; faculty and admin dashboards too. `test_dashboard.py` checks each figure against the services and SQL, empty DB, and permissions |
| SYN-11 | Honours eligibility, replaced by the Minor Degree module on 2026-12-14 (A-88, migration 020) | Implemented and tested | Rules engine over rule sets (CGPA, backlogs, credits, semester). **Automatic mode (2026-12-15, A-95, migration 026):** VTU's published Minor Degree criteria (4th semester onward, CGPA >= 5.0, no backlogs) are the active, confirmed, locked rule set, with their VTU sources shown on the admin page and to students/faculty; students who meet every rule are shown "Recommended". VTU 10-point grade scale added and given to students without a scale. No manual criteria form. Students with no recorded grades show "Insufficient data" (no CGPA). Advisory wording kept |
| SYN-12 | Semantic alignment | Implemented and tested | all-MiniLM-L6-v2 (local CPU) cosine similarity of APPROVED topics vs NPTEL modules and courses; top-5 per topic stored per run with band; embedding cache; faculty matching page |
| SYN-13 | Cross-period comparison | Implemented and tested | P12: two versions of one course; topics unchanged / moved / reworded (difflib ratio ≥ 0.60, configurable) / added / removed, outcomes, topic↔outcome links, NPTEL mappings from each version's latest matching run (not shown, never guessed, for an unmatched version). Runs under `PRAGMA query_only`; a test checks both versions are byte-identical afterwards |
| SYN-14 | Competency gaps | Implemented and tested | Topic evidence (manual, CSV/Excel, or per CO applied to linked topics); mastery = marks ÷ max per topic; gaps below threshold; 'Insufficient evidence' otherwise; student and faculty views. **Real assessment data format still to confirm (Q-02)** |
| SYN-15 | Ranking | Implemented and tested | v2 only (v1 removed 2026-12-15): six reasons (topic match, gap coverage, prerequisite readiness, video match, trend urgency, faculty priority), fixed configurable weights (Admin → Advanced), missing reasons left out and the rest renormalised; heuristic, not a probability |
| SYN-16 | NPTEL course recommendation | Implemented and tested | v2: per subject, faculty run the engine, review the top course + 2 alternatives and publish; students accept or request a change (`test_v2_run.py`, `test_v2_accept.py`) |
| SYN-17 | Learning paths | Implemented and tested | Rebuilt on v2 (2026-12-15): the student's published and accepted courses + their NPTEL prerequisites, topologically ordered, placed on usable runs; feasible / with unknowns / infeasible with reasons; worked out live, so never outdated (`/api/v2/student/me/path`, student Path tab, `test_learning_path.py`). Faculty and admin read it through the API only; no faculty page shows it yet |
| SYN-18 | Confidence score (heuristic) | Implemented and tested | v2: 0–100 from data completeness (share of the six reasons with data) and the margin over the next course; shown on Run & publish; labelled not a probability. The v1 six-component confidence was removed with v1 |
| SYN-19 | Explanations, including "why not" | Partially implemented | v2 "why this course": six reasons with one sentence each from stored values, contributions and 2-hop evidence paths. **"Why not" was part of v1 and was removed with it (2026-12-15)**; the master plan's step C2 brings it back for the two alternatives |
| SYN-20 | Uncertainty awareness | Implemented and tested | v2: missing reasons shown as "no data", completeness and confidence per recommendation; 'Insufficient evidence', 'date unknown' on the path, provisional Minor Degree |
| SYN-21 | Prerequisite modelling | Implemented and tested | NetworkX graph from stored edges; cycle-creating edges refused with the path; existing cycles reported and flagged; NPTEL courses without data listed; never inferred. Learning paths in P9 |
| SYN-22 | Faculty accept/reject/correct | Partially implemented | v2: faculty publish or decline (with a reason) each proposed course and rerun for a student; an admin changes an accepted course with a logged reason. The v1 per-course accept/reject/correct form was removed with v1 (its records are in `legacy_recommendation_feedback`) |
| SYN-23 | Feedback-driven improvement | Partially implemented | Feedback (student accept / change request with reason, faculty decline) is **stored for evaluation only**; a rerun excludes courses the student rejected. The v1 bounded weight update and the LightGBM ranker were removed on 2026-12-15, so no "learning" is claimed |
| SYN-24 | Alignment P/R/F1 | Implemented and tested | Against faculty labels (majority; ties excluded) at the strong/partial/weak cut-offs; withheld below 20 labelled pairs. **No real labels exist yet** |
| SYN-25 | Precision@K, NDCG@K | Not implemented | The v1 metric (from v1 faculty feedback) was removed with v1 on 2026-12-15. `backend/ai/metrics.py` still has P@k and NDCG@k (tested in `test_metrics.py`); the report section comes back on faculty relevance labels in the master plan's steps D1–D3 |
| SYN-26 | Path feasibility | Implemented and tested | Evaluation report (API only since 2026-12-15, `/api/evaluation/report`; the page was removed at the user's request): share of students with a published or accepted course whose path is feasible / with unknowns / infeasible, plus issue counts (`test_evaluation.py`) |
| SYN-27 | Explanation quality | Not implemented | The v1 1–5 rating was tied to v1 recommendations and was removed with v1 on 2026-12-15 (old ratings kept in `legacy_explanation_ratings`). The master plan's step D5 adds clarity / trust / usefulness ratings on v2 explanations |
| SYN-28 | Agreement with faculty | Partially implemented | Cohen's kappa between faculty on match labels (withheld below 10 rater pairs). The v1 acceptance rate and kappa on v1 feedback were removed with v1 on 2026-12-15 |

## Brief constraints

| Req ID | Requirement (short) | Status | Notes |
|---|---|---|---|
| BRF-01 | Fixed stack | Implemented not fully tested | Flask, vanilla JS, Bootstrap 5.3.9 (vendored, SHA-512 verified); Chart.js 4.6.3 (vendored, SHA-512 verified, MIT) |
| BRF-02 | SQLite: FK, WAL, busy_timeout, parameterized SQL, transactions | Implemented and tested | `backend/database/db.py`, `test_db.py` |
| BRF-03 | Windows portability | Implemented and tested | P14: `run.bat` (Python 3.12/3.13 check, venv, locked install or offline `wheels/`, `.env` with random key, DB init, first admin, start + browser; `setup` and `test` modes); `requirements-lock.txt`; smoke test; no absolute paths (test). Fresh-copy install verified on this PC; **a second clean PC is still to be tried** |
| BRF-04 | Role decorators | Implemented and tested | `@login_required`, `@role_required`, `@public`. Faculty see only students enrolled in their assigned courses (`access.py`, A-86, `test_access.py`). Tests cover the role matrix, a sweep requiring every `/api` route to declare its access, and role pages gated on the server (case/`./` bypass tested) |
| BRF-05 | Hashed passwords, secrets in .env | Implemented and tested | werkzeug scrypt hashes; password policy; `create_admin.py` prompts (no default password) |
| BRF-06 | Security controls | Implemented and tested | Reviewed in `docs/SECURITY_REVIEW.md` (20 controls, open items listed). P13 added a role sweep over every route and CSV formula-injection protection. **Done (tested):** CSRF header token on all unsafe `/api` methods; HttpOnly + SameSite=Lax cookies (Secure via `.env`); login rate limit (per user and per IP); activity log; session revocation on logout, password change, role change and deactivation; CSP/nosniff/frame headers; JSON body validation; no stack traces. PDF uploads: extension + %PDF- magic bytes, size limit (413), page limit, random stored names outside static files, path-traversal-safe download, SHA-256 logged |
| BRF-22 | Admin functions | Implemented and tested | Activity log; users (create admin, activate/deactivate, set/generate password with forced change, last-admin protection); institution, courses, faculty, students, enrolments; CSV import. Config editing (thresholds/weights) comes with P6/P8 |
| BRF-07 | Sample data flagged + badge | Changed by user decision (2026-12-10) | The app and its database hold no sample data. Migration 015 removed every sample row and what was built from it; migration 016 dropped the `is_sample` flag; the badge, banner and seed script are gone. Fictional data exists only in test fixtures (`backend/tests/world_fixture.py`). Tested in `backend/tests/test_remove_sample_data.py`. Earlier verification notes in this file that mention sample records describe the project as it was at the time. |
| BRF-08 | NPTEL import with verified/freshness fields | Implemented and tested | Manual + CSV/.xlsx import; `last_verified_date` + verified flag (no future dates; samples can never be verified); stale after `nptel.freshness_max_age_days` (180); availability derived only from stored run dates |
| BRF-09 | PDF extraction = draft | Implemented and tested | PyMuPDF text + heuristic parser into a DRAFT; failures (scanned, encrypted, damaged, too many pages, no headings) shown as 'extraction_failed' with no topics; only approved topics are offered downstream. Not tuned on real institutional PDFs yet (Q-04) |
| BRF-10 | Configurable thresholds | Implemented and tested | Versioned thresholds (admin), each run records the set it used; marked 'uncalibrated' until evaluated with enough faculty labels |
| BRF-11 | Insufficient evidence | Implemented and tested | Below `competency.min_assessments_per_topic` a topic shows 'Insufficient evidence' and no score; never counted as a gap; grades/CGPA never used |
| BRF-12 | Heuristic configurable weights | Implemented and tested | v2 weights of the six reasons in `config_settings` (`v2.weight.*`), edited under Admin → Advanced with range checks and logging; scores labelled heuristic, never probability. v1 weight sets kept in `legacy_weight_sets` |
| BRF-13 | Explanation factors | Partially implemented | v2: matched topics and weeks (2-hop paths), gaps addressed, prerequisite readiness, video match, weight breakdown (points), completeness. Data freshness and availability are not yet in the v2 explanation (master plan step C2) |
| BRF-14 | Minor Degree (formerly Honours) rules in DB; VTU rules applied automatically | Implemented and tested | See SYN-11 |
| BRF-15 | Feedback learning gated | Implemented and tested | Gates: switch on, ≥ N validated unused records (default 30, admin may set ≥ 10), both accepted and rejected present. Tests cover N−1 / N, all-reject, conflicting votes, no reuse, revert |
| BRF-16 | Curriculum versions immutable | Implemented and tested | DB triggers + service checks; UI is read-only for approved versions, with 'Create new version from this' |
| BRF-17 | Prerequisite graph rules | Implemented and tested | See SYN-21 |
| BRF-18 | Model fallback | Implemented and tested | Loads from models/ offline; optional one-time download; if unavailable, matching/evaluation return 503 with fix instructions and everything else works; admin status page; docs/OFFLINE_MODEL.md |
| BRF-19 | No hardcoded dashboard values | Implemented and tested | Dashboards read only `/api/dashboard/*` (DB queries); a test fails if a dashboard script contains a hardcoded figure. Dead-button and error-surfacing review across the whole UI is in P13 |
| BRF-20 | Tests + STATUS | Implemented and tested | pytest suite (count at the top), including end-to-end demo flow and docs-sync tests |
| BRF-21 | Folder structure | Implemented and tested | Per CLAUDE.md; plus `requirements-lock.txt` (root) and `backend/smoke_test.py` |
