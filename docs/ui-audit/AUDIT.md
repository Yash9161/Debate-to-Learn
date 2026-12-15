# UI audit: DeepLearnEdu (before the redesign)

Date: 2026-12-09 · Branch: `redesign/ui-overhaul` · No app code was changed for this audit.

## 1. What was examined

| Item | Value |
|---|---|
| Stack | Flask serves static HTML; vanilla JS (37 page scripts, 3.6k lines, no build step, no framework); Bootstrap 5.3.9 + one theme file `frontend/css/app.css` (329 lines); Chart.js 4.6.3; strict CSP (`default-src 'self'`, no inline script/style) |
| Routing | 26 static pages: 2 public (`/`, `/login.html`), 1 student, 10 faculty, 13 admin. Pages are role-gated by folder on the server |
| State / data | No client state library. Each page calls `/api/*` through `DLE.api` (`frontend/js/api.js`) and renders with `DLE.el` (`ui.js`) |
| Shared UI | `shell.js` (sidebar, top bar, user menu, sample banner, password dialog, toasts), `ui.js` (el, modal, alerts, sample badge), `crud.js` (list + add/edit/delete table), `charts.js` (chart card, stat card), view modules for records, competency, recommendations, path, Honours |
| Users (decided with you) | Students first, on phones (375 px, mobile-first). Faculty and admins mostly desktop, but every page must work on a phone |

**Method:** each route was signed in as its role and screenshotted at 375, 768 and 1440 px (78 full-page shots , kept outside the repo, see `docs/ui-audit/README.md`). Console errors, failed requests and horizontal overflow were recorded per page, axe-core 4.14.1 was run at 375 and 1440 px, and Lighthouse 13.7.0 (mobile emulation) was run once per route. The data was your live database (sample data plus the collected NPTEL catalogue). Raw numbers are in `docs/ui-audit/before/capture.json` and `docs/ui-audit/before/lighthouse/lighthouse_summary.json`.

## 2. Baselines

| Metric | Result |
|---|---|
| Console errors | 1: `/favicon.ico` 404 (first page load in a fresh browser) |
| Failed network requests | 0 (apart from the favicon) |
| Horizontal scroll at 375 px | 3 pages: `/faculty/index.html` (+60 px), `/admin/institution.html` (+188 px), `/` (+32 px; also +8 px at 768) |
| axe violations | 8 rule types on 25 of 26 pages (details in P1/P2 below) |
| Lighthouse performance (mobile) | avg 76, **min 18** (`/faculty/recommendations.html`), 37 student page, 45 admin dashboard |
| Lighthouse accessibility | avg 94, min 90 (`/faculty/competency.html`) |
| Lighthouse best practices | 96 on every page |
| Largest contentful paint | worst 39.2 s (`/faculty/recommendations.html`), 22.8 s (`/faculty/prerequisites.html`), 6.0 s (student page) |
| Cumulative layout shift | **0.703** admin dashboard, **0.443** faculty recommendations, 0.086 admin courses (NPTEL & free) list; 0 elsewhere |
| Static weight per page | bootstrap.min.css 232 KB, bootstrap.bundle.min.js 81 KB, app.css 22 KB, Chart.js 222 KB (dashboards only), page scripts 2–15 KB each, no bundling |
| Biggest payload | `/api/nptel/courses` 3.3 MB JSON (all ~3,500 courses), fetched to fill one dropdown (see P1-01) |

## 3. Findings

Each finding: **what** · **where** · **root cause** · **fix**.

### P0: broken functionality, security, blocked flows

**None found** in the captures (no crashes, no failed requests, no page errors) or in the 475-test suite, which exercises every API flow end to end. The tests do not click every button in the UI; a full click-test of every control is part of Phase 5. One low-risk information exposure is listed as P2-09.

### P1: accessibility failures, broken responsive layouts, serious UX problems

