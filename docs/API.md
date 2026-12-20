# API reference

All endpoints are under `/api`, take and return JSON (except file uploads and CSV downloads), and are served by the same Flask app as the pages.

## Conventions

- **Sign-in:** `POST /api/auth/login` with `{"username", "password"}` sets an HttpOnly session cookie. `GET /api/auth/me` returns the user and a CSRF token.
- **CSRF:** every `POST`, `PUT`, `PATCH` and `DELETE` must send the token in the `X-CSRF-Token` header.
- **Access:** the Access column is enforced on the server. A missing session gives `401`; a wrong role or someone else's record gives `403`. A user whose password was set by an admin gets `403 password_change_required` until they change it.
- **Which students faculty see:** faculty get only students enrolled in a course they are assigned to teach (`faculty_courses`, any period). `GET /api/students` is filtered to those students, and every `/api/students/<id>/...` route returns `403` ("This student is not enrolled in any of your courses.") for anyone else, or `404` for an unknown id. Knowledge-graph node, graph and search results leave out student nodes the caller may not see. Admins see every student; students use the `/api/student/me/...` routes. Rule in `backend/services/access.py`.
- **Errors:** `{"code": "...", "error": "human-readable message", "field": "name"?}` with a 4xx/5xx status. No stack traces are returned.
- **Validation:** unknown fields are rejected; every field error names the field.
- **Scores:** recommendation scores, confidence and metrics are heuristics, never probabilities.

This table is generated from the running application's route map; `backend/tests/test_docs.py` fails if a route is missing here.

## Health and authentication

Sign in, sign out, current user and CSRF token, own password change.

| Method | Path | Access |
|---|---|---|
| `POST` | `/api/auth/change-password` | any signed-in user |
| `POST` | `/api/auth/login` | public |
| `POST` | `/api/auth/logout` | any signed-in user |
| `GET` | `/api/auth/me` | public |
| `GET` | `/api/health` | public |
| `GET` | `/api/public/catalogue` | public (aggregate counts only: courses, modules, verified, last collection date, courses per provider) |

## Administration

Users, CSV/Excel import (preview, then commit) and the activity log.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/admin/audit-log` | admin |
| `POST` | `/api/admin/import/<kind>` | admin |
| `GET` | `/api/admin/import/<kind>/columns` | admin |
| `GET` | `/api/admin/import/<kind>/template` | admin |
| `GET` | `/api/admin/users` | admin |
| `POST` | `/api/admin/users` | admin |
| `PATCH` | `/api/admin/users/<int:user_id>` | admin |
| `POST` | `/api/admin/users/<int:user_id>/password` | admin |
| `POST` | `/api/admin/users/bulk-status` | admin (body `{"ids": [...], "is_active": true\|false}`; all-or-nothing: refused if any id is unknown, if it includes your own account when deactivating, or if no active admin would remain; deactivated users are signed out; used by Select all / Deactivate selected / Reactivate selected on the Users page) |

## Institution and people

Reference data, faculty and student profiles, enrolments and academic records (CGPA is computed, never stored).

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/courses` | any signed-in user |
| `POST` | `/api/courses` | admin |
| `DELETE` | `/api/courses/<int:row_id>` | admin |
| `PATCH` | `/api/courses/<int:row_id>` | admin |
| `GET` | `/api/departments` | any signed-in user |
| `POST` | `/api/departments` | admin |
| `DELETE` | `/api/departments/<int:row_id>` | admin |
| `PATCH` | `/api/departments/<int:row_id>` | admin |
| `POST` | `/api/enrolments` | admin |
| `DELETE` | `/api/enrolments/<int:enrolment_id>` | admin |
| `PATCH` | `/api/enrolments/<int:enrolment_id>` | admin |
| `GET` | `/api/faculty` | admin, faculty |
| `POST` | `/api/faculty` | admin |
| `GET` | `/api/faculty/<int:faculty_id>` | admin, faculty |
| `PATCH` | `/api/faculty/<int:faculty_id>` | admin |
| `DELETE` | `/api/faculty/<int:faculty_id>` | admin (permanent; refused with 409 when the person has authored or approved syllabi, or given labels, feedback or ratings) |
| `POST` | `/api/faculty/bulk-delete` | admin (body `{"ids": [...]}`; permanent, all-or-nothing: nothing is deleted if any id is unknown (404) or any selected person has authored or approved syllabi or given labels, feedback or ratings (409, names them); used by Select all / Delete selected on the Faculty page) |
| `POST` | `/api/faculty/<int:faculty_id>/courses` | admin |
| `DELETE` | `/api/faculty/<int:faculty_id>/courses/<int:course_id>/<int:period_id>` | admin |
| `GET` | `/api/faculty/me` | faculty |
| `PATCH` | `/api/faculty/me` | faculty |
| `GET` | `/api/faculty/me/needs` | faculty |
| `POST` | `/api/faculty/me/needs` | faculty |
| `DELETE` | `/api/faculty/me/needs/<int:need_id>` | faculty |
| `GET` | `/api/grade-scales` | any signed-in user |
| `POST` | `/api/grade-scales` | admin |
| `PATCH` | `/api/grade-scales/<int:scale_id>` | admin |
| `PUT` | `/api/grade-scales/<int:scale_id>/points` | admin |
| `GET` | `/api/periods` | any signed-in user |
| `POST` | `/api/periods` | admin |
| `DELETE` | `/api/periods/<int:row_id>` | admin |
| `PATCH` | `/api/periods/<int:row_id>` | admin |
| `GET` | `/api/programs` | any signed-in user |
| `POST` | `/api/programs` | admin |
| `DELETE` | `/api/programs/<int:row_id>` | admin |
| `PATCH` | `/api/programs/<int:row_id>` | admin |
| `GET` | `/api/student/me/record` | student |
| `GET` | `/api/students` | admin, faculty (faculty: only students in their courses) |
| `POST` | `/api/students` | admin |
| `PATCH` | `/api/students/<int:student_id>` | admin |
| `DELETE` | `/api/students/<int:student_id>` | admin (permanent: profile, account, enrolments, marks, recommendations, paths) |
| `POST` | `/api/students/bulk-delete` | admin (body `{"ids": [...]}`; permanent, all-or-nothing: if any id is unknown nothing is deleted; used by Select all / Delete selected on the Students page) |
| `GET` | `/api/students/<int:student_id>/record` | admin, faculty (own students) |

