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
| A-15 | Bootstrap 5 is deferred to P2. The P1 landing page uses a small local CSS file | BRF-01 |
