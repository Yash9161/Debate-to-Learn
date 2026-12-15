# Installing DeepLearnEdu on another PC

DeepLearnEdu needs **only Python**. No XAMPP, no database server, no Node, no paid services. Everything runs on the PC itself, and the web pages are served by the same Python program that runs the app.

**Short version (Windows, internet available):** install Python 3.13, get the project folder, open PowerShell in it and run `.\run.bat`. It sets everything up, asks you to create the first administrator, starts the app and opens `http://127.0.0.1:5000`. The sections below explain each step and what to do when something goes wrong.

## 1. What you need first

| Need | Exact requirement (from the project files) |
|---|---|
| **Operating system** | Windows 10 or 11, 64-bit. The package lock file was made and tested on Windows x64 only. |
| **Python** | **3.12 or 3.13, 64-bit**, from <https://www.python.org/downloads/windows/>. 3.10 and 3.11 do **not** work (the pinned PyTorch and NumPy versions have no packages for them); 3.14 and Microsoft Store Python are not tested. Tick **"Add python.exe to PATH"** in the installer. (`requirements.txt`, `run.bat`) |
| **Node.js** | **Not needed.** There is no `package.json`: Bootstrap, Chart.js, Inter and the icons are included under `frontend\assets\vendor\`. |
| **Database** | **SQLite**, built into Python. One file (`database\deeplearnedu.db`), nothing to install. |
| **Git** | Optional, only to clone the project. Any recent version works (2.56.1 was used here); no version is pinned. A zip copy works without Git. |
| **Internet, first time** | About 400 MB of packages (CPU-only PyTorch is about 200 MB of it) and the 90 MB matching model. Both can be installed offline: see section 9. |
| **Disk space** | About 2 GB free is comfortable (packages, model, database). |

## 2. Get the project

**Option A: Git (preferred).** This project has no online repository yet (no remote is configured), so there is nothing to clone by URL until you push it somewhere. Once you have:

```powershell
git clone <your repository URL> DeepLearnEdu
```

Without an online repository you can still clone straight from the old PC's folder on a USB drive or a network share:

```powershell
git clone E:\path\to\DeepLearnEdu DeepLearnEdu
```

**Option B: zip or folder copy.** Copy the project folder to the new PC (any location; folders with spaces are fine).

**Do not copy these** (they are tied to the old PC, regenerated, or secret):

| Do not copy | Why |
|---|---|
| `.venv\` | The Python environment is tied to the PC and its Python. The new PC builds its own. |
| `__pycache__\` folders, `.pytest_cache\` | Rebuilt automatically. |
| `.env` | It holds your secret key. The new PC makes its own (section 4). |
| `*.db`, `*.db-wal`, `*.db-shm`, `database\backups\` | Database and backup files. To keep your data, move it on purpose (section 6), not by copying the folder. |
| `uploads\` contents | Uploaded files. Move them on purpose too (section 6). |
| `tools\` (including `tools\testdb\`) | Local test tooling and throwaway test databases; ignored by Git and not part of the app. |
| `wheels\` | Only needed for an offline install (section 9). |

A `git clone` already leaves all of these out.

## 3. Set up and start (Windows, PowerShell)

Open PowerShell **in the project folder** (in File Explorer: open the folder, click the address bar, type `powershell`, press Enter).

### The easy way

```powershell
.\run.bat
```

It runs five steps and is safe to run again; data is kept:

| Step | What happens | First time | Later |
|---|---|---|---|
| 1 | Creates the Python environment `.venv` (finds Python 3.13, then 3.12) | about 20 s | skipped |
| 2 | Installs the exact package versions from `requirements-lock.txt` | several minutes | skipped unless the lock file changed |
| 3 | Creates `.env` from `.env.example` with a new random `SECRET_KEY` | instant | kept |
| 4 | Creates or upgrades the database and checks the matching model | instant | instant |
| 5 | If no administrator exists, asks for a username and full name, then asks for a password (hidden); starts the app and opens the browser | | starts directly |

Keep the window open while you use the app. Press **Ctrl+C** to stop it. Other modes: `.\run.bat setup` (set up only, no server) and `.\run.bat test` (set up, then run the installation smoke test on a temporary database).

### The same thing by hand

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
Copy-Item .env.example .env
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Paste the printed key after `SECRET_KEY=` in `.env` (step 4 below explains the file). Then:

```powershell
.venv\Scripts\python.exe database\init_db.py
.venv\Scripts\python.exe database\create_admin.py --username <your username> --full-name "<your name>"
.venv\Scripts\python.exe run.py
```

You do not need to "activate" the environment: the commands above call its Python directly, so PowerShell's script policy never matters.

### macOS and Linux

Not supported and **not tested**. The lock file and `run.bat` are for Windows x64, and the CPU PyTorch build pinned in `requirements.txt` is a Windows/Linux build. If you try anyway, you would use Python 3.12 or 3.13, `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt` (not the lock file), and the same `database/init_db.py`, `database/create_admin.py` and `run.py` commands. Expect to solve package problems yourself.

## 4. The environment file (`.env`)

`.env` holds this PC's settings and its secret key. `run.bat` creates it from `.env.example`; by hand, copy the file (`Copy-Item .env.example .env`). Never commit it, never share it, and never put real passwords in `.env.example`. Every variable the app reads:

| Variable | Default | What it does |
|---|---|---|
| `SECRET_KEY` | (empty) | Signs sign-in cookies. Use a long random value (`run.bat` generates one). If empty, the app starts with a temporary key and everyone is signed out whenever it restarts. |
| `DATABASE_PATH` | `database/deeplearnedu.db` | The SQLite file, relative to the project folder. |
| `UPLOAD_DIR` | `uploads` | Where uploaded syllabus PDFs and multimodal media (intro videos, pictures, transcripts, frame previews) are stored. |
| `MAX_UPLOAD_MB` | `10` | Largest upload accepted (intro videos have their own limit, `multimodal.max_upload_mb`, default 300). |
| `MODEL_DIR` | `models/all-MiniLM-L6-v2` | Where the matching model lives. |
| `ALLOW_MODEL_DOWNLOAD` | `1` | `1` lets the app download the model the first time matching runs; `0` stops downloads (use on an offline PC). |
| `FLASK_DEBUG` | `0` | Leave at `0`. `1` shows detailed errors and restarts on code changes. |
| `HOST` | `127.0.0.1` | `127.0.0.1` means only this PC can open the app. Do not change it unless you understand the risk of exposing it to a network. |
| `PORT` | `5000` | The port. Change it if 5000 is taken (section 10). |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` only when the app is served over HTTPS. |
| `SESSION_LIFETIME_MINUTES` | `120` | Sign-in expires after this many idle minutes. |
| `DEMO_NOTICE` | (empty) | Optional text shown as a label on every page, for a demo on a database with fictional records. Leave empty for real use. |
| `CATALOG_SCHEDULER` | `1` | While the app runs, collect the NPTEL / MIT OpenCourseWare catalogue when it is due. `0` turns it off. |
| `YOUTUBE_API_KEY` | (empty) | Optional, free. A YouTube Data API v3 key, used only to read a linked intro video's title, description and thumbnail (Admin → *Multimodal AI*). Nothing is downloaded from YouTube. Create one in Google Cloud Console → APIs & Services → enable "YouTube Data API v3" → Credentials → API key. Empty = the YouTube option is switched off. |

