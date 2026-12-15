# UI redesign report: DeepLearnEdu

Branch `redesign/ui-overhaul` · 2026-12-09 to 2026-12-10 · Audit: [AUDIT.md](AUDIT.md) · Plan: [PLAN.md](PLAN.md) · Design system: [../DESIGN.md](../DESIGN.md)

## 1. Summary

Every page of the app (26 pages: 2 public, 1 student, 10 faculty, 13 admin) was redesigned on a single design system, with phones first for students. No backend, database or API code changed, and every feature, route and API call is still in place (section 5). Every number below was measured, not estimated; the raw files are in `docs/ui-audit/before/`, `docs/ui-audit/after/`, `docs/ui-audit/phase4/` and `docs/ui-audit/phase5/` (screenshots kept outside the repo, see `docs/ui-audit/README.md`).

| Measure | Before | After |
|---|---|---|
| Captures (26 pages × 375/768/1440 px) with no console error, failed request, horizontal scroll or axe violation | 26 of 78 | **78 of 78** |
| Captures with axe violations / total violations | 50 / 106 | **0 / 0** |
| Captures with horizontal scroll | 4 | **0** (also 0 at 320 px and at 200% zoom) |
| Lighthouse accessibility (mobile) | avg 94, min 90 | **100 on all 26 pages** |
| Lighthouse best practices | 96 | **100 on all 26 pages** |
| Lighthouse performance | avg 76, min 18 | avg 84, min 68 |
| Worst cumulative layout shift | 0.703 (admin overview) | 0.065 (evaluation report; < 0.1 is "good") |
| Worst largest contentful paint | 39.2 s (faculty recommendations) | 5.3 s (student page) |
| Largest download on one page | 3.3 MB catalogue JSON, fetched twice | nothing up front; course search returns 20 results |
| Student page height on a phone | 6,166 px, facts shown twice | 1,343 px overview + 5 sections |

## 2. What changed

**Design system** (`frontend/css/app.css`, `frontend/js/ui.js`, documented in `DESIGN.md`): one neutral palette and one accent; six type sizes (12–24 px); radii 4/8 px; shadows only on overlays; 150 ms motion, off under reduced motion; vendored Bootstrap Icons sprite (44 icons, 19.5 KB, MIT; the only new asset). Shared components replace per-page copies: field with inline errors and client-side validation, busy buttons, skeleton/empty/error states with retry, named dialogs that trap focus and return it, confirm dialogs (replacing 12 `window.confirm` calls), accessible tabs, a searchable course picker (combobox), stacked tables on phones, named scroll regions, readable local dates, correct plurals.

**Shell:** skip link, `nav` landmark with grouped icon navigation, one top bar, account button with a visible name, sample-data notice inside `main`, toasts with icons, student bottom bar on phones.

**Pages:**

| Area | Main changes |
|---|---|
| Sign-in, home | One focused sign-in card with an h1 and field errors; home describes what each role can do; public status shows only running / sample data / what to fix (internals removed) |
| Student | "My progress": overview with a next step, then Record, Topics, Courses, Path, Honours as tabs (bottom bar on phones), loaded on demand; recommendation cards lead with what the course covers; uncertainty and score breakdown in labelled disclosures |
| Faculty | Overview / Teaching needs / Profile tabs; Recommendations as student + tabs (no catalogue download); Competency as Class summary / Record scores / Student detail; Matching shows top 3 per topic; Syllabi list first; Prerequisites with course search; consistent states everywhere |
| Admin | Overview with grouped figures and readable charts, Activity log tab with key: value details; Courses (NPTEL & free) shows 50 rows (20 on phones) with search; Institution grade-scale dialog rebuilt on the shared form; readable dates on every list |

## 3. Audit findings: outcome

