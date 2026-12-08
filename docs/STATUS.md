# Status

Last updated: 2026-12-08, end of **Phase 4 (syllabus management and PDF extraction)**.

Test run: `.venv\Scripts\python.exe -m pytest -q` → **241 passed** (Python 3.13.7, SQLite 3.50.4).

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

## Synopsis requirements

| Req ID | Requirement (short) | Status | Notes |
|---|---|---|---|
| SYN-01 | Faculty profiles | Implemented and tested | Admin create/edit, teaching assignments, faculty self-edit (designation, expertise), CSV import |
| SYN-02 | Courses | Implemented and tested | Departments, programs, periods, courses: CRUD + CSV import; read for all signed-in users, write admin only |
| SYN-03 | Versioned syllabi | Implemented and tested | Draft → review → approve, plus revise-from-approved (parent link) and delete draft; PDF upload or manual entry; faculty pages. Approved versions are frozen (DB triggers + service) |
| SYN-04 | Learning outcomes | Implemented and tested | COs per version (extracted from PDF lines like 'CO1:' or entered), linked to topics |
| SYN-05 | Student records | Partially implemented | Done: student profiles, enrolments, grades, configurable grade scales, CGPA/SGPA (Q-03 default formula), CSV import, own-record view. Topic-level evidence (Q-02) is P7. The official grade scale and formula are still unconfirmed |
| SYN-06 | NPTEL courses and modules | Blocked by missing information | Q-05 (proceeding with defaults); schema ready — P5 |
| SYN-07 | Academic Knowledge Graph | Not implemented | P9 |
| SYN-08 | Dynamic pipeline | Not implemented | P9 |
| SYN-09 | Faculty teaching needs | Implemented and tested | Faculty flag approved topics with a priority and note (Q-12 default). Use in ranking is P8 |
| SYN-10 | Student dashboard | Not implemented | P11 |
| SYN-11 | Honours eligibility | Blocked by missing information | Q-01. Placeholder rule set (no rules) stored and tested; engine in P10 |
| SYN-12 | Semantic alignment | Not implemented | P6 |
| SYN-13 | Cross-period comparison | Not implemented | P12 |
| SYN-14 | Competency gaps | Blocked by missing information | Q-02 (proceeding with defaults); schema ready — P7 |
| SYN-15 | Ranking | Not implemented | P8 |
| SYN-16 | NPTEL course recommendation | Not implemented | P8 |
| SYN-17 | Learning paths | Not implemented | P9 |
| SYN-18 | Confidence score (heuristic) | Not implemented | P10 |
| SYN-19 | Explanations, including "why not" | Not implemented | P10 |
| SYN-20 | Uncertainty awareness | Not implemented | P10 |
| SYN-21 | Prerequisite modelling | Partially implemented | Edge table: endpoint-existence trigger, self-loop check and cleanup on delete, all tested. NetworkX cycle checks in P8 |
| SYN-22 | Faculty accept/reject/correct | Not implemented | Schema ready — P12 |
| SYN-23 | Feedback-driven improvement | Not implemented | P12 |
| SYN-24…28 | Evaluation metrics | Not implemented | P6/P13 |

## Brief constraints

| Req ID | Requirement (short) | Status | Notes |
|---|---|---|---|
| BRF-01 | Fixed stack | Implemented not fully tested | Flask, vanilla JS, Bootstrap 5.3.9 (vendored, SHA-512 verified); Chart.js in P11 |
| BRF-02 | SQLite: FK, WAL, busy_timeout, parameterized SQL, transactions | Implemented and tested | `backend/database/db.py`, `test_db.py` |
| BRF-03 | Windows portability | Partially implemented | Relative paths (tested); `.env.example`; `run.bat` in P14 |
| BRF-04 | Role decorators | Implemented and tested | `@login_required`, `@role_required`, `@public`. Tests cover the role matrix, a sweep requiring every `/api` route to declare its access, and role pages gated on the server (case/`./` bypass tested) |
| BRF-05 | Hashed passwords, secrets in .env | Implemented and tested | werkzeug scrypt hashes; password policy; `create_admin.py` prompts (no default password) |
| BRF-06 | Security controls | Partially implemented | **Done (tested):** CSRF header token on all unsafe `/api` methods; HttpOnly + SameSite=Lax cookies (Secure via `.env`); login rate limit (per user and per IP); activity log; session revocation on logout, password change, role change and deactivation; CSP/nosniff/frame headers; JSON body validation; no stack traces. PDF uploads: extension + %PDF- magic bytes, size limit (413), page limit, random stored names outside static files, path-traversal-safe download, SHA-256 logged |
| BRF-22 | Admin functions | Implemented and tested | Activity log; users (create admin, activate/deactivate, set/generate password with forced change, last-admin protection); institution, courses, faculty, students, enrolments; CSV import. Config editing (thresholds/weights) comes with P6/P8 |
| BRF-07 | Sample data flagged + badge | Implemented not fully tested | Seed/remove with `is_sample=1` tested. UI: SAMPLE DATA badge on every sample row in all lists and records, plus a site-wide banner when sample data is loaded (checked in browser; no automated UI test) |
| BRF-08 | NPTEL import with verified/freshness fields | Not implemented | Schema ready (CHECK: a sample row can't be marked verified; verified requires a date) — P5 |
| BRF-09 | PDF extraction = draft | Implemented and tested | PyMuPDF text + heuristic parser into a DRAFT; failures (scanned, encrypted, damaged, too many pages, no headings) shown as 'extraction_failed' with no topics; only approved topics are offered downstream. Not tuned on real institutional PDFs yet (Q-04) |
| BRF-10 | Configurable thresholds | Partially implemented | Table + one active "uncalibrated" default (tested) — P6 |
| BRF-11 | Insufficient evidence | Not implemented | Config key `competency.min_assessments_per_topic` — P7 |
| BRF-12 | Heuristic configurable weights | Partially implemented | Versioned `weight_sets`, single active (tested) — P8 |
| BRF-13 | Explanation factors | Not implemented | P10 |
| BRF-14 | Honours rules in DB, placeholder | Partially implemented | Placeholder set "Awaiting institutional confirmation" with zero rules (tested) — P10 |
| BRF-15 | Feedback learning gated | Not implemented | Config keys (disabled, min 30) — P12 |
| BRF-16 | Curriculum versions immutable | Implemented and tested | DB triggers + service checks; UI is read-only for approved versions, with 'Create new version from this' |
| BRF-17 | Prerequisite graph rules | Partially implemented | See SYN-21 |
| BRF-18 | Model fallback | Not implemented | P6 |
| BRF-19 | No hardcoded dashboard values | Implemented not fully tested | Landing page shows API values only; dashboards in P11 |
| BRF-20 | Tests + STATUS | Implemented and tested | pytest suite, 241 tests |
| BRF-21 | Folder structure | Implemented and tested | Created per CLAUDE.md (empty packages for later phases) |