## Syllabi

Upload a PDF (extracted to a draft), edit, approve (approved versions are immutable), revise into a new draft.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/syllabus` | faculty, admin |
| `DELETE` | `/api/syllabus/<int:version_id>` | faculty, admin |
| `GET` | `/api/syllabus/<int:version_id>` | faculty, admin |
| `PATCH` | `/api/syllabus/<int:version_id>` | faculty, admin |
| `POST` | `/api/syllabus/<int:version_id>/approve` | faculty, admin |
| `PUT` | `/api/syllabus/<int:version_id>/content` | faculty, admin |
| `GET` | `/api/syllabus/<int:version_id>/file` | faculty, admin |
| `POST` | `/api/syllabus/<int:version_id>/revise` | faculty, admin |
| `POST` | `/api/syllabus/manual` | faculty, admin |
| `POST` | `/api/syllabus/upload` | faculty, admin |
| `GET` | `/api/topics/approved` | faculty, admin |

## NPTEL data

Manual entry of NPTEL courses, modules and runs, with verification date. Bulk entry uses the admin import.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/nptel/courses` | any signed-in user |
| `POST` | `/api/nptel/courses` | admin |
| `DELETE` | `/api/nptel/courses/<int:course_id>` | admin |
| `GET` | `/api/nptel/courses/<int:course_id>` | any signed-in user |
| `PATCH` | `/api/nptel/courses/<int:course_id>` | admin |
| `POST` | `/api/nptel/courses/<int:course_id>/modules` | admin |
| `POST` | `/api/nptel/courses/<int:course_id>/runs` | admin |
| `POST` | `/api/nptel/courses/<int:course_id>/verification` | admin |
| `DELETE` | `/api/nptel/modules/<int:module_id>` | admin |
| `PATCH` | `/api/nptel/modules/<int:module_id>` | admin |
| `DELETE` | `/api/nptel/runs/<int:run_id>` | admin |
| `PATCH` | `/api/nptel/runs/<int:run_id>` | admin |

## Matching and thresholds

