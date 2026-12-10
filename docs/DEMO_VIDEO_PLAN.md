# Demo video plan: DeepLearnEdu in Supademo (60 to 90 seconds)

Audience: students and faculty of an engineering college, and your project reviewers.
One message: **see which NPTEL courses close your gaps, and why.**
Copy follows `DESIGN.md`: plain, active, sentence case, no unsupported claims, no exclamation marks.

## 1. Storyline (8 steps, about 70 to 90 s)

| # | Page | Exact click | What the viewer sees |
|---|---|---|---|
| 1 | `/` (landing) | Wait 3 s on the catalogue panel, then click **Sign in to continue** | Live totals: courses, weekly lessons, courses per source, last collection date |
| 2 | `/login.html` | Type the student username, type the password, click **Sign in** | Lands on **My progress** with the Overview and its next-step card |
| 3 | `/student/index.html` | Click the **Topics** tab | Topic gaps with mastery from faculty assessments |
| 4 | same page | Click the **Courses** tab | Ranked recommendations: "Covers N of M gap topics", score, confidence, **Official page** link |
| 5 | same page | On the first card click **Why this course?** | Explanation: matched topics, **How the score was calculated**, things to be aware of |
| 6 | same page | Click the **Path** tab | Study roadmap in prerequisite order (see warning B below) |
| 7 | `/faculty/recommendations.html` | Pick the student in **Student**, open **Faculty feedback** on the first card, choose **Accept**, click **Save feedback** | Toast "Feedback saved." |
| 8 | any end screen | Add a text-only end card in Supademo | Closing text, no link |

## 2. Captions (max 12 words) and voiceover (max 25 words)

| # | Caption | Voiceover |
|---|---|---|
| 1 | Start from the real NPTEL and MIT course catalogue. | DeepLearnEdu starts from a real catalogue, collected from official NPTEL and MIT OpenCourseWare pages. Every course keeps its source link. |
| 2 | Sign in with your account. | A student signs in and lands on a short overview: record, topic gaps and the next step. |
| 3 | Gaps come from topic-level marks. | Gaps come from topic-level assessments that faculty record. CGPA alone is never treated as proof of mastery. |
| 4 | Courses ranked by the gaps they cover. | Courses are ranked by how many gap topics they cover. Each card links to the official course page. |
| 5 | See why each course is suggested. | Every recommendation explains itself: matched topics, the score breakdown and what is uncertain. Scores are rankings, not probabilities. |
| 6 | Turn the ranking into a study roadmap. | The learning path orders recommended courses by prerequisites and flags unknown run dates instead of guessing. |
| 7 | Faculty accept, reject or correct each recommendation. | Faculty review every recommendation and accept, reject or correct it. Their feedback is stored for evaluation. |
| 8 | See which courses close your gaps. | See which NPTEL courses close your gaps, and why. Ask your college to try it. |

Total voiceover: 138 words, about 60 s of speech plus pauses.

## 3. Pre-recording checklist

**Facts from a dry run of this exact path** (on a copy of your database, with the real model and the real 6,067-course catalogue, using the fictional test fixture on the copy only):
matching took **791 s (13 minutes)** on this PC the first time; recommendations, roadmap, explanation and faculty feedback each took under 1 s; the top courses all had official links.

**Accounts (create by hand in the app, as VASANT):**
1. Sign in as `VASANT` once and change the password now, so the forced password dialog does not appear while recording.
2. **Users**: create one faculty account and one student account. Use your own name or a consenting classmate. No fake people.

**Real records to create, in this order** (all real; nothing fictional goes into the app):
1. **Institution**: your department, programme, academic period, and your institution's grade scale (it may stay "awaiting confirmation").
2. **Courses**: one real course.
3. **Faculty** page: the faculty profile and its course and period. **Students** page: the student profile (programme, grade scale) and the enrolment in that course.
4. **Syllabi** (as faculty): upload the course's real text-based PDF, review the draft topics, **Approve** it.
5. **Competency** (as faculty): record real topic-level marks for the student (**Record scores**, or a CSV on **CSV / Excel import**). The student needs a few real gaps, so use marks from real quizzes; if the real marks are all high, there are no gaps and nothing to recommend.
6. **NPTEL matching** (as faculty): click **Run matching** for the approved syllabus. **Do this a day before and keep the PC plugged in** (13 minutes).
7. **Courses** tab (as student): **Generate recommendations**. **Path** tab: **Build learning path**. Then give one real piece of feedback as faculty if you want the toast on camera.

**Window and screen:** Chrome, a clean profile with extensions off except Supademo, window set to **1280 x 720**, zoom 100%, one tab. Hide the bookmarks bar (Ctrl+Shift+B). Turn on Windows Focus assist (do not disturb) and close chat apps. Turn off the browser's save-password prompt.

**Blur in Supademo:** the account name and avatar in the top bar, the username you type, the **Student** field (name and roll number), student names on cards or records, and any email. Do not show the **Users** page, the **Activity log** (it shows IP addresses), or the password field.

