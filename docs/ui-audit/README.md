# UI audit (December 2026)

This folder holds the written record of the UI redesign audit that used to live in the top-level `audit/` folder.

| File | What it is |
|---|---|
| `AUDIT.md` | Findings before the redesign (per page, per width) |
| `PLAN.md` | The redesign plan |
| `REPORT.md` | Results after the redesign, with measured numbers |
| `before/capture.json`, `after/capture.json` | Raw per-page capture data (console errors, failed requests, overflow) |
| `before/lighthouse/`, `after/lighthouse/` | Lighthouse summaries |
| `phase4/` | Accessibility check scripts and results |
| `phase5/` | Click, dialog and upload test scripts and their logs |

## Where the screenshots went

The 158 before/after screenshots (about 27 MB of JPEG files) were removed from the repository to keep the clone small for examiners. They are kept unchanged in the project's shared files under `ui-audit-archive/before/` and `ui-audit-archive/after/`, and they are also still in the git history (any commit before this folder was created has them under `audit/before/` and `audit/after/`).

## Running the scripts

The scripts in `phase4/` and `phase5/` import a local helper, `audit_capture.py`, from the git-ignored `tools/` folder (Playwright, axe and Lighthouse tooling that is never part of the app). They are kept as a record of how the checks were done; they are not part of the pytest suite.