Run topic-to-NPTEL matching, label matches (ground truth), manage similarity thresholds, model status.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/alignment` | faculty, admin |
| `DELETE` | `/api/alignment/labels` | faculty |
| `PUT` | `/api/alignment/labels` | faculty |
| `POST` | `/api/alignment/run` | faculty, admin |
| `GET` | `/api/alignment/versions` | faculty, admin |
| `GET` | `/api/config/thresholds` | faculty, admin |
| `POST` | `/api/config/thresholds` | admin |
| `GET` | `/api/evaluation/alignment` | faculty, admin |
| `GET` | `/api/system/model-status` | admin |
| `POST` | `/api/system/model/load` | admin |

## Competency evidence

Topic-level assessment records and competency summaries ("Insufficient evidence" when none).

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/competency/courses/<int:course_id>` | faculty, admin |
| `POST` | `/api/evidence` | faculty, admin |
| `DELETE` | `/api/evidence/<int:evidence_id>` | faculty, admin |
| `POST` | `/api/evidence/import` | faculty, admin |
| `GET` | `/api/evidence/template` | faculty, admin |
| `GET` | `/api/evidence/topics` | faculty, admin |
| `GET` | `/api/student/me/competency` | student |
| `GET` | `/api/students/<int:student_id>/competency` | faculty, admin |

## Prerequisites

Prerequisite edges between college courses, topics and external courses (entered by people, never guessed). A NetworkX
check refuses an edge that would create a cycle.

The v1 recommendation engine (`/api/student/me/recommendations`, `/api/students/<id>/recommendations[/run|/feedback]`,
`/api/recommendations/<id>/explanation|explanation-rating|feedback`, `/api/student(s)/.../why-not/<id>`,
`/api/student(s)/.../path[/build]`, `/api/config/weights[...]`) was removed in December 2026 (master plan, phase A).
Its records are kept in the `legacy_*` tables (migration 027). Recommendations, "why this course" and the learning path
are now under `/api/v2` (below).

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/prerequisites` | faculty, admin |
| `POST` | `/api/prerequisites` | faculty, admin |
| `DELETE` | `/api/prerequisites/<int:edge_id>` | faculty, admin |

## Minor Degree

Minor Degree rule sets (this module replaced B.E. Honours on 2026-12-14; the old `/api/honours` routes are gone). Since migration 026 (2026-12-15) the active set is **VTU's published Minor Degree criteria, applied automatically**: registration from the 4th semester, CGPA >= 5.0, no backlogs (VTU Minor regulations 3.1-3.3, 5.2; [regulation PDF](https://vtu.ac.in/wp-content/uploads/2022/07/notification-Minor-Regulations.pdf), [VTU FAQ](https://vtu.ac.in/wp-content/uploads/2023/12/FAQ-for-minor-degree-program.pdf)). It is confirmed, so its rules are locked. A student who meets every rule gets status `meets` ("recommended for a Minor Degree"). The admin page has no manual criteria form; the create/rule endpoints below remain for scripts and tests.

| Method | Path | Access |
|---|---|---|
| `DELETE` | `/api/minor-degree/rules/<int:rule_id>` | admin |
| `GET` | `/api/minor-degree/sets` | faculty, admin |
| `POST` | `/api/minor-degree/sets` | admin |
| `POST` | `/api/minor-degree/sets/<int:set_id>/activate` | admin |
| `POST` | `/api/minor-degree/sets/<int:set_id>/confirm` | admin |
| `POST` | `/api/minor-degree/sets/<int:set_id>/retire` | admin |
| `POST` | `/api/minor-degree/sets/<int:set_id>/rules` | admin |
| `GET` | `/api/student/me/minor-degree` | student |
| `GET` | `/api/students/<int:student_id>/minor-degree` | faculty, admin |

## Evaluation

The evaluation report: matching precision / recall / F1 against faculty labels and Cohen's kappa between faculty who
labelled the same pairs. Values below the minimum sample are withheld, never estimated. The v1 sections (ranking metrics
from v1 feedback, learning-path feasibility, v1 explanation ratings) and v1 feedback-based weight updates were removed
with the v1 engine; relevance labels, baselines and v2 ranking metrics are the research phase of the master plan.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/evaluation/report` | faculty, admin |

## Curriculum comparison

Read-only comparison of two syllabus versions of one course.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/curriculum/compare` | faculty, admin |

## Knowledge graph

Graph summary, neighbourhood and search.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/kg/graph` | faculty, admin |
| `GET` | `/api/kg/node` | faculty, admin |
| `GET` | `/api/kg/search` | faculty, admin |
| `GET` | `/api/kg/summary` | faculty, admin |

## Course catalogue collection

Collects NPTEL and MIT OpenCourseWare courses from their official sites (robots.txt obeyed, 1 request per second). `collect` returns `202` with a run id at once; poll `status` for progress. Collected records are unverified and keep their source URL and date.

