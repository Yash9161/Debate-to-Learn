# Redesign plan: DeepLearnEdu

Branch `redesign/ui-overhaul`. One commit per phase step; the full test suite (`pytest`, which also syntax-checks every script and every `<script>` tag) must pass before each commit.

## Constraints kept

- Stack stays as fixed in `CLAUDE.md`: Flask, vanilla JS, Bootstrap 5.3.9, Chart.js. No framework, no build step.
- No change to routes (all 26 pages keep their URLs), API contracts, database schema, auth flow, CSP, or the product name.
- No mock data: empty states explain what to do instead. Sample data keeps its SAMPLE DATA marking.
- Backend untouched. The one backend-related item (P2-09, public `/api/health` detail) is reported, not changed.

## Decisions (recorded here; say if you disagree)

1. **Visual system replaces DESIGN.md's Vercel template.** Neutral greys + one accent, **#1f5fbf** (blue, 6.1:1 on white so it works for small text; fixes P1-10). State colours only for state: success #1a7f37, warning #9a6700, danger #cf222e (all ≥ 4.5:1 on white), each with a light wash for badges. `DESIGN.md` will be rewritten to match.
2. **Type:** system UI font (Segoe UI on Windows, Roboto on Android: no web-font download). Six sizes: 12, 13, 14, 16, 20, 24 px. Headings 600 weight; hierarchy by weight and spacing. Monospace only for codes and IDs.
3. **Spacing** 4/8 px scale (Bootstrap spacers already are). **Radius** 4 px (controls) and 8 px (surfaces), plus pill for badges. **Shadow** only on menus, modals and toasts. **Motion** 150 ms for state changes, none under `prefers-reduced-motion`.
4. **Icons: needs your OK (new asset).** I propose a small set of ~20 icons from **Bootstrap Icons** (MIT), copied as one SVG sprite file (~10 KB) into `frontend/assets/vendor/`, with its licence and checksum like the other vendored files. It matches the existing Bootstrap stack. Alternative: no icons at all, text only.
5. **Charts** stay (Chart.js), but only where there are at least two categories with data; otherwise a figure row. They load only on dashboard pages.
6. **Student layout (mobile-first):** one page, `student/index.html`, split into sections Overview · Record · Competency · Courses · Path · Honours. Phones get a fixed bottom tab bar; ≥ 768 px get a left section nav. Sections render on demand (fewer API calls on load).
7. **Course pickers** (why-not, better-course, prerequisites) become a typeahead using the existing `?q=&limit=` parameters. Nothing is downloaded until the user types.

## Phases

### Phase 2: Foundation
| Step | Files | Work |
|---|---|---|
| 2.1 Tokens | `css/app.css` (rewritten into sections: tokens, base, components, layout, utilities) | Colour, type, spacing, radius, shadow, z-index and breakpoint tokens as CSS variables, mapped onto Bootstrap's variables. Remove mesh, gradient avatar, glass bar, eyebrow style, card shadows |
| 2.2 Components | `js/ui.js` (one `el()`; delete the copy in `shell.js`), new `js/components.js` | Button with `busy()` (loading/disabled/restored); Field (input/select/textarea/checkbox/file) with label, hint, inline error, `aria-invalid`/`aria-describedby`; client validation helper; Table (loading skeleton rows, empty state, error state with Retry, keyboard-focusable scroll region, stacked-list mode below 576 px); Modal (named, focus returned on close); ConfirmDialog (replaces `window.confirm`); Tabs (roving tabindex, arrow keys); Toast (kept); EmptyState; Skeleton; ErrorState; CoursePicker (typeahead); `plural()` and `when()` formatters |
| 2.3 Shell | `js/shell.js` | Solid top bar; account button with accessible name (P1-06); sample banner moved inside `<main>` (P2-08); sidebar labels in sentence case; on phones the sidebar stays an off-canvas drawer (students get the bottom tab bar instead) |
| 2.4 Migrate shared modules | `crud.js`, `charts.js`, `record-view.js`, `competency-view.js`, `recommendation-view.js`, `path-view.js`, `honours-view.js` | Use the components; remove hardcoded styles and duplicates. Fixes P1-05/07/08/11/12, P2-04/05/10 across all pages at once |

