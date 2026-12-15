# Security Review

Reviewed: 2026-12-09, end of Phase 13. Scope: the Flask API, the static frontend, the SQLite database layer, uploads and imports, configuration and the git repository. Method: each checklist item from `CLAUDE.md` (Roles and security) and `FEATURE_CHECKLIST.md` (Security) was checked in the code and linked to the automated tests that cover it. Findings fixed in this phase are listed at the end.

This is a self-review by the developer tooling, not an independent penetration test.

## Checklist

| # | Control | Status | How it is implemented | Evidence (tests) |
|---|---|---|---|---|
| 1 | Password hashing | Pass | werkzeug scrypt; password policy (minimum length; must not contain the username); no default admin password (`create_admin.py` prompts) | `test_auth.py` |
| 2 | Secrets only in `.env` | Pass | `SECRET_KEY`, sample password and paths come from `.env`; `.env`, `*.db`, `uploads/*`, `models/*` are git-ignored. `git ls-files` shows no `.env`, database or upload; a search of the history found no password literal | manual check (this review) |
| 3 | Session cookies | Pass (local) | HttpOnly, SameSite=Lax, named `dle_session`, idle expiry (`SESSION_LIFETIME_MINUTES`). `Secure` is off by default because the demo runs on plain HTTP; set `SESSION_COOKIE_SECURE=1` behind HTTPS | `test_auth.py` |
| 4 | Session fixation / revocation | Pass | session cleared and re-issued at login; a per-user nonce revokes every session on logout, password change, role change and deactivation | `test_auth.py` |
| 5 | CSRF | Pass | every POST/PUT/PATCH/DELETE under `/api` needs the `X-CSRF-Token` header (token from `/api/auth/me`) | `test_auth.py` |
| 6 | Authorization on the server | Pass | every `/api` route is `@public`, `@login_required` or `@role_required(...)`; per-record checks (own student record, faculty's own course for edits) in the services | `test_every_api_route_declares_access`, `test_every_protected_route_rejects_anonymous`, **new** `test_every_role_restricted_route_refuses_other_roles` (each role vs each route it may not use: all 403), per-feature access tests |
| 7 | Role pages | Pass (defence in depth) | `/student/`, `/faculty/`, `/admin/` pages need the matching role; path normalised and lower-cased (Windows) | `test_admin_pages_hidden_from_anonymous` and related |
| 8 | Login rate limit | Pass | 5 failures per username and 20 per IP within 15 minutes (configurable); failures are counted even when the login is refused | `test_auth.py` |
| 9 | Input validation | Pass | JSON bodies go through declarative `clean()` (types, ranges, lengths, choices; unknown fields rejected); query parameters through `query_int` or explicit checks; CSV/XLSX rows validated one by one | validation cases in every feature test file |
| 10 | SQL injection | Pass | parameterised SQL everywhere. The only formatted SQL inserts table/column names checked against an identifier pattern (`rows._ident`), fixed constants, or generated `?` placeholder lists | manual check (this review) |
| 11 | XSS | Pass | the frontend builds the DOM with `textContent` (`DLE.el`); the one `innerHTML` is a static template with no data. CSP `default-src 'self'`, no inline scripts or styles | `test_app.py` (headers), `test_frontend_syntax.py` |
| 12 | Security headers | Pass | CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin` | `test_app.py` |
| 13 | File uploads | Pass | `.pdf` only, `%PDF-` magic bytes, size limit (`MAX_UPLOAD_MB`, 413), page limit, random stored name outside the static folder, path-traversal-safe download, SHA-256 logged | `test_syllabus_api.py` |
| 14 | Spreadsheet imports | Pass | `.csv`/`.xlsx` only, read-only streaming, column and row limits, per-row validation, preview always rolled back | `test_imports.py` |
| 15 | CSV export (formula injection) | Pass (fixed) | cells starting with `= + - @`, tab or CR are prefixed with `'`; download filename sanitised | **new** `test_csv_export_neutralises_formulas` |
| 16 | Errors | Pass | JSON errors with a code and message; no stack traces or SQL to users; full details only in the server log | `test_app.py` |
| 17 | Activity logging | Pass | every user action that changes data writes to `activity_log` in the same transaction (logins, denials, all create/update/delete, approvals, runs, feedback, ratings, settings). An AST scan found no service function that writes without logging, apart from three helpers whose callers log and the embedding cache. Secrets are refused by the logger | `test_auth.py`, E2E action check in `test_demo_flow` |
| 18 | Read-only operations | Pass | curriculum comparison runs under `PRAGMA query_only`; approved syllabus versions and confirmed rule sets are frozen by DB triggers | `test_compare.py`, `test_syllabus_api.py`, `test_explain_minor_degree.py` |
| 19 | Database integrity | Pass | foreign keys ON, WAL, busy_timeout 5000 ms, transactions, CHECK constraints | `test_db.py` |
| 20 | Third-party code | Pass | Bootstrap 5.3.9 and Chart.js 4.6.3 vendored and checked against their published SHA-512; kept byte-for-byte by `.gitattributes`; no CDN | manual check |
| 21 | Outbound requests (catalogue collector) | Pass | only `https://` URLs built from a fixed list of two sites (no user-supplied URLs, so no SSRF); robots.txt read and obeyed per host, unreadable robots.txt blocks the host; ≥ 1 s between requests; identifying User-Agent; 30 s timeout; 8 MB size limit; no cookies, no JavaScript, no bypassing of bot challenges; pages are parsed as text, never executed | `test_catalog.py` |

## Open items and accepted risks

These are not defects in the current scope, but you should know about them before a public deployment.

1. **Faculty can see every student** (A-51): any faculty user can view any student's record, competency and recommendations, not only students in their own courses. Editing evidence is limited to their own courses. If the institution requires stricter separation, this needs a decision (see `docs/suggestions.md`).
2. **Plain HTTP and the development server.** `run.py` uses the Flask/Werkzeug server bound to `127.0.0.1`. That is fine for a single-machine demo. For a LAN or internet deployment, use a production WSGI server behind HTTPS and set `SESSION_COOKIE_SECURE=1`.
3. **Dependency vulnerability audit not run.** `pip-audit` is not installed and was not added without approval. Run it before any deployment: `pip install pip-audit` then `pip-audit -r requirements.txt`.
4. **No account lockout or CAPTCHA** beyond the rate limit. The rate limit slows guessing but does not lock accounts.
5. **Sample accounts shared one password** (resolved 2026-12-10): all sample data and accounts were removed by migration 015, and the seed script no longer exists.
6. **Debug mode** must stay off (`FLASK_DEBUG=0`); the debugger allows code execution if exposed.

## Fixed in this review

- CSV export: tab and carriage return were not treated as formula starts; the download filename was not sanitised.
- Added the role sweep test (#6) and the CSV export test (#15).