| Method | Path | Access |
|---|---|---|
| `POST` | `/api/catalog/collect` | admin |
| `POST` | `/api/catalog/courses/<int:course_id>/hidden` | admin |
| `POST` | `/api/catalog/runs/<int:run_id>/stop` | admin |
| `POST` | `/api/catalog/settings` | admin |
| `GET` | `/api/catalog/status` | admin |

## Course profiles and Auto match

A course's description and picture, and **Auto match** against stored NPTEL / MIT OpenCourseWare courses. Faculty reach only the courses they are assigned to; admins reach every course (403 otherwise, 404 for an unknown course). Auto match compares the course's approved syllabus topics with each shortlisted external course's weekly outline (weight 0.6), the title and description with theirs (0.3), and the course picture with the external course's analysed video frames and title (0.1, only when a picture and the image model exist). Missing parts are left out and the other weights renormalised (`course_match.*` settings). Scores are cosine-based evidence, not proof of equivalence. A new run replaces earlier untouched suggestions; matches a person kept or removed keep their status, and removed courses are not suggested again.

| Method | Path | Access |
|---|---|---|
| `PATCH` | `/api/course-matches/<int:match_id>` | faculty (own course), admin; body `{"status": "kept" \| "removed"}` |
| `POST` | `/api/courses/<int:course_id>/auto-match` | faculty (own course), admin; returns suggestions, counts and notes |
| `DELETE` | `/api/courses/<int:course_id>/image` | faculty (own course), admin |
| `GET` | `/api/courses/<int:course_id>/image` | faculty (own course), admin |
| `POST` | `/api/courses/<int:course_id>/image` | faculty (own course), admin; multipart `file` (PNG/JPG/WebP, magic bytes checked, `course_match.max_image_mb`) |
| `GET` | `/api/courses/<int:course_id>/matches` | faculty (own course), admin |
| `POST` | `/api/courses/<int:course_id>/matches` | faculty (own course), admin; body `{"nptel_course_id"}`: add a listed online course as kept; or `{"new_course": {"title", "external_id"?, "institute"?, "duration_weeks"?, "url"?, "description"?}}`: manual entry of a course not in the list (saved as `source = manual`, not verified; an existing NPTEL ID is reused) and kept |
| `GET` | `/api/courses/<int:course_id>/profile` | faculty (own course), admin |
| `PATCH` | `/api/courses/<int:course_id>/profile` | faculty (own course), admin; body `{"description"}` (max 4000) |
| `POST` | `/api/faculty/me/courses` | faculty; body `{"code", "title", "credits", "period_id", "description"?}`: creates the course in the faculty member's department and assigns it to them |

## Knowledge base and the six features (v2)

