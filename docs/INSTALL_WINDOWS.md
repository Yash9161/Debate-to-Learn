# Installing DeepLearnEdu on a Windows PC

You need **only Python**. No XAMPP, no database server, no paid services. Everything runs on this PC.

## 1. Install Python (once)

1. Download **Python 3.13** (or 3.12), **Windows installer (64-bit)**, from <https://www.python.org/downloads/windows/>.
2. In the installer, tick **"Add python.exe to PATH"**, then click *Install Now*.

Python 3.10 and 3.11 do **not** work: the pinned PyTorch and NumPy versions have no packages for them. Python from the Microsoft Store is not tested.

## 2. Get the project folder

Copy the whole `DeepLearnEdu` folder to the PC (USB drive, zip or `git clone`). Any location works, including folders with spaces in their names.

## 3. Start it

Double-click **`run.bat`** (or run it from a Command Prompt in the folder). It runs five steps:

| Step | What happens | First time | Later |
|---|---|---|---|
| 1 | Creates a private Python environment in `.venv` | ~20 s | skipped |
| 2 | Installs the exact package versions from `requirements-lock.txt` | about 400 MB download, several minutes | skipped unless the lock file changed |
| 3 | Creates `.env` from `.env.example` with a new random `SECRET_KEY` | instant | kept as is |
| 4 | Creates or upgrades the database (`database/deeplearnedu.db`); existing data is kept | instant | instant |
| 5 | Asks for the first administrator's username, name and password, then starts the app and opens the browser | — | starts directly |

Keep the black window open while you use the app; press **Ctrl+C** in it to stop. Next time, double-click `run.bat` again.

Other modes:

```powershell
.\run.bat setup
```

Sets everything up without starting the server.

```powershell
.\run.bat test
```

Sets up, then runs an installation smoke test on a temporary database (your data is not touched). It should end with "N of N checks passed".

## 4. The embedding model (for NPTEL matching)

Matching needs the all-MiniLM-L6-v2 model (about 90 MB) in `models\all-MiniLM-L6-v2\`. `run.bat` tells you whether it is installed.
- **With internet:** nothing to do. It downloads the first time matching runs, or when an admin clicks *Load now* on *Matching & model*.
- **Without internet:** copy the folder from another installation. See `docs/OFFLINE_MODEL.md`.

Everything else works without the model; matching shows a clear message until it is installed.

## 5. Optional: demo data

```powershell
.venv\Scripts\python.exe database\seed_sample_data.py
```

Adds fictional SAMPLE data (marked with a badge everywhere). Set `SAMPLE_USER_PASSWORD` in `.env` first to choose the sample accounts' password, otherwise one is generated and printed once. Remove it with `--remove`.

## Installing on a PC without internet

On a PC **with** internet and the **same Python version**:

```powershell
py -3.13 -m pip download -r requirements-lock.txt -d wheels
```

Copy the resulting `wheels` folder into the project folder on the offline PC, and copy the model folder as described in `docs/OFFLINE_MODEL.md`. `run.bat` sees the `wheels` folder and installs from it without the network. In `.env`, set `ALLOW_MODEL_DOWNLOAD=0`.

## Troubleshooting

| Message | Fix |
|---|---|
| "Python 3.12 or 3.13 (64-bit) was not found." | Install Python as in step 1, tick "Add python.exe to PATH", open a new window. |
| "The .venv folder was made with an unsupported Python version." | Delete the `.venv` folder and run `run.bat` again. |
| "Package installation failed." | Check the internet connection (or use the offline method), then run `run.bat` again; finished steps are skipped. |
| The browser shows "can't reach this page" | The app may still be starting; refresh after a few seconds. If port 5000 is taken, set `PORT=5050` in `.env`. |
| "Embedding model unavailable" | See step 4. |
| Forgot the admin password | `.venv\Scripts\python.exe database\create_admin.py --username admin2 --full-name "Name"` creates another admin. |

## Moving to another PC

Copy the folder **without** `.venv` (it is tied to the PC's Python) and run `run.bat` there. To keep the data, copy `database\deeplearnedu.db`, the `uploads\` folder and `.env` too (the same `SECRET_KEY` keeps sign-in sessions valid; a new one only signs everyone out).
