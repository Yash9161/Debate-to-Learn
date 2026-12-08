# Assumptions

Each assumption here is used until you override it. The related open question is in brackets.

| ID | Assumption | Related |
|---|---|---|
| A-01 | The 15 phases are numbered P0–P14. P0 is requirements/architecture (this phase), so "Phase 1" is the database phase | — |
| A-02 | Competency = approved syllabus topic. COs are linked to topics | Q-09 |
| A-03 | Academic period = curriculum version (regulation + effective academic year) | Q-10 |
| A-04 | "Confidence score" is shown as a heuristic 0–100 value, explicitly labelled "not a probability" | Q-11 |
| A-05 | "Multimodal" = structured records + syllabus text/PDF + graph; no image, audio or video | Q-14 |
| A-06 | Admin role scope as listed in FEATURE_CHECKLIST | Q-19 |
| A-07 | Supported runtime is Python 3.10–3.13 x64 on Windows 10/11. The dev PC has 3.13.7, which is what the tests run on. (Revised in P1 from "3.11 only", because the dev PC has 3.13) | Q-07 |
| A-08 | CSRF and login rate limiting are hand-rolled (no Flask-WTF or Flask-Limiter). Extra dependencies limited to openpyxl, python-dotenv and pytest, pending approval | Q-16 |
| A-09 | The synopsis timeline's unlabelled 7th column is a formatting error and doesn't affect the build | — |
| A-10 | The SQLite file lives at `database/deeplearnedu.db` (gitignored; configurable via `DATABASE_PATH`) | — |
| A-11 | `database/schema.sql` is migration `001_baseline`. Later changes go only in `database/migrations/NNN_*.sql`. Editing an applied migration is detected by checksum and refused | — |
| A-12 | Initial heuristic defaults in migration 002: thresholds 0.70/0.50/0.35 (marked "uncalibrated"); weights coverage 0.40, prereq 0.20, redundancy 0.15, availability 0.15, freshness 0.10, faculty priority 0; mastery threshold 0.6; K = 5; NPTEL freshness 180 days; login lockout 5 failures / 15 min. All are configurable; none are institutional rules | Q-11, Q-13 |
| A-13 | `requirements.txt` lists only packages installed and tested so far. AI and PDF packages are added and pinned in the phase that first uses them | Q-16 |
| A-14 | Sample users get one password: `SAMPLE_USER_PASSWORD` from `.env`, or a random one printed once by the seed script. A sample admin is included for demos and is removed with `--remove` | — |
| A-15 | Bootstrap 5.3.9 is vendored in `frontend/assets/vendor/` (min CSS, JS bundle, LICENSE; downloaded from the npm registry and checked against its SHA-512). No CDN, so it works offline | BRF-01 |
| A-16 | Signing out (or changing password) signs the user out on **all** devices. Flask sessions are signed cookies, so revocation works by rotating a per-user `session_nonce` | BRF-06 |
| A-17 | Login lockout is per username (5 failures in 15 min) and per IP (20). The per-username lock means someone could deliberately lock out a known user for 15 minutes; this is acceptable for an institutional LAN demo. An admin unlock tool is possible later | BRF-06 |
| A-18 | The CSRF token is a per-session random value sent in the `X-CSRF-Token` header and compared in constant time. It is issued by `GET /api/auth/me`, including to anonymous visitors, so the login form is protected too | BRF-06, Q-16 |
| A-19 | Password policy: 8–128 characters, must not contain the username. No composition rules | BRF-05 |
| A-20 | Role pages (`/student/`, `/faculty/`, `/admin/`) are served only to that role, as an extra layer. All data still comes from role-checked APIs | BRF-04 |
| A-21 | CGPA default (Q-03): each course's latest graded attempt counts. CGPA = Σ(credits × points) / Σ credits over cleared courses with credits > 0. Failed courses are backlogs, excluded until cleared. SGPA uses the same rule per period. Rounded half-up to 2 decimals. Shown as "Not available" with a reason when it can't be computed | Q-03 |
| A-22 | No grade scale is pre-filled as official. Admins enter grade scales; a scale stays "awaiting confirmation" until an official source document is named, and confirming it locks it (DB triggers). Grades must exist in the student's scale (DB trigger), and a student's scale cannot change once grades are recorded | Q-03 |
| A-23 | CSV import is all-or-nothing per file: a preview runs every row through the same validation in a transaction that is rolled back. Existing records are reported as errors, never overwritten. UTF-8 only, strict headers, max 5000 rows (configurable). Excel (.xlsx) import is planned for NPTEL data in P5 | — |
| A-24 | Admin-created accounts get either no password (cannot sign in until set), an admin-typed password, or a generated one shown once. In the last two cases the user must change it before using any other API (403 `password_change_required`) | BRF-05 |
| A-25 | Roles are fixed per account. Faculty and student accounts are created together with their profiles; `/api/admin/users` creates admin accounts only. A DB trigger blocks profile/role mismatches | BRF-04 |
| A-26 | Faculty can read all student records (needed for later evidence entry); students read only their own | BRF-04 |
| A-27 | UI design uses Bootstrap 5 only (no icon or component libraries, per your instruction). The theme lives in `frontend/css/app.css` as CSS variables over Bootstrap: indigo primary #2b46b8 (7:1 contrast on white), dark navy sidebar, an amber SAMPLE DATA badge, and a site-wide banner whenever sample data is loaded. Signed-in pages share one shell (`frontend/js/shell.js`): a sidebar that becomes an off-canvas menu below 992px, and a top bar with a user menu (change password, sign out) | BRF-01, BRF-07 |
| A-28 | Syllabus editing rights: faculty assigned to the course (any period) and admins. Any faculty member or admin can read all versions. The syllabus pages are in the faculty area; admins currently use the API only | BRF-04 |
| A-29 | PDF extraction recognises 'Unit/Module/Chapter/Part <n or roman>' headings, splits topics on , ; and sentence ends (not inside brackets), strips hour notes, reads 'COn:' outcome lines, and stops at Text Books / References / Assessment sections. No OCR: scanned PDFs fail with a clear message and manual entry is offered. Tuned on generic layouts only until real PDFs arrive (Q-04) | Q-04, BRF-09 |
| A-30 | A PDF that yields text but no recognisable units is stored as 'extraction_failed' (the text is shown for copying); no topics are guessed. Saving manual content turns it into a draft | BRF-09 |
| A-31 | PyMuPDF 2.2 is AGPL-3.0 licensed: fine for this academic project, but commercial distribution would need a licence or a different library | — |
| A-32 | NPTEL import creates or updates, matched by `nptel_course_id` (unlike academic imports, which only create). A filled cell replaces the stored value; a blank cell (or missing column) keeps the stored value, so a re-import never erases data. To clear a value, edit the course by hand. A blank `verified` keeps the current verification. Modules are matched by course + week + title; nothing is deleted by import | Q-05 |
| A-33 | "Verified" means an admin checked the record against the official NPTEL listing on `last_verified_date`. It is never set automatically by editing or importing without an explicit `verified=yes` and date. Stale after 180 days (configurable) | BRF-08 |
| A-34 | Availability is derived only from stored run dates: running / upcoming / ended / unknown. No dates means "unknown", never assumed available | BRF-08 |
| A-35 | Excel import reads the first worksheet only, with values as last calculated by Excel. `.xls` (old format) is not supported. Now available for all import types. openpyxl 3.1.5 (MIT) | Q-16 |
| A-36 | NPTEL data is managed by admins only; all signed-in users can read it | BRF-04 |
| A-37 | Text compared: the topic text alone (no unit title); an NPTEL module as "title. topics"; an NPTEL course by its title. The top 5 modules and top 5 courses per topic are stored per run (`alignment.top_k_per_topic`), with the band from the active thresholds at run time. Re-running creates a new run; the latest run is shown | Q-11 |
| A-38 | Real (non-sample) syllabi are matched only with non-sample NPTEL data; sample syllabi may use sample NPTEL data, and every sample item carries the badge | BRF-07 |
| A-39 | Evaluation: per labelled pair the faculty majority label is used (ties excluded); 'match' and 'partial' count as relevant; predicted relevant when cosine ≥ cut-off. P/R/F1 are reported at the strong, partial and weak cut-offs, and withheld below `evaluation.min_labels_for_metrics` (20). Evaluating stores F1@partial and N on the threshold set and marks it 'evaluated' | Q-20 |
| A-40 | Only faculty create labels (they are ground truth); admins manage thresholds and see evaluation | BRF-04 |
| A-41 | Observed with the real model: matching phrasing scores ~0.84–0.94, unrelated ~0.07–0.34, abbreviations (e.g. "BST") only ~0.30. The defaults 0.70/0.50/0.35 look reasonable on sample text but stay "uncalibrated" until evaluated on real labels | Q-11 |
| A-42 | PyTorch is pinned to the CPU-only build via the official PyTorch index in requirements.txt (~200 MB instead of ~2 GB) | BRF-03 |
| A-43 | Mastery = Σ score ÷ Σ max score over a topic's assessments (larger assessments weigh more), shown as a percentage and labelled heuristic. Gap when mastery < `competency.mastery_threshold` (0.6, inclusive "met" at 0.6). Fewer than `competency.min_assessments_per_topic` (1) records → "Insufficient evidence" (never a gap, never 0%) | Q-02 |
| A-44 | A score entered per course outcome (CO) is applied to every topic linked to that CO in the version, with the CO kept as "via COn". This relies on the faculty's topic↔CO links; scores entered per topic are more precise | Q-02, Q-09 |
| A-45 | Evidence is accepted only for topics of approved syllabi, for students enrolled in the course, by faculty assigned to the course or admins. The same assessment name cannot be recorded twice for a student and topic (no overwrite; delete and re-enter) | BRF-04 |
| A-46 | When a course has several approved syllabus versions, competency uses the version with recorded evidence (most evidence), otherwise the latest approved. Faculty can switch versions in the class summary | Q-10 |
| A-47 | Evidence import format (Q-02 default): roll_no, course_code, version_label, assessment_name, score, max_score, and topic_id or co_code; assessed_on optional. Faculty download topic IDs per syllabus version | Q-02 |