`run.bat` also sets `DLE_OPEN_BROWSER=1` for its own run so the browser opens by itself; you do not put it in `.env`.

## 5. The database and the first administrator

- `database\init_db.py` creates the database if it does not exist and applies the numbered migrations in `database\migrations\` (the first one is `database\schema.sql`). It is safe to run repeatedly: only pending migrations are applied and existing data is kept. `run.bat` runs it every time.
- `database\create_admin.py` creates an administrator. It asks for the password twice and does not echo it; there is no default password.

**A fresh install contains no sample data.** There are no demo users, students, courses or syllabi, and nothing is invented. Until real records exist, every list and dashboard shows an empty state, and a student or faculty account with no profile says so. After you sign in as the administrator, the usual order is: **Users** and **Institution** (department, programme, period, grade scale), **Courses**, then **Faculty** and **Students** profiles, then syllabi and marks.

The NPTEL / MIT OpenCourseWare catalogue starts empty too. While the app runs, the background collector fills it (it can take a while the first time), and an administrator can start it from **Course catalogue** with **Collect now**. Collecting needs internet access; turn it off with `CATALOG_SCHEDULER=0`.

### Optional: add the college data (10 faculty, 100 students, 10 subjects)

Decided on 2026-12-14: the college's elective subjects and their faculty and students can be added in one step and are then kept as real data. Collect the NPTEL catalogue first (the subjects' syllabi are copied from the NPTEL weekly outlines it stores), stop the app, then:

```powershell
.venv\Scripts\python database\seed_college.py --check     # shows what would be added; changes nothing
.venv\Scripts\python database\seed_college.py --apply     # backs up the database, then adds; asks for one password for all new accounts
```

The backup goes to `database\backups\` (never committed). Faculty sign in as `first.last` (listed on **Faculty**), students with their USN in lower case (e.g. `1dl23cs001`). The subject list and other settings are in `database\seed\college_v2.json`.

To take exactly these rows out again (and what was recorded about these people and subjects since), run `database\seed_college.py --remove` and type `REMOVE`. Your other data is not touched; a backup is made first.

### Optional: the demo database (for presentations)

A complete, consistent data set that shows every feature, in a **separate file** `database\demo\deeplearnedu-demo.db` (git-ignored, like its uploads and backups). Your real database is never written. With the app stopped and the embedding model installed:

```powershell
.venv\Scripts\python database\demo\build_demo_db.py build     # a few minutes; asks for one password for every demo account
run.bat demo                                                     # starts the app on it at http://127.0.0.1:5080
.venv\Scripts\python database\demo\build_demo_db.py remove    # afterwards: deletes it (backup first; type REMOVE)
```

`build --from-real` starts from a read-only copy of your real database instead of an empty one. Logins, the demo script and what is real or synthetic: `docs\DEMO_GUIDE.md`.

## 6. Moving your existing data to the new PC

**On the old PC** (stop the app first, or run this while it is stopped; this makes a consistent copy even though the database uses WAL mode):

```powershell
.venv\Scripts\python.exe -c "import sqlite3; s = sqlite3.connect('database/deeplearnedu.db'); d = sqlite3.connect('deeplearnedu_backup.db'); s.backup(d); d.close(); s.close(); print('backup written')"
```

Copy `deeplearnedu_backup.db` and the `uploads\` folder (the uploaded syllabus PDFs) to a USB drive. Optionally copy `models\all-MiniLM-L6-v2\` too, so the new PC does not download it.

**On the new PC** (after sections 2 and 3, with the app stopped):

```powershell
Copy-Item deeplearnedu_backup.db database\deeplearnedu.db -Force
Remove-Item database\deeplearnedu.db-wal, database\deeplearnedu.db-shm -ErrorAction SilentlyContinue
.venv\Scripts\python.exe database\init_db.py
```

Copy the `uploads\` contents back into the project's `uploads\` folder, then start the app. `init_db.py` applies any newer migrations to the old data. People sign in with their old passwords. Do not copy the old `.env`: a new `SECRET_KEY` only signs everyone out once. Back up regularly the same way; the backup file contains everyone's records and password hashes, so keep it private.

## 7. Run the app

```powershell
.\run.bat
```

or, without the script:

```powershell
.venv\Scripts\python.exe run.py
```

Open **<http://127.0.0.1:5000>** (use your `PORT` if you changed it). There is no separate frontend command: the same program serves the pages. Press **Ctrl+C** in the window to stop. If `PORT` is not 5000, the address that `run.bat` prints is the right one.

## 8. Check that it works

1. **Smoke test (about a minute, uses a temporary database, your data is untouched):**

   ```powershell
   .\run.bat test
   ```

   It should end with **"13 of 13 checks passed."**
2. **Open the page and sign in:** the home page shows "System running". Click **Sign in**, use the administrator you created, and you land on the **Overview**.
3. **Open the main pages** from the left menu: **Users**, **Institution**, **Courses**, **Courses (NPTEL & free)**, **Course catalogue**, **Matching & model**, **Evaluation**. On a fresh install each shows an empty state or zeros, not an error.
4. **The matching model:** open **Matching & model**. If it says the model is not loaded, click **Load now** (needs internet), or follow `docs/OFFLINE_MODEL.md`.
5. **The full test suite (about ten minutes):**

   ```powershell
   .venv\Scripts\python.exe -m pytest -q
   ```

   Expected on a new PC: **474 passed, 1 skipped**, no failures. The one skipped test needs the matching model ("all-MiniLM-L6-v2 not installed"); once the model is installed (step 4) it runs too and the result is **475 passed**.

## 8a. Optional: the teaching notebook

`notebooks/deeplearnedu_multimodal_recommender.ipynb` walks through the recommendation pipeline step by step with the app's own code, on fictional fixture data in a temporary database (your real database is never opened). It is saved with its outputs, so you can read it on GitHub without running it. To run it yourself:

```bat
.venv\Scripts\python.exe -m pip install notebook
.venv\Scripts\python.exe -m jupyter notebook notebooks\deeplearnedu_multimodal_recommender.ipynb
```

## 9. Installing on a PC without internet

On a PC **with** internet and the **same Python version** (3.12 or 3.13, 64-bit):

```powershell
py -3.13 -m pip download -r requirements-lock.txt -d wheels
```

Copy the `wheels` folder into the project folder on the offline PC, and copy the model folder as described in `docs/OFFLINE_MODEL.md`. `run.bat` notices the `wheels` folder and installs from it without the network. In `.env` set `ALLOW_MODEL_DOWNLOAD=0` and `CATALOG_SCHEDULER=0`.

## 10. Troubleshooting

| What you see | Cause and fix |
|---|---|
| **"Python 3.12 or 3.13 (64-bit) was not found."** | Python is missing, the wrong version, or not on PATH. Install 3.13 from python.org with "Add python.exe to PATH" ticked, open a **new** PowerShell window, run `.\run.bat` again. Check with `py -0` (lists installed versions). |
| **"The .venv folder was made with an unsupported Python version."** | The `.venv` came from another PC or an old Python. Delete the `.venv` folder (`Remove-Item .venv -Recurse -Force`) and run `.\run.bat` again. |
| **"Package installation failed."** or pip errors about a network or a missing `torch` | No internet, a proxy or a firewall. Fix the connection and run again (finished steps are skipped), or use the offline method in section 9. |
| **"Port 5000 is already in use"** (or another program or another copy of this app already uses port 5000) | `run.py` checks the port before starting and stops with this message, because on Windows a second copy would otherwise start without an error while the browser keeps reaching the first one (wrong app, old data, or new features failing with "The method is not allowed for the requested URL"). Close the other DeepLearnEdu window (Ctrl+C in it) and start again. Check who owns the port with `Get-NetTCPConnection -LocalPort 5000 -State Listen`: if it is not this copy's process, stop the other program, or set `PORT=5050` in `.env`, restart, and open `http://127.0.0.1:5050`. |
| **`.env` is missing** (the app warns "SECRET_KEY is not set" and everyone is signed out on every restart) | Run `.\run.bat setup`, which creates it, or copy `.env.example` to `.env` and set `SECRET_KEY` (section 4). |
| **PowerShell: "running scripts is disabled on this system"** | This appears only if you try to activate the environment with `Activate.ps1`. You do not need to: call `.venv\Scripts\python.exe` directly as this guide does, or run `.\run.bat`. If you really want to activate it, run `Set-ExecutionPolicy -Scope Process Bypass` first (affects only that window). |
| **"Embedding model unavailable"** when running matching | The model is not in `models\all-MiniLM-L6-v2\` and could not be downloaded. Connect to the internet and click **Load now** on **Matching & model**, or copy the folder from another PC (`docs/OFFLINE_MODEL.md`). Everything else keeps working. |
| **"database is locked"**, or old data or columns missing after restoring a backup | Another copy of the app is still running: stop it. After restoring a backup, always run `.venv\Scripts\python.exe database\init_db.py` to bring the database up to date. |
| **Forgot the administrator password** | `.venv\Scripts\python.exe database\create_admin.py --username admin2 --full-name "Name"` creates another administrator; an administrator can then set any user's password on the **Users** page. |
