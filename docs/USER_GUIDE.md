# User guide

DeepLearnEdu has three roles. Each role signs in at `/login.html` and lands on its own dashboard. Menus show only that role's pages, and the server refuses anything a role may not do.

Things to know before you start:
- The app contains only real records: what the collector gathered and what people entered or imported. Where nothing exists yet, a page says so and points to the step that adds it.
- Recommendation **scores** and **confidence** are heuristic rankings, not probabilities.
- Where there is not enough data, the app says so ("Insufficient evidence", "Insufficient data", "Awaiting institutional confirmation") instead of showing a number.

## First-time setup (admin)

1. Create the first admin with `python database/create_admin.py` (it asks for a password; there is no default).
2. **Institution:** add departments, programmes, academic periods and the grade scale. The grade scale stays "awaiting confirmation" until you enter the official one and its source.
3. **Courses**, **Faculty** and **Students:** add them one by one, or use **CSV / Excel import** (download a template, upload, check the preview, then commit; nothing is saved until you commit). Adding a faculty member or student also creates their sign-in account; the temporary password is shown once.
4. **Users:** create further admins, deactivate accounts or reset passwords. Anyone given a password by an admin must change it at first sign-in.

## Admin

| Page | What you do there |
|---|---|
| Dashboard | Users, data volume, syllabus status, NPTEL freshness and availability, evidence, recommendations by status and activity for the last 14 days. |
| Courses (NPTEL & free) | All courses: entered by hand, imported, or collected automatically. Filter by provider or status, add weekly modules and run dates, mark a course verified with the date you checked its official page, or hide a course so it is never recommended. |
| Course catalogue | Collects courses automatically from NPTEL and MIT OpenCourseWare (the sites whose rules allow it; the page lists the others and why they are not used). Collection runs on a schedule while the app is open and with **Collect now**; it reads about one page per second, so a first full collection takes one to two hours in the background. **Stop** pauses it; the rest is collected next time. |
| Matching & model | Embedding model status (and the offline install path if it is missing), similarity thresholds and threshold evaluation against faculty labels. The ranking weights of the six reasons are under **Advanced → Settings**. |
| Minor Degree rules | Read-only. VTU's published Minor Degree criteria (from the 4th semester, CGPA at least 5.0, no backlogs) are applied automatically, with links to the VTU documents. There is nothing to fill in. Students who meet every rule are shown as recommended for a Minor Degree. |
| Evaluation | The evaluation report (see below). |
| Activity log | On the dashboard page: every sign-in and data change, with user, time and IP. |

Student and faculty decisions (accept, request a change, decline) are **stored for evaluation only**; the weights never change by themselves. (The old v1 engine, its feedback-based weight updates and the LightGBM learned ranker were removed on 2026-12-15; their records are kept in the `legacy_*` tables.)

## Faculty

| Page | What you do there |
|---|---|
| Dashboard | Your courses, class competency, the most common gap topics, your labels and flagged topics. Your profile and "Topics where I want NPTEL support" are below it. |
| Syllabi | Upload a syllabus PDF. Extraction gives a **draft**: check every topic and outcome against the PDF text shown beside the editor, then **Approve**. Approved versions cannot change; use **Revise** to start a new draft. If extraction fails, the error is shown and nothing is invented. |
| NPTEL matching | Run matching for an approved version, see the top matches per topic with their band, and label matches as match / partial / no match. Labels are the ground truth for evaluation. |
| Competency | Record topic-level assessment marks (or import them), and see the class summary per topic. Grades and CGPA are never used as evidence. |
| Compare versions | Pick a course and two versions to see unchanged, moved, reworded, added and removed topics, outcome changes and NPTEL mapping changes. Comparing never changes either version. |
| Run & publish | Run the six-reason engine for a subject, review each student's course, two alternatives and **Why**, then **Publish** or **Decline** (with a reason). The **Requests** tab lists change requests; **Rerun for this student** never proposes a rejected course again. |
| Prerequisites | Add prerequisite links; links that would create a cycle are refused with the cycle shown. |
| Knowledge graph | Explore courses, topics, outcomes and NPTEL matches as a graph. |
| Evaluation | The evaluation report (read-only). |

## Student

The student has one page, **My records**:
- **Overview:** CGPA, topic gaps, accepted courses and courses waiting for an answer, Minor Degree status.
- **Subjects:** the course your faculty chose for each subject: **Accept** it (it is then locked) or **Request a change** with a reason. **Why this course** shows the six reasons.
- **Academic record:** courses, grades, CGPA and how it is calculated.
- **Topic competency:** met, gap or insufficient evidence for each topic.
- **Path:** your published and accepted courses in prerequisite order, with run dates where known.
- **Minor Degree eligibility:** rule by rule; advisory only.

## The evaluation report

Faculty and admins open **Evaluation** in the menu. Each section shows its sample size; a value appears only when the minimum sample is reached (`evaluation.min_samples_for_report`, default 10).

| Section | Meaning | Comes from |
|---|---|---|
| NPTEL matching | Precision, recall and F1 of the thresholds | faculty match labels (run on Matching & model) |
| Learning-path feasibility | Share of students' paths that are feasible, have unknowns, or are infeasible, and why | the published and accepted courses, worked out now |
| Agreement with faculty | Cohen's kappa between faculty on match labels | labels from two or more faculty |

Ranking metrics (Precision@K, NDCG@K) and explanation ratings were tied to the removed v1 engine; they come back on faculty relevance labels and v2 explanations in the research phase of the master plan.

## Suggested demo (about 10 minutes, with your own data)

A fuller script with talking points and likely questions is in `docs/DEMO_SCRIPT.md`.

1. Sign in as the administrator: show the dashboard and the activity log.
2. Sign in as a faculty member: on **Syllabi**, open an approved version; on **NPTEL matching**, show the matches and bands.
3. On **Competency**, show the class summary. On **Run & publish**, run a subject, open **Why** for one student and publish.
4. Sign in as that student: accept the course, open **Why this course**, then the **Path** and **Minor Degree** tabs.
5. On **Compare versions**, compare two versions of one course (create one with **Revise** first if needed).
6. Sign in as a student: show the dashboard, the explanation and "Why not?".
7. Back as admin: open **Evaluation** to show that metrics are withheld until enough faculty judgements exist.
