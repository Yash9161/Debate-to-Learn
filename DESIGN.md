# DeepLearnEdu design system

A focused, utilitarian tool: dense where people work (tables, forms), calm where they read (explanations).
Implemented in `frontend/css/app.css` (tokens + Bootstrap 5.3 mapping) and `frontend/js/ui.js` (components).
This replaces the earlier `getdesign` Vercel template (redesign, Phase 2, see `audit/PLAN.md`).

## Principles

- Neutral surfaces separated by borders and spacing. No decorative containers, gradients, glow, glass or floating shapes.
- One accent colour. Colour otherwise only signals state (success, warning, danger) or priority.
- Hierarchy from weight and spacing, not size. Headings are modest.
- Elevation (shadow) only for layers above the page: menus, dialogs, toasts, the course picker list.
- Motion only as state feedback (150 ms), switched off under `prefers-reduced-motion`.
- Copy names the actual thing ("Add course", "Delete draft"). Scores are always described as heuristic, never as probabilities.

## Tokens (`:root` in app.css)

| Group | Tokens |
|---|---|
| Neutrals | `--dle-bg` #f6f7f9 (page) · `--dle-surface` #fff · `--dle-subtle` #f1f3f5 (hover, skeleton) · `--dle-border` #e2e5e9 · `--dle-border-strong` #cdd2d8 · `--dle-text` #1b1f24 · `--dle-text-2` #57606a (secondary, 6.4:1) · `--dle-text-3` #8c959f (placeholders/disabled only) |
| Accent | `--dle-accent` #1f5fbf (6.1:1 on white) · hover #194f9f · wash #e9f0fb |
| State | success #1a7f37 / #e7f5eb · warning #7d5400 / #fff4d5 · danger #cf222e / #ffeceb (all ≥ 4.5:1 on their wash and on white) |
| Type | one family (system UI: Segoe UI / Roboto). Sizes: 12 · 13 · 14 (body) · 16 · 20 · 24 px (`--dle-fs-1` … `--dle-fs-6`). h1 24 (20 on phones), h2 20, h3–h5 16, h6 14. Monospace only for codes and IDs |
| Spacing | 4 / 8 px scale (Bootstrap spacers 1–5 = 4, 8, 16, 24, 48 px) |
| Radius | 4 px controls (`--dle-radius-1`), 8 px surfaces (`--dle-radius-2`), pill for badges |
| Elevation | `--dle-shadow-pop` for menus, modals, toasts, picker list |
| Layers | top bar 1020 · student bottom nav 1030 · Bootstrap offcanvas/modals · toasts 1090 |
| Breakpoints | Bootstrap: sm 576, md 768, lg 992, xl 1200. Below 576 tables stack; below 992 the sidebar is a drawer; below 768 students get a bottom tab bar |

## Components (`DLE.*` in ui.js)

| Component | Use | States |
|---|---|---|
| `icon(name)` | Bootstrap Icons subset (`assets/vendor/bootstrap-icons-1.13.2/icons.svg`, 44 icons, MIT). Decorative unless given a label | – |
| Buttons (Bootstrap classes) + `busy(button, action)` | primary = accent, outline-secondary = neutral, danger for destructive | default, hover, focus-visible (2 px accent ring), active, disabled, busy (spinner, disabled) |
| `field({label, input, hint, optional})` | every form control: label, hint, inline error slot wired with `aria-describedby` | default, focus, invalid (`aria-invalid`, message), disabled |
| `validateForm(form)` / `showApiError(form, res, box)` | client checks from input attributes before sending; server field errors shown on the field | – |
| `scrollRegion(table, label)` | keyboard-reachable scroll container for wide tables | focus ring |
| `.table-stack` + `labelCells(table)` | below 576 px rows become blocks: first cell as title, others as label/value pairs | loading (`skeletonRows`), empty (`emptyState`), error (`errorState` with retry) |
| `modal(title)` | named dialog (`aria-labelledby`), full-screen on phones, focus returns to the opener | – |
| `confirmDialog({title, message, danger})` | replaces `window.confirm` for destructive or irreversible actions | – |
| `tabs(items)` | sections within a page; arrow keys, Home/End | selected, focus |
| `coursePicker({label, onPick})` | search-as-you-type over the course catalogue (nothing loaded up front) | searching, results, none, error |
| `emptyState`, `errorState`, `skeleton` | every list and async section | – |
| `toast(message, kind)` (shell.js) | confirmation after an action; errors stay longer | success, danger |
| `when(iso)`, `plural(n, word)` | readable local dates and counts | – |

## Layout

- Signed-in pages: sticky top bar (account menu), sidebar navigation grouped by task with icons (drawer below 992 px), content max 1200 px.
- Page header: h1 + one-line description; the sample-data notice sits inside `<main>` under it.
- Sections: cards (bordered, no shadow) only where content is a unit; repeated items (recommendations, courses) are cards; lists are tables.
- Charts only when at least two categories have data; otherwise the figures are shown as text. Every chart has a data table.
