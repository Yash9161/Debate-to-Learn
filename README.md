# DeepLearnEdu

Explainable, competency-based academic recommendation platform (final-year project).

Status: **Phase 13 of 14 complete** (… recommendations, learning paths, knowledge graph, grounded explanations with heuristic confidence, a configurable Honours rules engine, student / faculty / admin dashboards with Chart.js, faculty feedback on recommendations with gated, reversible weight updates, syllabus version comparison, and an evaluation report with explanation ratings). User guide: `docs/USER_GUIDE.md`; API: `docs/API.md`; security review: `docs/SECURITY_REVIEW.md`. Offline model setup: `docs/OFFLINE_MODEL.md`. See `docs/STATUS.md` and `docs/PHASES.md`.

## Requirements
- Windows 10/11, Python 3.10–3.13 (64-bit, from python.org)
- No XAMPP, no database server, no paid APIs

## Setup (PowerShell, from the project folder)

```powershell
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set `SECRET_KEY` to a long random value:

```powershell
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

## Database

```powershell
.venv\Scripts\python.exe database\init_db.py
```

- Creates or upgrades `database/deeplearnedu.db`. It is safe to run again, and data is preserved.
- Schema: `database/schema.sql` (baseline) plus `database/migrations/NNN_*.sql`.

Create the first administrator. It prompts for the password; there is no default password:

```powershell
.venv\Scripts\python.exe database\create_admin.py --username admin --full-name "Your Name"
```

Optional SAMPLE data (fictional, flagged `is_sample=1`):

```powershell
.venv\Scripts\python.exe database\seed_sample_data.py
```

To remove it again:

```powershell
.venv\Scripts\python.exe database\seed_sample_data.py --remove
```

## Run

```powershell
.venv\Scripts\python.exe run.py
```

Then open http://127.0.0.1:5000 and sign in. Each role (student, faculty, admin) lands on its own page. The landing page also shows the live database status from `/api/health`.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

## Layout
`frontend/` static UI · `backend/` Flask app (routes, services, ai, models, database, utils, tests) · `database/` schema, migrations, init and seed scripts · `uploads/`, `models/` runtime data (not committed) · `docs/` requirements and design.
