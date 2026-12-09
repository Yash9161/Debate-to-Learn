# DeepLearnEdu

Explainable, competency-based academic recommendation platform (final-year project).

Status: **all 14 planned phases complete, plus Phase 15 (course catalogue collection)** (academic records, PDF syllabus extraction with faculty review, NPTEL data, semantic matching, topic-level competency, heuristic recommendations with explanations and confidence, learning paths, knowledge graph, configurable Honours rules, role dashboards, faculty feedback with gated weight updates, syllabus version comparison, an evaluation report, one-click Windows setup, and automatic collection of NPTEL and MIT OpenCourseWare courses for recommendations). What is implemented and tested, requirement by requirement: `docs/STATUS.md`.

| Document | For |
|---|---|
| `docs/INSTALL_WINDOWS.md` | installing on a new PC, offline install, troubleshooting |
| `docs/USER_GUIDE.md` | what each role does on each page |
| `docs/DEMO_SCRIPT.md` | a 15-minute walk-through for the review |
| `docs/OFFLINE_MODEL.md` | the embedding model, with and without internet |
| `docs/API.md` | every API endpoint and who may call it |
| `docs/SECURITY_REVIEW.md` | security controls and open items |
| `docs/ASSUMPTIONS.md`, `docs/suggestions.md` | decisions taken, and ideas outside the requirements |

## Quick start (Windows)

1. Install **Python 3.12 or 3.13, 64-bit** from python.org and tick "Add python.exe to PATH". Python 3.10 and 3.11 are not supported by the pinned packages.
2. Double-click **`run.bat`** in this folder.

It creates `.venv`, installs the exact package versions, writes `.env` with a random `SECRET_KEY`, creates the database, asks for the first admin account, then starts the app and opens http://127.0.0.1:5000. Run it again any time: finished steps are skipped and data is kept.

No XAMPP, no database server, no paid APIs.

```powershell
.\run.bat test
```

Checks the installation on a temporary database.

## Manual setup (PowerShell, from the project folder)

```powershell
py -3.13 -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
```

```powershell
.venv\Scripts\python.exe -m backend.utils.setup_helper env
```

The last command creates `.env` from `.env.example` with a random `SECRET_KEY`.

```powershell
.venv\Scripts\python.exe database\init_db.py
```

This creates or upgrades `database/deeplearnedu.db`; it is safe to run again and data is kept. The schema is `database/schema.sql` plus `database/migrations/NNN_*.sql`.

```powershell
.venv\Scripts\python.exe database\create_admin.py --username admin --full-name "Your Name"
```

This creates the first administrator. It prompts for the password; there is no default.

```powershell
.venv\Scripts\python.exe run.py
```

Then open http://127.0.0.1:5000. Each role (student, faculty, admin) lands on its own dashboard.

Optional SAMPLE data (fictional, flagged `is_sample=1`, shown with a badge):

```powershell
.venv\Scripts\python.exe database\seed_sample_data.py
```

To remove it again:

```powershell
.venv\Scripts\python.exe database\seed_sample_data.py --remove
```

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

## Packages

`requirements.txt` lists the direct dependencies. `requirements-lock.txt` pins every package, including indirect ones, to the versions tested; `run.bat` installs from the lock file.

## Layout

| Folder | Contents |
|---|---|
| `frontend/` | static UI |
| `backend/` | Flask app: routes, services, ai, models, database, utils, tests, smoke test |
| `database/` | schema, migrations, init, admin and seed scripts |
| `uploads/`, `models/` | runtime data, not committed |
| `docs/` | requirements, design and guides |
