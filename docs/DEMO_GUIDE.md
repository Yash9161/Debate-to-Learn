# DeepLearnEdu demo guide

How the application works, what every screen does, and a step-by-step script for presenting it on the demo database.

- Part 1 explains the idea and the data flow.
- Part 2 says what is real and what is synthetic in the demo data.
- Part 3 is setup: build, start, logins, remove.
- Part 4 is a tour of the user interface, role by role, with every feature.
- Part 5 is the demo script (about 20 minutes) with what each screen proves.
- Part 6 lists known limits and answers to likely questions.

---

## Part 1. How the application works

DeepLearnEdu helps a college recommend **free online courses (NPTEL, MIT OpenCourseWare)** to each student, for each subject they study, and explains every recommendation from real, computed facts. It also tracks each student's grades, CGPA and Minor Degree eligibility.

It runs entirely on one PC: Flask (Python) serves the pages and a REST API, a single SQLite file stores everything, and a local sentence-transformers model (`all-MiniLM-L6-v2`) turns text into vectors. No paid API is called and no data leaves the machine.

### The data flow, start to finish

```
 Course catalogue (NPTEL, MIT OCW)          Syllabus PDF of a subject
   collected from the official sites           uploaded by the teacher
   weekly outlines + run dates                 -> draft topics -> teacher reviews -> approved
             \                                   /
              \                                 /
               -->  Matching (embeddings, cosine similarity)  <--
                    topic <-> weekly module, with strong / partial / weak bands
                    teachers label matches (ground truth for evaluation)
                                   |
   Student evidence  ------------> |  topic marks (per topic, from assessments)
   grades, CGPA, backlogs          |  -> mastery per topic -> gap topics
                                   v
                 Recommendations per subject (six weighted reasons)
                 teacher runs -> reviews -> publishes
                 student accepts or asks for a change (with a reason)
                 teacher reruns; administrator can change an accepted course
                                   |
                                   v
          Learning path (prerequisites + run dates)   Evaluation report   Activity log
```

### The ideas behind each step