| ID | Finding | Outcome |
|---|---|---|
| P1-01 | 3.3 MB catalogue downloaded for dropdowns | Fixed: course search picker (`/api/nptel/courses?q=&limit=20`) |
| P1-02 | Layout shift 0.70 / 0.44 | Fixed: 0 on both pages |
| P1-03 | Student page 6,166 px, facts twice | Fixed: overview + sections, 1,343 px |
| P1-04 | Horizontal scroll at 375 px | Fixed: 0 pages, also at 320 px |
| P1-05 | Wide tables on phones | Fixed: stacked rows below 576 px (except the syllabus draft editor, see 6) |
| P1-06 – P1-10 | Unnamed button/dialogs, unreachable scroll regions, unlabelled file input, low-contrast link | Fixed: 0 axe violations |
| P1-11 | No loading/empty/error states | Fixed: skeleton, empty and error-with-retry states on every list |
| P1-12 | Async buttons without feedback | Fixed: busy state and disabled while working |
| P2-01 – P2-03 | Type, radius, shadow sprawl; two `el()` helpers | Fixed: tokens; one `el()` |
| P2-04 | `window.confirm` | Fixed: 12 confirm dialogs with consequences stated |
| P2-05 | Server-only form errors | Fixed: client-side validation, inline errors, server field errors mapped to fields |
| P2-06, P2-07 | Charts where a number is clearer; identical dashboards | Fixed: figures when fewer than 2 categories; dashboards per role |
| P2-08, P2-10, P2-11 | Content outside landmarks; empty headers; heading skips | Fixed |
| P2-09 | Public page shows internals | Fixed in the frontend. **Backend flag (not changed):** `/api/health` still returns schema version, journal mode and secret-key status to anyone; restricting it is a backend change for you to decide |
| P2-12 | Home page 1.6 s blocking time | Fixed: 0 ms (blurred gradient removed) |
| P2-13 | Raw JSON in activity log | Fixed: key: value pairs |
| P3-01 – P3-05 | Favicon 404, "(s)" plurals, ISO timestamps, glyph icons, "+ Add" labels | Fixed |

## 4. Accessibility and performance (Phase 4, details in `docs/ui-audit/phase4/README.md`)

- Keyboard and structure, 71/71: one h1 and `main` per page, no heading skips, skip link first, account menu by keyboard, dialogs (focus in, Tab wraps, Esc closes, focus returns), confirm dialog, tabs (arrows, Home/End, one tab stop), bottom bar state, course search combobox.
- axe on states a page load does not show, 58/58: every tab, the account menu, each page's first dialog empty and with errors, at 1280 and 375 px.
- 26/26 pages clean at 320 px; no horizontal scroll at 200% zoom; reduced motion turns off transitions and animation.
- Tried and reverted: `defer` on scripts (it raised layout shift to 0.78).

## 5. Verification (Phase 5)

All writes ran against a separate server (port 5055) on a copy of the database. Afterwards the real database was checked: it contains none of the test records (0 test courses, drafts, grade scales, log entries or password changes).

| Check | Result | File |
|---|---|---|
| Backend test suite | 475 passed | — |
| Save flows through the UI, each confirmed through the API: course add/edit/delete, threshold set, faculty profile, teaching need add/remove, topic score record/delete, prerequisite add/remove, syllabus draft create/edit/delete, recommendations + feedback + learning path (faculty), recommendations + explanation rating + path (student), password change (wrong current password refused) and sign-out | 33/33, no server errors | `phase5/click_tests.log` |
| Uploads: CSV import (bad row blocks import, clean file imports), syllabus PDF → draft for review, fake PDF refused with a message | 8/8 | `phase5/upload_tests.log` |
| Every add/edit dialog on every page: named, empty submit shows inline errors and sends nothing | 15/15 | `phase5/dialogs.log` |
| Contracts | 0 lines changed in `backend/`, `database/`, `run.py`, `run.bat`, `requirements.txt`; same 26 pages; the frontend calls the same 84 API endpoints as before (none dropped, none added) | — |
| Screenshots | 78 before, 78 after | `before/`, `after/` |

## 6. Known limitations and follow-ups

1. **Performance on simple pages** is 3–9 Lighthouse points lower than before (LCP +0.3–0.6 s on emulated slow 4G): the shared CSS, `ui.js` and the icon sprite add about 75 KB, sent uncompressed by the development server. Compressing responses would recover it; it needs a backend dependency, so it is in `docs/suggestions.md` (item 14), not done.
2. **`/api/health` detail** (P2-09, backend part): flagged, not changed.
3. **Syllabus draft editor on phones:** the topics table scrolls sideways (five input columns). Faculty edit syllabi mainly on desktop; a stacked editor would be a separate change.
4. **Admin Users on phones** is taller (1,021 → 2,052 px) because rows stack instead of being squeezed; that is the intended trade-off.
5. **Not exercised by the click tests:** the catalogue collector "Collect now" (it contacts NPTEL and MIT OCW, so it was not run from a test), loading the embedding model, weight-set save/activate, feedback-learning apply and Honours rule editing. Their pages were checked for rendering, keyboard and axe only.
6. Lighthouse ran against the Flask development server on this PC; absolute numbers will differ on another machine or server.

## 7. Mistake during the work

While checking the Prerequisites page in Phase 3, a test click created a real prerequisite link in the working database. It was removed through the app straight away (both entries are in the activity log), and from then on every test that saves anything ran only against a database copy.

## 8. Commits

`bbecdf4` audit · `bf8a440` phase 2 foundation · `81d7f57`, `4aa9ffb`, `a2d2420`, `d91c178`, `ed9769e`, `af5b906` phase 3 pages · `0257733` phase 4 · phase 5 verification and report (this commit).