| ID | What | Where | Root cause | Fix |
|---|---|---|---|---|
| P1-01 | Pages download the whole course catalogue (3.3 MB) to fill a dropdown; faculty Recommendations downloads it **twice** | `recommendation-view.js:174` (why-not picker), `faculty-recommendations.js:45` (feedback "better course"), `faculty-prerequisites.js:7` | Pickers were written when there were 3 sample courses; the catalogue is now ~3,500 (soon ~6,000) | A searchable course picker backed by `/api/nptel/courses?q=…&limit=20` (both parameters already exist). Load nothing until the user types |
| P1-02 | Large layout shift on load: admin dashboard (CLS 0.70), faculty Recommendations (0.44) | `admin/index.html` + `admin-activity.js`; `faculty-recommendations.js:16-20` | Sections are appended after async calls with no reserved space; feedback re-renders the whole list | Render page skeletons with fixed heights first; fill in place |
| P1-03 | Student page at 375 px is one 6,166 px column that shows the same facts twice (dashboard cards, then the full sections for CGPA, gaps, recommendations, Honours) | `student/index.html`, `student-dashboard.js`, `student-home.js` | Dashboard was added on top of the existing long page | Mobile-first student layout: a short overview plus sections (Record, Competency, Courses, Path, Honours) reached by a bottom tab bar on phones and side tabs on desktop; each fact appears once |
| P1-04 | Horizontal scroll at 375 px | `faculty-home.js:53` (needs table without a scroll container) and the courses table in `faculty-dashboard.js`; `admin-institution.js:111` (non-wrapping action row); `app.css:248-258` (`.hero-mesh::before` bleeds 2 rem past the edge) | Tables not wrapped; flex rows without `flex-wrap`; decorative pseudo-element with negative inset | Shared Table component that becomes a stacked list below 576 px; wrap action rows; remove the mesh |
| P1-05 | Wide tables on phones: every admin/faculty list and the student record/competency tables are squeezed into narrow columns or scroll sideways | `crud.js:74`, `record-view.js`, `competency-view.js`, most admin pages | One desktop table markup used at all widths | Table component renders a labelled card list below 576 px |
| P1-06 | User-menu button has no accessible name on phones (axe *critical*, 24 pages) | `shell.js:79-82` | The visible name is `d-none d-sm-inline` and the avatar is `aria-hidden` | `aria-label="Account menu for <name>"` on the button |
| P1-07 | Dialogs have no accessible name | `ui.js:37` (`DLE.modal`, used by every add/edit form) | Title is rendered but not linked | `aria-labelledby` to the title id; return focus to the opener on close |
| P1-08 | Scrollable table regions cannot be reached by keyboard (axe *serious*) | `.table-responsive` in `crud.js:74`, `competency-view.js`, `admin-ai.js`, `admin-dashboard.js` | Overflow container without `tabindex` / name | Table component: `tabindex="0"`, `role="region"`, `aria-label` when it scrolls |
| P1-09 | File input without a label (axe *critical*) | `faculty-competency.js:103` (`#ev-file`) | Label omitted | Labelled file field component |
| P1-10 | Text link below AA contrast (axe *serious*) | `faculty-dashboard.js:30` ("Open competency →", small link text) | Accent #0070f3 is only 4.55:1 on pure white and drops below 4.5:1 on the #fafafa canvas and tinted surfaces | New accent with ≥ 4.5:1 on white for text |
| P1-11 | Lists and tables have no loading, error or consistent empty states: tables are blank until data arrives; 9 places show a bare "Loading…" string; errors are ad-hoc alerts | `crud.js:82-111`, `student-home.js:5-49`, `evaluation-report.js:22`, `faculty-recommendations.js:65`, `kg-explorer.js:14` | No shared state components | Skeleton, EmptyState and ErrorState components; every list uses them |
| P1-12 | Async buttons give little feedback: most don't show progress or disable, so double submissions are possible (e.g. the feedback "Save", crud "Add", catalogue "Collect now") | `crud.js:131`, `recommendation-view.js` feedback/rating, many admin actions | Each handler hand-rolls (or skips) busy state | `DLE.busy(button, promise)` on the Button component: disabled + spinner + label, restored after |

### P2: inconsistency, duplication, performance

| ID | What | Where | Fix |
|---|---|---|---|
| P2-01 | 14 font sizes in the theme (.66–3 rem plus a clamp) and 8 Bootstrap size classes in JS | `app.css` throughout; `small`, `h2`–`h6`, `fs-4/5/6` in 37 scripts | 6-step type scale as tokens; map headings and `.small` to it |
| P2-02 | Radii 6 / 12 / 16 px plus 9999 px pills; shadows on every card | `app.css:27-31, 128-131, 145, 238-239` | 2 radii (4 px controls, 8 px surfaces) plus pill only for badges; shadow only for menus, modals, toasts |
| P2-03 | Two different `el()` helpers (one without event handlers) | `shell.js:18`, `ui.js:3` | One helper in `ui.js` |
| P2-04 | `window.confirm` for 12 destructive actions: unstyled, no description of consequences | `crud.js:115`, `admin-ai.js`, `admin-nptel.js`, `admin-users.js`, `faculty-syllabus-edit.js` and others | ConfirmDialog component (title, consequence text, danger button, Esc/focus trap) |
| P2-05 | Forms only show server errors, one field at a time; required fields marked with "*" only | `crud.js:53-62, 38` | Inline client validation for required/format/range on submit, plus server field errors; "Required" text, `aria-invalid`, `aria-describedby` |
| P2-06 | Charts used where a number or sentence is clearer: one-bar SGPA chart, a stacked bar for one course, single-colour donuts | `student-dashboard.js`, `faculty-dashboard.js`, `admin-dashboard.js` | Show charts only when there are ≥ 2 categories with data; otherwise a compact figure row |
| P2-07 | Same stat-card grid on all three dashboards regardless of content | `charts.js:57` usage | Dashboards built around each role's next action (see PLAN) |
| P2-08 | Content outside landmarks: the sample-data banner sits between header and main (axe *moderate*, 24 pages) | `shell.js:105` | Put the banner inside `<main>` (or a labelled region) |
| P2-09 | Public home page shows internals to anyone: schema version, journal mode, pending migrations, "SECRET_KEY in .env: yes" | `index.html`, `status.js`; data from public `/api/health` | Home shows "Running / Not ready" only; full status for admins. **Backend:** `/api/health` stays public for scripts; flagged, not changed |
| P2-10 | Empty header cells for action columns (axe *minor*, 11 pages) | `crud.js:76`, `admin-ai.js`, `faculty-home.js` | Visually hidden "Actions" header text |
| P2-11 | Heading order skips (h1 → h3) in recommendation cards; login has no h1 below 992 px | `recommendation-view.js:149`; `login.html:18` (h1 lives in the hidden hero) | Cards use h3 under an h2 section; login card title becomes the h1 |
| P2-12 | Home page CPU: 1.6 s total blocking time on mobile, mostly painting the blurred gradient | `app.css:248-258` | Removed with the mesh (also an AI tell, below) |
| P2-13 | Raw JSON shown in the activity log "Details" column | `admin-activity.js` | Render known keys as "key: value" pairs; raw JSON only in an expandable detail |