1. **Catalogue.** The collector reads only official sites that allow it (NPTEL and MIT OCW), at one request per second, and stores each course's source URL and collection time. Collected records stay "not verified" until a person verifies them, and they never overwrite hand-entered or imported records.
2. **Syllabus.** A PDF upload becomes a *draft*. The teacher compares the extracted topics with the PDF text, fixes them, and approves. Only approved versions feed the AI. If extraction fails (for example a scanned PDF without text), the app says so; it never invents topics. Approved versions are immutable: a revision is a new version, and two versions can be compared.
3. **Matching.** Each approved topic and each catalogue weekly module is embedded; cosine similarity gives a score. Bands (strong 0.70, partial 0.50, weak 0.35 by default) are configurable and evaluated against teachers' labels. A similarity score is evidence, not proof that two things are equivalent.
4. **Competency.** Topic-level marks become a mastery value per topic (threshold 0.6). Topics below it are *gaps*. CGPA or subject marks alone never prove topic mastery: with no topic evidence the app shows "Insufficient evidence".
5. **Recommendations.** For each student and subject, matched courses are scored on six reasons: topic match (0.20), gap coverage (0.30), prerequisite readiness (0.15), intro-video match (0.10), trend urgency (0.10, the student's marks in those topics are falling) and faculty priority (0.15). Scores are heuristic and configurable, never probabilities. Once enough teacher decisions exist, an optional learned ranker (LightGBM) re-orders the list.
6. **Explanations.** Every recommendation lists the matched and unmatched topics, the gaps it closes, prerequisite fit, availability, data freshness and the weight breakdown, and says when data is incomplete.
7. **Learning path.** The recommended courses are ordered by prerequisite edges (a NetworkX graph; cycles and missing data are reported, edges are never guessed) and fitted to real run dates. Self-paced courses can start any time.
8. **Minor Degree.** Eligibility is read from rules stored in the database (here the VTU rules: semester 4 or later, CGPA at least 5.0, no backlogs) and computed from the student's grades on the VTU 10-point scale.
9. **Evaluation and feedback.** Teacher labels, accepts and rejects, and explanation ratings feed an evaluation report (precision/recall/F1, P@5, NDCG@5, path feasibility, Cohen's kappa). A value is withheld when there are too few samples, never estimated.
10. **Security.** Three roles (student, faculty, admin) enforced on the server; CSRF tokens on every change; hashed passwords; rate-limited login; every action in the activity log.

---

## Part 2. What is real and what is synthetic

| Data | Real or synthetic | Where it comes from |
|---|---|---|
| Course catalogue: 532 courses (316 NPTEL Computer Science and Engineering, 216 MIT OCW EECS), 2,887 weekly modules, 309 runs (82 starting in 2027) | **Real**, not verified by a person | Read from nptel.ac.in and ocw.mit.edu on 15 Dec 2026 by the app's own collector. Each record keeps its source URL. File: `database/demo/data/catalogue_snapshot.json` |
| VTU 2022-scheme CSE courses of semesters 3 to 6 (16 courses, codes, titles, credits) | **Real** | VTU 2022 CSE scheme of teaching (published copy at mite.ac.in). File: `database/demo/data/vtu_cse_2022_semesters_3_to_6.csv` |
| VTU grade scale (O 10, A+ 9, A 8, B+ 7, B 6, C 5, P 4, F 0) and Minor Degree rules | **Real** (VTU regulations) | Migration 026 |
| The 10 elective subjects (MCSE311 to MCSE334) and their syllabi | **Real topics** | The college seed (`database/seed_college.py`); each syllabus is the subject's NPTEL weekly outline |
| Syllabus PDFs in `database/demo/data/syllabi/` | Made from real outlines | Generated by the builder for the upload demo |
| 10 faculty, 100 students, their names and USNs | **Synthetic** | College seed |
| Topic marks, past-semester grades | **Synthetic**, consistent per student | Fixed random seed (20261215): a strong student stays strong across subjects and semesters |
| Teacher decisions (keep/remove matches, labels, declines, publish), student answers, change-request reasons, ratings, feedback | **Synthetic**, from stated rules | See `docs/ASSUMPTIONS.md` A-97 |
| 5 prerequisite edges | **Synthetic** (marked in the app as "Demo data: entered as the teacher's judgement") | The builder |
| Activity log (about 2,600 entries) | Produced by the real app | Every step above went through the real API as the real user |

While the app runs on the demo database, every page shows a banner: *"Demo database: people, marks and decisions are synthetic. The course catalogue is real (NPTEL, MIT OCW)."* Say this at the start of the presentation.

**Not in the demo data:** intro-video analysis (the "video match" reason). NPTEL does not publish transcripts or downloadable video for these courses, and YouTube cannot be reached from the build, so no video data was invented. The reason shows "No analysed introduction video, so it was not used", and the remaining weights are renormalised. You can show the feature live (Part 5, step 9).

---

## Part 3. Setup

### Build the demo database (once, a few minutes)

The demo database is a **separate file**, `database/demo/deeplearnedu-demo.db`, with its uploads in `database/demo/uploads/`. Your real database (`database/deeplearnedu.db`) is never opened for writing.

In the project folder, with the app stopped:

```bat
.venv\Scripts\python.exe database\demo\build_demo_db.py build
```

It asks for **one password for every demo account** (admin, faculty and students). Pick one for the presentation; it is not stored anywhere else. It needs the embedding model in `models/all-MiniLM-L6-v2` (see `docs/OFFLINE_MODEL.md`); the build does not download it.

Other commands:

| Command | What it does |
|---|---|
| `build_demo_db.py build --from-real` | Starts from a read-only copy of your real database (keeps your catalogue and accounts) and adds the demo on top |
| `build_demo_db.py check` | Prints what the demo database holds (counts per table) |
| `build_demo_db.py remove` | Deletes the demo database and its uploads after a backup (type `REMOVE` to confirm) |

Building again replaces the demo database with an identical one (same input, same seed); the previous file is backed up to `database/demo/backups/` first. If a build fails, the previous demo database is left as it was.

### Start the app on it

```bat
run.bat demo
```

Then open **http://127.0.0.1:5080**. This mode sets the demo database and uploads folder, turns off the scheduled catalogue collection and the model download, and shows the demo banner. `run.bat` without `demo` still starts the app on your real database at the usual port.

### Logins

All demo accounts use the password chosen at build time.

| Role | Username | Use it to show |
|---|---|---|
| Admin | `demo.admin` | Overview, people, catalogue, course matching, recommendations of all subjects, change an accepted course, Minor Degree rules, model and thresholds, evaluation, activity log |
| Faculty, MCSE331 Introduction to Machine Learning | `akash.desai` (Dr. Akash Desai) | **Main faculty account.** Two approved syllabus versions to compare, classic per-student recommendations with feedback, change requests, an administrator's change |
| Faculty, MCSE332 Deep Learning | `shreya.menon` | A PDF syllabus draft waiting for review ("2027 PDF draft") |
| Faculty, MCSE333 Cloud Computing | `rahul.shetty` | A scanned PDF whose extraction failed ("Scanned copy") |
| Faculty, MCSE313 Responsible & Safe AI Systems | `pooja.hegde` | 30 recommendations run but **not yet published** (Publish live) |
| Faculty, MCSE322 Computer System Optimizations for ML | `deepa.joshi` | Same: proposed, not published |
| Other faculty | `keerthana.hegde` (MCSE311), `meera.rao` (MCSE312), `spoorthi.patil` (MCSE321), `lakshmi.iyer` (MCSE323), `chetan.naik` (MCSE334) | Their subjects are run and published |
| Student | `1dl23cs003` Bhavana Iyer | **Main student account.** CGPA 7.3, meets the Minor Degree rules; one accepted course, one change request answered with a new course she accepted; classic recommendations with explanations; a feasible learning path with Jan 2027 runs |
| Student | `1dl23cs006` Rohan Bhat | Three published courses waiting for an answer: shows the Accept / Request change pop-up live |
| Student | `1dl23cs013` Aditi Murthy | Accepted course changed by an administrator, with the reason |
| Student | `1dl23cs084` Pooja Rao | CGPA 4.43 and 2 backlogs: does not meet the Minor Degree rules |
| Student | `1dl23cs054` Abhishek Sharma | CGPA 4.44 with no backlogs: fails only the CGPA rule |
| Student | `1dl23cs022` Nikhil Verma | Highest CGPA (9.92) |
| Student | `1dl23cs033` Riya Prasad | A learning path that is not feasible as recorded, with the reason |

Student usernames are the USN in lower case (1DL23CS001 to 1DL23CS100). Faculty usernames are `firstname.lastname`.

**Tip:** pages that list subjects start with the first course alphabetically (a VTU core course such as BCS301). Pick an **MCSE** subject from the course selector; the demo story is on the 10 electives.

### Remove it after the presentation

```bat
.venv\Scripts\python.exe database\demo\build_demo_db.py remove
```

Nothing in your real database changes, so there is nothing else to clean up.

---

## Part 4. The user interface, role by role

Common to every page: a sidebar (collapses into a menu on a phone), a theme switcher (Galaxy, Starry night, Moon, Sky), loading, empty and error states on every list, a confirmation before anything destructive, and keyboard and screen-reader support. Every chart has a **Data table** section with the numbers behind it. Every number on a dashboard comes from a database query.

### Public pages

- **Home** (`/`): what the system does and a live system status (database, embedding model, catalogue). If something is missing, it says what to fix.
- **Sign in** (`/login.html`): username and password. Five failed attempts within 15 minutes block further tries for that username or address (rate limit).

### Administrator

| Menu | Page | What it does |
|---|---|---|
| Overview | **Overview** | Counts and charts: people and records, syllabus versions by status, topic assessments, catalogue (verified / not verified / stale, upcoming / running / ended / self-paced runs), matching labels, recommendation runs, path feasibility, Minor Degree rules. Below: the **Activity log** with a filter by action and paging. |
| People | **Users** | Create, edit, deactivate users of any role; select all; reset passwords. |
| People | **Faculty** | Faculty profiles (designation, expertise) and the subjects each one teaches. |
| People | **Students** | Student profiles: USN, program, semester, grade scale; bulk actions. Opens a student's record (grades, SGPA, CGPA, backlogs). |
| Academics | **Institution** | Departments, programs and academic periods (2024-25 ODD/EVEN, 2025-26 ODD/EVEN in the demo). |
| Academics | **Courses** | The college's courses (16 VTU core courses and the 10 MCSE electives) with credits and semester. |
| Academics | **Course matching** | For each subject, the NPTEL / MIT courses matched to it: **Auto match**, **Keep**, **Remove**, add one by hand. Teachers do the same for their own subjects. |
| Academics | **Recommendations** | Every subject's recommendations in one place, filterable by status. The admin can **change an accepted course** (with a reason); the student then sees "Set by an administrator". |
| Academics | **Minor Degree rules** | Rule sets: criteria, operator, value, source document, status ("Awaiting institutional confirmation" or confirmed). **Make active**, **Retire**. The demo uses the VTU rule set. |
| Data | **Courses (NPTEL & free)** | The catalogue: search, filter by provider, verified flag, last-verified date, source link; edit or verify a record; weekly modules and runs. |
| Data | **Course catalogue** | The collector: **Collect now**, **Stop**, settings, recent collections, and "Sites not collected, and why" (sites whose terms or robots.txt do not allow it). Turned off in demo mode. |
| Data | **CSV / Excel import** | Import users, courses, enrolments and grades, topic marks, catalogue: check the file first (row-by-row errors), then commit. |
| Advanced | **Settings** | Tuning values (mastery threshold, minimum samples, and so on). |
| Advanced | **Matching & model** | Embedding model status (**Load now**), similarity thresholds and **Evaluate active thresholds** against teacher labels (precision, recall, F1), recommendation weights and weight sets, faculty feedback, optional feedback-based weight updates. |
| Advanced | **Multimodal AI** | Upload a course's intro-video transcript or media; shows "What the video says", "What the video shows", and "How the AI decided" for one ranked list. |
| Advanced | **Knowledge graph** | The academic knowledge graph (departments, programs, courses, syllabus versions, topics, outcomes, catalogue modules, students): find a node, explore its neighbourhood, a health check that the counts match the database. |
| Advanced | **Evaluation** | The evaluation report (see the faculty Evaluation page below). |

### Faculty

| Menu | Page | What it does |
|---|---|---|
| Teaching | **Overview** | Tabs: **Overview** (courses I teach, counts), **Teaching needs** (flag gap topics with a priority; these feed the "faculty priority" reason), **Profile** (about me, expertise). |
| Teaching | **My courses** | The teacher's subjects with matched external courses, descriptions and pictures; **Auto match**, **Keep**, **Remove**, **Add course**; "Best-fitting matched course per student". |
| Teaching | **Run & publish** | The recommendation workflow per subject. Tabs **Proposed**, **Requests**, **History**. **Run recommendations**, **Publish selected**, **Publish all proposed**, **Decline** (with a reason), **Rerun for this student** after a change request, **Retrain** the ranker. Each row shows the course, fit score, confidence and gaps it closes. |
| Teaching | **Syllabi** | Syllabus versions per subject: **Upload PDF and extract**, **Create empty draft**, **Review** a draft (topics next to the PDF text, edit, approve or reject). Status: Draft, Approved, Rejected, Extraction failed. |
| Teaching | **NPTEL matching** | Pick an approved version, **Run matching**: per topic the closest weekly modules with cosine similarity and band. **Label this match** (Match / Partial / No match). |
| Teaching | **Compare versions** | Version A vs version B of a syllabus: topics added, removed, reworded, moved unit, unchanged; outcomes and outcome links; NPTEL courses matched in each. |
| Students | **Competency** | Record one topic score or import many (CSV / Excel template); class summary by topic; a student's mastery per topic, with "Insufficient evidence" where there is none. |
| Students | **Recommendations** | Per student: **Generate recommendations** (classic, per student across subjects), "Why this course?", the score calculation, **Accept / Reject** with a reason, rate the explanation, build the learning path, see Minor Degree eligibility. |
| Data | **Prerequisites** | Add or remove prerequisite edges (course or catalogue course, with the source of the information); **Graph check** for cycles and missing data. |
| Data | **Knowledge graph** | Same explorer as the admin's. |
| Data | **Evaluation** | Matching F1 against labels, P@5 and NDCG@5 of recommendations, learning-path feasibility, explanation ratings, acceptance rate, kappa between teachers. Values with too few samples are withheld. |

### Student

One page, **My progress**, with tabs (each has its own link, for example `#competency`):

| Tab | What it shows |
|---|---|
| **Overview** | Summary cards: CGPA and SGPA by period, topic competency and topic gaps, recommended courses, learning path status, Minor Degree result, each with a link to its tab. |
| **Subjects** | For each subject, the course the teacher published: fit score, confidence, gaps it closes, **Course details** and **Why this course fits me**. **Accept** or **Request change** (with a reason). When something waits, a pop-up asks on arrival. Status: Waiting for your answer, Accepted, Change requested, Set by an administrator. |
| **Record** | Enrolments and grades per period, SGPA by period, CGPA ("How CGPA is calculated"), credits earned, backlogs. |
| **Topics** | Mastery per topic of each subject; gaps highlighted; "Insufficient evidence" where there are no marks. |
| **Courses** | Classic recommendations: matched and unmatched topics, gaps covered, prerequisite fit, availability, data freshness, weight breakdown, official page link; rate how useful the explanation was. |
| **Path** | The learning path: courses in prerequisite order with their runs (for example Jan 2027) or "Self-paced: start any time", and the status: Feasible, Feasible with unknowns, Not feasible as recorded (with the reason). |
| **Minor Degree** | Each criterion with required and actual values and pass / fail, the overall result, and notes (provisional rules, CGPA formula). |

---

## Part 5. The demo script (about 20 minutes)

Before you start: `run.bat demo`, open http://127.0.0.1:5080 in one browser window and a private window (to switch accounts without signing out). Keep this guide open.

### 1. The idea and the stack (1 min)

**Home page.** Point at the system status (database, model, catalogue all green) and the demo banner.

*Proves:* runs offline on one PC, no paid APIs; the demo data is labelled.

### 2. Administrator: the institution at a glance (3 min)

Sign in as `demo.admin`.

1. **Overview.** 100 students, 10 faculty, 13 syllabus versions (11 approved, 1 draft, 1 extraction failed), about 6,800 topic assessments, 532 catalogue courses, recommendation runs, path feasibility. Open a chart's **Data table**.
2. Scroll to the **Activity log**; filter by an action such as `v2_recommendations_published`.
3. **Courses (NPTEL & free).** Search "Deep Learning": NPTEL and MIT records, each with source URL, "Not verified", runs (an upcoming Jan 2027 run).
4. **Course catalogue.** Recent collections and "Sites not collected, and why".

*Proves:* every number is a database query; the catalogue is real, collected politely, traceable to its source and never treated as verified until a person does it.

### 3. Faculty: syllabus to matching (4 min)

Sign in as `shreya.menon` (MCSE332 Deep Learning).

1. **Syllabi.** Open "2027 PDF draft": **Review** shows extracted topics next to the PDF text. Approve or leave it; explain that only approved topics feed the AI.
2. Sign in as `rahul.shetty` (MCSE333): the "Scanned copy" shows **Extraction failed** with the reason. No topics were invented.
3. Sign in as `akash.desai` (MCSE331). **Compare versions**: version A "NPTEL-106106139", version B "2027 revision": one topic removed, two added, course outcomes CO1 and CO2 linked. The old version is unchanged.
4. **NPTEL matching.** Pick the approved MCSE331 version: each topic's closest weekly modules with similarity and band; open **Label this match**.

*Proves:* PDF extraction is a reviewed draft, failures are shown, versions are immutable and comparable, similarity is evidence with configurable bands.

### 4. Faculty: course matching and the recommendation workflow (4 min)

Still `akash.desai`.

1. **My courses.** MCSE331 has two kept matches: NPTEL *Introduction to Machine Learning* (106106139) and MIT *Machine Learning* (6.867). Show **Auto match** results with **Keep** / **Remove**.
2. **Run & publish**, subject MCSE331. **History**: published, accepted and declined rows with reasons. **Requests**: change requests with the student's reason (for example "The exam date clashes with my internal assessments; please suggest another course."). Show **Rerun for this student**.
3. Sign in as `pooja.hegde` (MCSE313). **Run & publish**: 30 proposed rows. Select a few and **Publish selected**, or **Decline** one with a reason.
4. **Overview > Teaching needs**: flagged gap topics with priority (they feed the faculty priority reason).

*Proves:* the teacher stays in control (run, review, publish, decline with reason); students can push back; every step is logged.

### 5. Faculty: per-student evidence and explanations (3 min)

As `akash.desai`:

1. **Competency**, MCSE331: class summary by topic; open Bhavana Iyer: mastery per topic, gaps below 0.6.
2. **Recommendations**, student Bhavana Iyer: the recommended courses with **Why this course?**: matched topics, gap topics covered, prerequisite fit, availability (run dates), data freshness and the **weight breakdown** that adds up to the score. Show the accept / reject feedback and the explanation rating.
3. **Prerequisites**: the 5 edges (marked as the teacher's judgement), **Graph check**.

*Proves:* recommendations are explained by real computed factors, scores are heuristic weights (not probabilities), prerequisites are explicit edges.

### 6. Student: answering and the explanation (3 min)

Sign in as `1dl23cs006` (Rohan Bhat).

1. On arrival a pop-up lists three courses waiting for an answer. Close it with **Later**.
2. **Subjects**: open **Why this course fits me** on one, then **Accept** it. On another, **Request change** and type a reason. (Back as the teacher, the request appears under **Requests**.)

Sign in as `1dl23cs003` (Bhavana Iyer).

3. **Subjects**: MCSE311 accepted; MCSE331 shows her change request and the new course (MIT *Machine Learning*) she accepted in round 2.
4. **Courses**: the classic recommendations with full explanation; rate one.
5. **Path**: Feasible, courses ordered by prerequisites, Jan 2027 runs, and self-paced MIT courses "start any time".

Optional: `1dl23cs013` (Aditi Murthy) shows "Set by an administrator" with the HOD's reason; `1dl23cs033` (Riya Prasad) shows a path that is not feasible as recorded, with the reason.

*Proves:* the student sees why, can disagree with a reason, and gets a plan tied to real course dates.

### 7. Student: record and Minor Degree (2 min)

1. As `1dl23cs003`: **Record**: grades per semester (VTU letters), SGPA by period, CGPA 7.3, no backlogs. **Minor Degree**: semester, CGPA and backlog rules all pass.
2. As `1dl23cs084` (Pooja Rao): CGPA 4.43, 2 backlogs, two rules fail.
3. As `1dl23cs054` (Abhishek Sharma): no backlogs but CGPA 4.44, so only the CGPA rule fails.

*Proves:* eligibility comes from stored rules and real grade data; each result shows required vs actual.

### 8. Evaluation (2 min)

As `akash.desai` or the admin, **Evaluation**. On the demo data it shows roughly: matching F1 0.47 on 171 labelled pairs, P@5 0.53 and NDCG@5 1.0 over 10 runs, path feasibility 90 percent, explanation ratings mean 4.2 (20 ratings), teacher acceptance 46 percent, teacher agreement kappa 0.53 (feedback) and 0.68 (labels).

Say clearly: these numbers come from **synthetic** teacher judgements, so they show that the evaluation works, not how good the model is. Values with too few samples are withheld.

Then **Matching & model**: **Evaluate active thresholds** recomputes precision, recall and F1 against the labels.

### 9. Optional live extras

- **Multimodal AI** (admin): upload a short transcript you wrote (.txt, .srt, .vtt or .pdf) for a course's intro video and analyse it; a recommendation run after that can use the "video match" reason for that course.
- **Run & publish > Retrain** (teacher): trains the learned ranker on the recorded accept / change / decline decisions (the demo has enough: at least 30 decisions in 5 groups) and shows its check; recommendations can then use it.
- **CSV / Excel import**: check `database/demo/data/import_past_courses.csv` (it is already imported, so the check reports existing rows).
- **Knowledge graph**: find "MCSE331" and explore two steps.
- Resize the browser to phone width: the sidebar becomes a menu and tables scroll.

---

## Part 6. Known limits and likely questions

**Known limits of the demo**

- People, marks and decisions are synthetic (see Part 2). The evaluation numbers are therefore a demonstration of the method, not a result.
- The catalogue snapshot is from 15 Dec 2026. 4 of the 10 subjects' NPTEL courses (106103001, 106105218, 106106472, 106108003) have no Jan 2027 run announced; the app shows that honestly.
- No intro-video data (see Part 2).
- `run.bat demo` and `--from-real` were written for Windows and tested here on Linux with the same commands; check them once on the presentation PC the day before.

**Likely questions**

- *Is the similarity score a probability that the courses are equivalent?* No. It is cosine similarity between embeddings, used as evidence. Bands are calibrated against teacher labels.
- *Can a student with high marks but no topic data get a mastery score?* No. The app shows "Insufficient evidence".
- *Does feedback change the model?* Only when an admin creates a weight set from feedback (with a minimum sample size) or a teacher retrains the ranker; otherwise feedback is stored for evaluation.
- *What if the model is missing?* The status page says so, matching is disabled with a clear message, and `docs/OFFLINE_MODEL.md` explains the offline install.
- *Where are the Minor Degree thresholds from?* The VTU rule set stored in the database (Minor Degree rules page), with its source and status.
- *Can the demo damage the real data?* No. It is a separate file; the builder refuses to write to the real database path, and `--from-real` only reads it.