For one subject (our course): rebuilds its knowledge-base edges (`kb_edges`: course–topic, student–weak topic, topic–week, week–external course, course–external course) and, for every enrolled student and every matched external course that was not removed, six features from 0 to 1: topic match, gap coverage, prerequisite readiness, intro-video match, score-trend urgency and faculty priority. A feature is `null` when its data does not exist (never guessed). The day-one fit score is the weighted mean of the features present (`v2.weight.*`), with `completeness` = share present; neither is a probability. Faculty reach only courses they are assigned to; admins reach every course.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/v2/courses/<int:course_id>/features` | faculty (own course), admin |
| `POST` | `/api/v2/courses/<int:course_id>/features` | faculty (own course), admin; 409 without an approved syllabus, matched courses or enrolled students |
| `GET` | `/api/v2/courses/<int:course_id>/paths` | faculty (own course and student), admin; `?student_id=&nptel_course_id=`: 2-hop paths student → weak topic → week |

## Run, publish, rerun and decline (v2)

Per subject: Run proposes, for each enrolled student, the best matched course from the six features plus two alternatives, with a confidence (0-100: 60% data completeness, 40% the margin over the second-best course; not a probability). Running again supersedes open proposals (kept as history), skips students who accepted, and never proposes again a course the student asked to change away from or that faculty declined.

| Method | Path | Access / notes |
|---|---|---|
| `POST` | `/api/v2/courses/<int:course_id>/run` | faculty (own course), admin; body `{"student_ids": [..]}` optional (must be enrolled); 409 like the features step |
| `POST` | `/api/v2/courses/<int:course_id>/publish` | faculty (own course), admin; `{"ids": [..]}` or `{"all": true}`; 409 if a chosen id is no longer proposed (nothing is published) |
| `POST` | `/api/v2/recommendations/<int:rec_id>/decline` | faculty (own course), admin; `{"reason": "..."}` optional (max 1000); only proposed or published rows |
| `GET` | `/api/v2/recommendations` | faculty (own courses only), admin; `?course_id=&faculty=&student=&usn=&status=&history=1`; returns `items`, `total`, `by_status` |
| `GET` | `/api/v2/recommendations/<int:rec_id>/events` | faculty (own course), admin; the recommendation's history (proposed, published, declined, superseded, ...) |
| `GET` | `/api/v2/recommendations?requests=1` | faculty (own courses), admin; the Requests tab: change requests that no newer round has answered |
| `GET` | `/api/v2/recommendations/<int:rec_id>/detail` | student (own, once published), faculty (own course), admin; the course detail page: external course, weekly outline, runs, intro videos, subject picture flag |
| `GET` | `/api/v2/recommendations/<int:rec_id>/image` | same access as detail; the subject's picture, 404 when there is none |
| `POST` | `/api/v2/recommendations/<int:rec_id>/admin-change` | admin only; `{"nptel_course_id": n, "reason": "..."}` (reason required, course must be a kept or suggested match); replaces an accepted course with a new accepted one; 409 if the row is not accepted |
| `GET` | `/api/v2/student/me/recommendations` | student; own published, accepted (`locked`) and open change-requested rows; `pending` = rows waiting for an answer |
| `POST` | `/api/v2/student/me/recommendations/<int:rec_id>/accept` | student (own published row); the course is then locked |
| `POST` | `/api/v2/student/me/recommendations/<int:rec_id>/request-change` | student (own published row); `{"reason": "..."}` required (3-1000 characters); the course is never proposed again for that subject |
| `GET` | `/api/v2/recommendations/<int:rec_id>/why` | student (own, once published), faculty (own course), admin; the six reasons (0-100, `null` = no data), what each added (`points`: fixed, configurable weights; rows ranked by the retired LightGBM model show the same fixed-weight breakdown with a note), one sentence each, up to three 2-hop paths you → weak topic → week |
| `GET` | `/api/v2/student/me/path` | student; the learning path worked out live from the student's published and accepted courses plus their NPTEL prerequisites, in prerequisite order on recorded runs: `status` (`feasible`, `feasible_with_unknowns`, `infeasible`, `empty`), `steps`, `issues` |
| `GET` | `/api/v2/students/<int:student_id>/path` | faculty (own students), admin; the same path for one student |
| `GET` | `/api/admin/advanced-settings` | admin; the v2 tuning values (ranking weights, coverage threshold, Auto match) with their group, range and description |
| `PATCH` | `/api/admin/advanced-settings` | admin; `{"values": {"v2.weight.gap_coverage": 0.35, ...}}`; each value checked by type and range, at least one ranking weight above 0; changes logged with old and new values |

### One student by USN, or a whole class

The admin Recommendations page's **Single student** and **Class** tabs. Both call the per-subject Run and Publish above, so the same rules apply. "Year" is the year of study worked out from the current semester (1-2 = year 1, 3-4 = year 2, ...); "branch" is the student's department. Faculty see only students enrolled in a subject they teach, and only those subjects.

| Method | Path | Access / notes |
|---|---|---|
| `GET` | `/api/v2/students/lookup` | faculty, admin; `?usn=` (exact, any case): the student's name, branch, semester, year, the faculty of their subjects, and each subject's current recommendation; 404 for an unknown USN |
| `GET` | `/api/v2/cohort/options` | faculty, admin; the branches, semesters and years that have students |
| `GET` | `/api/v2/cohort/students` | faculty, admin; `?year=&semester=&branch=` (branch = department id); 400 when the semester is not in that year |
| `POST` | `/api/v2/cohort/run` | faculty, admin; `{"student_ids": [..], "course_id"?: n}`: runs every subject the ticked students take (or one subject). A subject that cannot run (no approved syllabus, no kept online course) is listed in `skipped` with the reason and the others still run; with `course_id` the error is returned. Returns counts and one row per student and subject |
| `GET` | `/api/v2/cohort/results` | faculty, admin; `?student_ids=1,2,3&course_id=`: the same rows, for reloading after a publish |
| `POST` | `/api/v2/cohort/publish` | faculty (own subjects), admin; `{"ids": [..]}` across subjects; all or nothing (409 if one is no longer proposed) |

Publishing sends the student a notice in their Notifications tab, and a student's change request becomes a ticket to the subject's faculty (see Notifications).

The lock is also a database rule (migration 024): an accepted row can only be changed in the same statement that records an administrator in `unlocked_by`, and only an administrator can insert a row that is already accepted.

## Notifications, messages and tickets

Every signed-in role has a Notifications tab (migration 028, table `messages`). A **message** may go from anyone to any other active account. A **ticket** is a change request with a status (`open` / `resolved`): students raise tickets to **faculty only** (never to an administrator), faculty raise them to administrators or other faculty, administrators do not raise tickets. A **notice** is written by the app (a published recommendation, a Minor Degree qualification, a ticket being resolved). Only the two people in a conversation can read it or reply (404 for anyone else); only the person a ticket was sent to can resolve or reopen it.

| Method | Path | Access / notes |
|---|---|---|
| `GET` | `/api/notifications` | any signed-in user; `?kind=message\|ticket\|notice`; own conversations, newest activity first, with `unread`. For a student, first sends their Minor Degree notice if they now qualify (once per rule set) |
| `GET` | `/api/notifications/unread-count` | any signed-in user; `{"unread": n}` for the header bell (same student check) |
| `GET` | `/api/notifications/recipients` | any signed-in user; `?q=` (at least 2 letters of a name, username, USN or staff code); up to 20 people with `can_ticket` |
| `POST` | `/api/notifications` | any signed-in user; `{"recipient_id", "kind": "message"\|"ticket", "subject" (max 200), "body" (max 4000)}`; 403 for a ticket the rules above do not allow |
| `POST` | `/api/notifications/read-all` | any signed-in user |
| `GET` | `/api/notifications/<int:message_id>` | the two people in the conversation; all its messages, `can_reply`, `can_set_status` |
| `POST` | `/api/notifications/<int:message_id>/read` | the two people in the conversation; marks what was sent to you as read |
| `POST` | `/api/notifications/<int:message_id>/reply` | the two people in the conversation; `{"body"}`; 409 for app notices |
| `POST` | `/api/notifications/<int:message_id>/status` | the person the ticket was sent to; `{"status": "open"\|"resolved"}`; the sender gets a notice |
| `POST` | `/api/minor-degree/notify` | admin; checks every active student against the active Minor Degree rule set and notifies those who meet every rule and were not told yet; returns `checked`, `qualify`, `sent` |

## Multimodal AI (introduction-video evidence)

Intro video, audio, picture or transcript per NPTEL / free course. Sources: NPTEL's own site (robots.txt checked, only
the first `multimodal.analyse_seconds` are read), an upload, or YouTube title/description/thumbnail through the official
YouTube Data API (`YOUTUBE_API_KEY`; nothing is downloaded from YouTube). `upload` takes multipart `kind`
(`video` | `audio` | `image` | `transcript`) + `file`, checked by extension and magic bytes, up to
`multimodal.max_upload_mb` (this route only). `analyse` runs the speech model (faster-whisper) and the image model
(CLIP) where they are available and records why any step was skipped; it returns the item with `status` `analysed` or
`failed`. `youtube` without a key returns `409 not_configured`; `find-on-nptel` returns `400` for a course without an
nptel.ac.in link, `404` when NPTEL publishes no video at all, `409` when robots.txt forbids it, `502` when NPTEL cannot be
read or its layout changed. When NPTEL publishes the introduction only on YouTube (no MP4), `find-on-nptel` links the
YouTube id named on the course page through the YouTube Data API instead (item `kind: "youtube"`, `source: "youtube_api"`),
or returns `409 not_configured` when `YOUTUBE_API_KEY` is not set.

| Method | Path | Access |
|---|---|---|
| `DELETE` | `/api/media/<int:media_id>` | admin |
| `POST` | `/api/media/<int:media_id>/analyse` | admin |
| `GET` | `/api/media/courses/<int:course_id>` | faculty, admin |
| `POST` | `/api/media/courses/<int:course_id>/find-on-nptel` | admin |
| `POST` | `/api/media/courses/<int:course_id>/upload` | admin |
| `POST` | `/api/media/courses/<int:course_id>/youtube` | admin |
| `GET` | `/api/media/frames/<int:frame_id>` | faculty, admin |
| `GET` | `/api/media/status` | faculty, admin |

## Dashboards

One summary per role; every number comes from the database.

| Method | Path | Access |
|---|---|---|
| `GET` | `/api/dashboard/admin` | admin |
| `GET` | `/api/dashboard/faculty` | faculty |
| `GET` | `/api/dashboard/student` | student |
