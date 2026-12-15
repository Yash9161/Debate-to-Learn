# Phase 4: accessibility and performance

All interactive checks ran against a separate server (port 5055) on a copy of the database, never the real one.

| Check | Result |
|---|---|
| Structure and keyboard (`a11y_keyboard.py`): one h1, main, nav landmark, no heading-level jumps, skip link on all 26 pages; account menu, dialog focus/trap/Esc/focus return, confirm dialog, tabs (arrows, Home/End, roving tabindex), bottom bar, course picker combobox | 71 / 71 pass |
| axe on states a page load does not show (`a11y_states.py`): every tab, account menu, first add/edit dialog empty and with errors, at 1280 and 375 px | 58 / 58 clean; no empty submit sent a request |
| Every page at 320 px | 26 / 26: no overflow, console error, failed request or axe violation |
| 200% zoom (640 px CSS viewport) on student, faculty recommendations, admin courses, sign-in | no horizontal scroll |
| `prefers-reduced-motion: reduce` | transitions 0 s, skeleton animation off |
| Lighthouse (mobile), 26 pages, before -> after | accessibility avg 94 -> 100 (min 90 -> 100); best practices 96 -> 100; performance avg 76 -> 84 (min 18 -> 68); worst CLS 0.703 -> 0.065 |
| Capture of 26 pages x 375/768/1440 | 78 / 78 clean |

Fixes in this phase: skip link on every page; sidebar is a `nav` landmark; Tab/Shift+Tab wrap inside dialogs (Bootstrap let focus reach the browser chrome for one press); Esc closes the course search list even when nothing matches.

Tried and reverted: `defer` on all scripts. It moved the shell's layout after first paint and raised CLS (Institution 0 -> 0.78).

Known: simple pages are 3-9 Lighthouse performance points lower than before (LCP +0.3-0.6 s on emulated slow 4G) because the shared CSS, `ui.js` and icon sprite add ~75 KB, sent uncompressed. See docs/suggestions.md item 14.