### P3: polish

| ID | What | Where | Fix |
|---|---|---|---|
| P3-01 | `/favicon.ico` 404 | no favicon | A small SVG favicon linked from every page |
| P3-02 | Pluralisation hacks: "1 labels", "student(s)", "record(s)", "page(s)" | `admin-dashboard.js`, many scripts | `DLE.plural(n, word)` |
| P3-03 | Raw ISO timestamps ("2026-12-09T16:49:09Z") in tables | `admin-activity.js`, catalogue runs, recommendations header | `DLE.when()` → "9 Dec 2026, 22:19" in local time, ISO in a `title` |
| P3-04 | Text glyphs used as icons (→ ↗ ★ ×) | `faculty-dashboard.js:30`, `admin-nptel.js:156`, `admin-catalog.js:65`, `evaluation-report.js:60`, `kg-explorer.js:38,90` | One icon set (see PLAN, needs your OK) |
| P3-05 | "+ Add …" button labels, "Show the numbers" disclosure under every chart, long explanatory paragraphs above most tables | `crud.js:67`, `charts.js`, page intros | Verb labels ("Add course"), data tables as a toggle on the chart header, intros shortened to one line with details in a help disclosure |

## 4. "AI-template" tells

| Tell | Where | Replace with |
|---|---|---|
| Blurred multi-colour gradient "mesh" behind the hero | `app.css:248-258`; `index.html:20`, `login.html:16` | Plain surface; the login page becomes a focused sign-in card with a one-line product description |
| Gradient avatar circle | `app.css:221-223` | Neutral initials chip |
| Frosted-glass top bar (`backdrop-filter: blur`) | `app.css:211-213` | Solid surface with a bottom border |
| Uppercase monospace "eyebrow" labels on every card, stat, table header and nav group | `app.css:66, 136-139, 200, 240`; ~60 uses | Sentence-case labels in the UI font at the small size; tabular figures only for numbers |
| Uniform stat-card grid on every dashboard; cards around every section ("card soup") with soft shadows | `charts.js:57`, all three dashboards, `crud.js:68`, most pages | Sections separated by spacing and hairlines; cards only for repeated items (a recommendation, a course); dashboard content chosen per role |
| "Welcome, <name>" greeting as the page title | dashboards (`*-dashboard.js`) | Task-focused titles ("Overview", "My progress") with the next action |
| Marketing hero copy on the sign-in page ("Explainable, competency-based academic recommendations", "Final-year engineering project") | `login.html:15-24` | Product name + what you can do after signing in |
| Text arrows as icons ("Open competency →", "Official page ↗") | see P3-04 | Icon set, or plain link text |

## 5. Page notes (worst first)

- **Student / My records (375 px):** P1-01, P1-03, P1-05; the SGPA chart has one bar; the h1 "Welcome, Sample Student 1" wraps; recommendation cards pack six different badges and a long uncertainty list ahead of the action.
- **Faculty / Recommendations:** P1-01 (two 3.3 MB downloads), P1-02; the student picker is a plain `<select>` of every student; recommendation, path and Honours sections stack without navigation.
- **Admin / Dashboard:** P1-02; four single-number cards, three donut charts and a 25-row activity table with raw JSON on one page.
- **Faculty / Prerequisites:** P1-01 (catalogue in a `<select>`), 22.8 s LCP.
- **Faculty / Dashboard:** P1-04 overflow; profile editing and the "topics needing support" form are on the dashboard rather than a profile page.
- **Admin / Institution:** P1-04 overflow; five crud tables on one page.
- **Admin / Courses (NPTEL & free):** 300-row table; on phones it scrolls sideways.
- **Login / Home:** AI tells above; P2-09; login has no h1 on phones.

## 6. Things that are already good (keep)

Strict CSP with no inline code; text inserted via `textContent` everywhere; DOM order matches visual order (logical tab order); Bootstrap's modal/dropdown keyboard handling; sample-data marking on every sample record; honest copy about heuristics ("not a probability"); every number on dashboards comes from the API; zero failed requests.