### Phase 3: Pages, in order of user importance
1. **Student** (`student/index.html`, `student-home.js`, `student-dashboard.js`): the sectioned mobile-first layout (decision 6); one-time facts; recommendation cards reordered (course and what it covers first, details behind "Why this course"); P1-01, P1-03.
2. **Faculty Recommendations** (`faculty/recommendations.html`, `faculty-recommendations.js`): student search instead of a full `<select>`; tabs Recommendations · Path · Honours; P1-01 (two 3.3 MB downloads removed), P1-02.
3. **Faculty Competency, Matching, Syllabi + syllabus editor, Compare** (`faculty-competency.js`, `faculty-matching.js`, `faculty-syllabi.js`, `faculty-syllabus-edit.js`, `faculty-compare.js`): forms with inline validation, labelled file input (P1-09), tables → lists on phones.
4. **Faculty Dashboard** (`faculty/index.html`, `faculty-home.js`, `faculty-dashboard.js`): overview focused on gaps and pending work; profile and teaching needs moved into a "Profile" section of the same page (same URL); P1-04.
5. **Faculty Prerequisites, Knowledge graph, Evaluation**: CoursePicker (P1-01), consistent layouts.
6. **Admin Dashboard** (`admin/index.html`, `admin-dashboard.js`, `admin-activity.js`): reserved layout (P1-02), fewer charts (P2-06), readable activity details (P2-13).
7. **Admin data pages**: Courses (NPTEL & free), Course catalogue, Import, Matching & model, Evaluation, Honours rules.
8. **Admin people and institution**: Users, Faculty, Students, Institution (P1-04 overflow), Courses.
9. **Entry pages**: Login (focused sign-in card, h1, P2-11) and Home (short product description, status reduced, P2-09/P2-12); favicon (P3-01).

Each page: P0/P1 first, then layout; loading/empty/error states on every list; busy feedback on every async action; checked at 375/768/1440; then committed.

### Phase 4: Accessibility and performance
Landmarks and headings on every page; focus ring visible on every control; dialogs: focus trap, Esc, focus return; axe at 375 and 1440 on every page with **zero violations** as the target; Lighthouse accessibility ≥ 95 everywhere; CLS ≈ 0; no horizontal scroll at ≥ 320 px. Chart.js only on dashboard pages; no full-catalogue downloads.

### Phase 5: Verification
`pytest` (all), the installation smoke test, a Playwright walkthrough of each role's core workflow (including forms with valid and invalid input), click-test of every control, screenshots into `docs/ui-audit/after/` (screenshots kept outside the repo, see `docs/ui-audit/README.md`), console/network checks, axe and Lighthouse before/after table. Anything not runnable is reported as not run.

## Risks

| Risk | Mitigation |
|---|---|
| Tests that inspect frontend files (`test_frontend_syntax.py`: script syntax and script tags; `test_dashboard.py`: no hardcoded figures in dashboard scripts) | Keep file names; run the suite before every commit |
| Visual regressions on pages not yet migrated while the shared CSS changes | Phase 2 changes the shared layer in one step and re-screenshots all pages before committing |
| Bootstrap's own styles fighting the new tokens | Map tokens onto Bootstrap variables instead of overriding components one by one |
| A collection run is in progress on the live server | Screenshots and checks only read data; nothing in this plan writes to the database |
| Scope: 26 pages, 37 scripts | Shared components first, so most pages improve in Phase 2 and Phase 3 is mostly layout |

## Needs your approval

1. This plan as a whole.
2. The icon set (decision 4): Bootstrap Icons subset, or no icons.
3. The accent colour #1f5fbf (decision 1), or name another.