**Check before recording (what I found):**
- **A. The app is empty today.** Your database has only the catalogue and two admin accounts. Every page shows an honest empty state until the records above exist, so there is nothing to record yet.
- **B. The roadmap may read "infeasible" or show "date unknown".** In the dry run the roadmap came out infeasible: collected courses often have no run dates, and the app will not guess. This is correct behaviour, not a bug, but it is a poor ending for a demo. Before recording, open **Courses (NPTEL & free)** and filter by **Running now** or **Upcoming run**, and check that your top recommended courses have run dates. If the roadmap still reads infeasible, **skip step 6**; I will not fake it.
- **C. A non-NPTEL course can rank first.** The catalogue also holds 2,585 MIT OpenCourseWare courses, and in the dry run an OCW course ranked first. If that happens, change the step 4 voiceover to "NPTEL and MIT OpenCourseWare courses", or hide those courses one by one on **Courses (NPTEL & free)** with **Hide / unhide**. There is no bulk hide.
- **D. Sign-in rate limit.** Do not mistype the password several times; sign-in is rate-limited.
- **E. Skip the Honours tab.** The rules are "Awaiting institutional confirmation", which is correct but not demo material.
- **F. The student-without-profile message is fixed.** An account with no profile now says so instead of showing an error.

**What I could not check:** your own data on screen (I used a fictional fixture on a copy), the Supademo recorder itself (your Supademo account has no workspace yet), and the faculty feedback click in a browser with your real records (I checked it through the API; the earlier browser click tests passed).

## 4. Recording checklist for Supademo

1. Create a workspace in Supademo first (your account has none). Install the Chrome extension, and record **tab mode**.
2. **Take 1, one continuous take:** steps 1 and 2.
3. **Take 2, one continuous take, as student:** steps 3 to 6. Pre-generate everything first; click only the tabs and **Why this course?** on camera.
4. **Take 3, separate take, as faculty:** step 7. Merge it after take 2 in the editor (the account changes).
5. **Zoom:** step 1 on the figures panel; step 4 on "Covers N of M gap topics" and the **Official page** link; step 5 on **How the score was calculated**; step 6 on the roadmap list; step 7 on the feedback box and the toast.
6. **Voiceover:** use Supademo's AI voiceover per step, paste the lines above, one neutral voice, normal pace.
7. **Last step:** an end card with the closing text below and **no button link** (the app is not hosted; see section 5).

## 5. Closing text (the app is not hosted, so there is no link)

- **End card text:** See which NPTEL courses close your gaps, and why.
- **Second line:** DeepLearnEdu · Final-year engineering project
- **No button.** The app runs only on your PC (`localhost`), which viewers cannot open, so a link would be dead for them. Add a link to your project report or repository later if you have one; do not link to `localhost`.
- If you host the app later, add a **Sign in** button pointing at the hosted sign-in page.

## Features the plan does not use because they do not exist

No self-registration ("Get started"), no demo video inside the app, no mobile recording in this plan, and no feedback-based learning (feedback is stored for evaluation unless an admin enables it).

## 6. Recording the video automatically (instead of recording by hand)

`tools\demo_video\make_demo_video.py` records the real app in Chrome (1280 x 720), adds the captions above, narrates the voiceover lines with an offline Windows voice, blurs the account name, username, password and student name, adds the end card, and writes one `.mp4`. It creates no data. It checks first that the real recommendations exist and stops with a list of what is missing if they do not. It has been tested only on a throwaway copy of the database with fictional test data; no video from that test was kept.

In a PowerShell window in the project folder (the app must be running on port 5000):

```powershell
$env:DEMO_STUDENT_USER = "<demo student username>"; $env:DEMO_STUDENT_PW = "<its password>"
$env:DEMO_FACULTY_USER = "<demo faculty username>"; $env:DEMO_FACULTY_PW = "<its password>"
tools\venv\Scripts\python.exe tools\demo_video\make_demo_video.py --check
tools\venv\Scripts\python.exe tools\demo_video\make_demo_video.py
```

- `--check` only runs the preflight. The video is `tools\demo_video\deeplearnedu_demo.mp4`.
- Step 7 selects **Accept** but does not click **Save feedback**, so no feedback is written. Add `--save-feedback` to save it and show the toast.
- Step 6 is skipped automatically when the roadmap is infeasible or not built; the script does not fake it.
- Length: about 95 s without step 6, about 105 s with it. The voice is a plain Windows voice, not Supademo's AI voice.

### Demo video made with dummy data (at your request)

- `tools\demo_video\build_demo_db.py` copies the real database to `tools\demo_video\demo.db` and adds one fictional student, course, approved syllabus and marks, with the real catalogue kept. The real database is not touched.
- `tools\demo_video\prepare_demo.py` runs NPTEL matching (about 15 minutes), then the student's recommendations and learning path, on that copy.
- Start the app on the copy: `$env:DATABASE_PATH="tools/demo_video/demo.db"; $env:PORT="5058"; .venv\Scripts\python.exe run.py`, then record with `--demo-note`, which labels the student and marks as fictional on screen and on the end card.
- Result: `tools\demo_video\deeplearnedu_demo.mp4`, 104 s, roadmap step skipped because the roadmap was infeasible.
