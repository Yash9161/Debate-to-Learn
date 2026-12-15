# Client demo: running DeepLearnEdu on the fictional demo copy

> **Superseded by `docs/DEMO_GUIDE.md`**, which uses a complete demo database (10 faculty, 100 students, every feature) built by `database/demo/build_demo_db.py` and started with `run.bat demo`. This page describes the older one-student copy.

The real database holds no student, course or syllabus yet (only the real course catalogue and the administrator accounts), so a live demo on it would show empty screens. For the client demo, run the app on the **separate demo copy** `tools\demo_video\demo.db`: one **fictional** student, course, syllabus and marks, plus the **real** catalogue of 6,067 NPTEL and MIT OpenCourseWare courses. Every page then carries a label saying so. The real database is never opened by this setup.

## 1. Start the demo (about 10 seconds)

In PowerShell, in the project folder:

```powershell
$env:DATABASE_PATH = "tools/demo_video/demo.db"
$env:PORT = "5080"
$env:CATALOG_SCHEDULER = "0"
$env:ALLOW_MODEL_DOWNLOAD = "0"
$env:DEMO_NOTICE = "Demo data: the student, syllabus and marks are fictional. The course catalogue is real."
.venv\Scripts\python.exe run.py
```

Open **<http://127.0.0.1:5080>**. Keep the window open; press Ctrl+C to stop. Use port **5080**: Chrome refuses 5060 ("unsafe port"). `CATALOG_SCHEDULER=0` stops the app from collecting courses from the internet in the middle of the demo. The environment variables last only for that PowerShell window.

## 2. Logins (demo copy only)

| Role | Username | Password | Use for |
|---|---|---|---|
| Student | `demo_student` | the demo password (see below) | Overview, Topics, Courses, Path |
| Faculty | `PREETHAM` | the demo password (see below) | Recommendations review, Syllabi, NPTEL matching, Competency |

The demo password is the one you chose when the copy was built (the `PW` value near the top of `tools\demo_video\build_demo_db.py`); it is **not written in this repository** and exists only inside the demo copy. The real `PREETHAM` account in the real database has a different password. For an administrator view, the demo copy also holds the real `VASANT` account with its real password.

## 3. Suggested run (8 to 10 minutes)

1. **Home** (`/`): the live catalogue figures (6,067 courses, 32,896 weekly lessons, courses per source). Every course keeps its source link and stays unverified until a person checks it.
2. **Sign in as `demo_student`**: the Overview and its next-step card. The label on top says the student is fictional.
3. **Topics**: gaps come from topic-level assessments recorded by faculty. CGPA alone is never used as proof.
4. **Courses**: ranked by the gap topics they cover; open **Why this course?** (matched topics, the score breakdown, what is uncertain; scores are rankings, not probabilities); click **Official page**.
5. **Sign out, sign in as `PREETHAM`**: **Recommendations**, pick the student, open **Faculty feedback** (accept, reject or correct; feedback is stored for evaluation). Show **NPTEL matching** (similarity bands, the labelling of matches) and **Syllabi** (an approved syllabus is frozen).
6. Close on the **Evaluation** page: it shows that figures are withheld until enough judgements exist.

## 4. Know before you start

- **The first recommended course is an MIT OpenCourseWare course** (the page heading says "NPTEL courses"). Say "NPTEL and MIT OpenCourseWare courses" out loud; the catalogue holds both.
- **The learning path is "infeasible"**: the collected courses have no run dates, and the app flags unknown dates instead of guessing. Skip the **Path** tab or explain this honestly.
- **Do not click "Run matching" live:** the first run over the whole catalogue took 13 minutes. It has already been run on the demo copy.
- **Do not show:** the **Users** page (emails), the **Activity log** (IP addresses), the **Minor Degree** tab (its rules are "Awaiting institutional confirmation" because no institution rules are entered).
- **Feedback you save during the demo stays in the demo copy.** To restore it, rebuild the copy (section 5).
- **Sign-in is rate-limited:** do not mistype passwords repeatedly.
- **Browser:** use Chrome at 100% zoom, a window of at least 1280 px wide, bookmarks bar hidden, notifications off (Windows Focus assist).

## 5. Rebuild the demo copy (about 15 minutes, only if you need a clean one)

The copy is made from the real database plus a fictional test student. Run, in the project folder:

```powershell
.venv\Scripts\python.exe tools\demo_video\build_demo_db.py
$env:DATABASE_PATH = "tools/demo_video/demo.db"; $env:PORT = "5080"; $env:CATALOG_SCHEDULER = "0"
Start-Process .venv\Scripts\python.exe -ArgumentList "run.py" -WindowStyle Hidden
$env:DEMO_BASE = "http://127.0.0.1:5080"; $env:DEMO_STUDENT_USER = "demo_student"; $env:DEMO_FACULTY_USER = "PREETHAM"
$env:DEMO_STUDENT_PW = Read-Host "Demo password"; $env:DEMO_FACULTY_PW = $env:DEMO_STUDENT_PW
tools\venv\Scripts\python.exe tools\demo_video\prepare_demo.py
```

`build_demo_db.py` also sets the demo password of `PREETHAM` on the copy only. `prepare_demo.py` runs matching (about 13 minutes), then the student's recommendations and learning path. Stop the hidden server afterwards (Task Manager, or `Get-NetTCPConnection -LocalPort 5080 -State Listen`). `tools\` is not part of the repository, so the copy exists only on the PC where it was built.

## 6. After the demo

Stop the app with Ctrl+C and close the PowerShell window; the variables vanish with it. Your real database was not touched. The recorded video of this demo is `tools\demo_video\deeplearnedu_demo.mp4`.
