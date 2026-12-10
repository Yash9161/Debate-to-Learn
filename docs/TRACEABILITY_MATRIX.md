# Traceability Matrix

> **Current status lives in `docs/STATUS.md`.** The Status column below was written in Phase 0 and is not kept up to date phase by phase; read STATUS.md for what is implemented and tested.

**Sources:**
- Synopsis keys (`[Abs]`, `[Obj-n]`, `[TL-n]`, `[Title]`) are defined in `SYNOPSIS_ANALYSIS.md`.
- `[Brief]` = `CLAUDE.md`.
- **(I)** = inferred and awaiting confirmation.

**Types:**
- **F** = functional
- **NF** = non-functional
- **C** = constraint

**Phases** (see `PHASES.md`):

| # | Phase | # | Phase |
|---|---|---|---|
| P0 | Requirements/architecture | P8 | Recommendations |
| P1 | Database | P9 | Learning paths + KG |
| P2 | Auth | P10 | Explainability + Honours |
| P3 | Academic data | P11 | Dashboards |
| P4 | Syllabus + PDF | P12 | Feedback + curriculum comparison |
| P5 | NPTEL | P13 | Integration / testing / security / docs |
| P6 | Semantic matching | P14 | Windows deployment |
| P7 | Competency | | |

**Status:** every row is **Not implemented** (no application code exists as of Phase 0).

## Functional requirements from the synopsis

| ID | Source | Description | Type | Depends on | Phase | Status |
|---|---|---|---|---|---|---|
| SYN-01 | [Obj-1], [Abs] | Store and manage **faculty profiles** | F | BRF-04 | P3 | Not implemented |
| SYN-02 | [Obj-1] | Store and manage **courses** (code, title, credits, semester, department) | F | BRF-02 | P3 | Not implemented |
| SYN-03 | [Obj-1], [Abs] | Store **syllabi** as versioned records of units and topics | F | SYN-02, BRF-16 | P4 | Not implemented |
| SYN-04 | [Abs] | Store **learning outcomes** (course outcomes) linked to courses and topics | F | SYN-03 | P4 | Not implemented |
| SYN-05 | [Obj-1], [Abs] | Store **student records** (enrolment, grades, CGPA, topic-level evidence) | F | SYN-02, Q-02, Q-03 | P3 | Not implemented |
| SYN-06 | [Obj-1], [Abs] | Store **NPTEL course data**: courses, modules, run/availability | F | BRF-08, Q-05 | P5 | Not implemented |
| SYN-07 | [Obj-1], [Abs] | Build an **Academic Knowledge Graph** joining all entities above | F | SYN-01…06, BRF-17 | P9 | Not implemented |
| SYN-08 | [Obj-1] "dynamic" (I) | The pipeline supports re-import and update; the KG reflects the current DB without a manual rebuild | F | SYN-07 | P9 | Not implemented |
| SYN-09 | [Abs] | Capture **faculty teaching needs** (topics or courses they want NPTEL support for) (I) | F | SYN-01, SYN-03, Q-12 | P3 | Not implemented |
| SYN-10 | [Obj-2], [Abs] | **Student dashboard** showing records, recommendations and Honours eligibility | F | SYN-05, SYN-16, SYN-22 | P11 | Implemented and tested |
| SYN-11 | [Obj-2] | **Recommend B.E. Honours eligibility** from CGPA and academic performance | F | SYN-05, BRF-14, Q-01, Q-03 | P10 | Not implemented |
| SYN-12 | [Obj-3], [Abs] | **Semantically align** institutional topics and competencies with NPTEL **courses and modules** using sentence embeddings | F | SYN-03 (approved), SYN-06, BRF-18 | P6 | Not implemented |
| SYN-13 | [Obj-3], [Abs] | **Compare alignments across academic periods** and detect added, removed or changed topics and mappings | F | SYN-12, BRF-16, Q-10 | P12 | Implemented and tested |
| SYN-14 | [Obj-4], [Abs] | **Identify each student's competency gaps** | F | SYN-05, SYN-03, BRF-11, Q-02 | P7 | Not implemented |
| SYN-15 | [Abs] | **Rank NPTEL courses** by coverage, prerequisites, redundancy and availability | F | SYN-12, SYN-14, SYN-21 | P8 | Not implemented |
| SYN-16 | [Obj-4] | **Recommend NPTEL courses** that close gaps | F | SYN-15 | P8 | Not implemented |
| SYN-17 | [Obj-4], [TL-4] | **Recommend learning paths** (ordered, prerequisite-respecting, "adaptive") | F | SYN-16, SYN-21 | P9 | Not implemented |
| SYN-18 | [Obj-5], [Abs] | Every recommendation has a **confidence score** (heuristic, not a probability; see BRF-12, Q-11) | F | SYN-15 | P10 | Not implemented |
| SYN-19 | [Obj-5] | **Plain-language explanation** of why a course was **or was not** recommended | F | SYN-15, BRF-13 | P10 | Not implemented |
| SYN-20 | [TL-5] | **Uncertainty-aware** decisions: show uncertainty when data is incomplete | F | SYN-18, BRF-11 | P10 | Not implemented |
| SYN-21 | [Abs], [Obj-4] | **Prerequisite** modelling and checking | F | BRF-17 | P8 (subgraph) / P9 (full KG) | Not implemented |
| SYN-22 | [Obj-6], [Abs] | Faculty **accept / reject / correct** recommendations | F | SYN-16, BRF-04 | P12 | Implemented and tested |
| SYN-23 | [Obj-6] | **Use feedback to improve the system** (only once tested; see BRF-15) | F | SYN-22, Q-13 | P12 | Implemented and tested |
| SYN-24 | [Abs], [TL-6] | Evaluate **alignment P/R/F1** against faculty-labelled pairs | F | SYN-12, BRF-10 | P12 / P13 | Not implemented |
| SYN-25 | [Abs] | Evaluate **Precision@K, NDCG@K** | F | SYN-16, SYN-22 | P13 | Not implemented |
| SYN-26 | [Abs] | Evaluate **path feasibility** | F | SYN-17 | P13 | Not implemented |
| SYN-27 | [Abs] | Evaluate **explanation quality** | F | SYN-19 | P13 | Not implemented |
| SYN-28 | [Abs] | Evaluate **agreement with faculty** | F | SYN-22 | P13 | Not implemented |

## Requirements and constraints from the brief (CLAUDE.md)

| ID | Source | Description | Type | Depends on | Phase | Status |
|---|---|---|---|---|---|---|
| BRF-01 | [Brief] Fixed stack | HTML5/CSS3/vanilla JS/Bootstrap 5/Chart.js frontend; Flask REST backend; Python 3.10+ | C | — | P0–P14 | Not implemented |
| BRF-02 | [Brief] DB | Single-file SQLite with FK ON, WAL, busy_timeout, parameterized SQL, transactions | C/NF | — | P1 | Not implemented |
| BRF-03 | [Brief] Portability | Runs on another Windows PC: no XAMPP, no paid APIs, `run.bat`, venv, relative paths | NF | Q-07 | P14 | Not implemented |
| BRF-04 | [Brief] Roles | Student, faculty and admin roles enforced by backend decorators | F/NF | BRF-02 | P2 | Not implemented |
| BRF-05 | [Brief] Security | Hashed passwords, secrets in `.env`, no hardcoded production passwords | NF | — | P2 | Not implemented |
| BRF-06 | [Brief] Security | Secure cookies, CSRF, server-side validation, safe filenames, PDF magic bytes, upload size limit, login rate limit, activity log, no stack traces | NF | BRF-04 | P2 / P4 / P13 | Not implemented |
| BRF-07 | [Brief] Rule 1 | Never invent data. The app holds no sample data; fictional data exists only in test fixtures (changed 2026-12-10) | C | BRF-02 | P1 / P11 | Not implemented |
| BRF-08 | [Brief] Rule 2 | NPTEL data comes from manual entry or CSV/Excel import, with `last_verified_date` and a verified/sample flag | F | BRF-02, Q-05 | P5 | Not implemented |
| BRF-09 | [Brief] Rule 3 | PDF extraction is a draft. Faculty review and approve it before AI use. Failures are shown, never fabricated | F | SYN-03 | P4 | Not implemented |
| BRF-10 | [Brief] Rule 4 | Strong/partial/weak similarity thresholds are configurable and evaluated against faculty labels | F | SYN-12 | P6 | Not implemented |
| BRF-11 | [Brief] Rule 5 | "Insufficient evidence" is shown instead of a score when topic-level evidence is missing | F | SYN-14 | P7 | Not implemented |
| BRF-12 | [Brief] Rule 6 | Recommendation scores are heuristic with configurable weights and never labelled as probabilities | C | SYN-15 | P8 | Not implemented |
| BRF-13 | [Brief] Rule 7 | Explanation factors: matched/unmatched topics, gaps addressed, prerequisite fit, availability, weight breakdown, data freshness, uncertainty | F | SYN-19 | P10 | Not implemented |
| BRF-14 | [Brief] Rule 8 | Honours rules are configurable in the DB, with a placeholder "Awaiting institutional confirmation" | F | SYN-11, Q-01 | P10 | Not implemented |
| BRF-15 | [Brief] Rule 9 | Feedback "learning" is claimed only if implemented and tested with a minimum sample size | C | SYN-23 | P12 | Implemented and tested |
| BRF-16 | [Brief] Rule 10 | Curriculum versions are immutable; comparison never overwrites | C | SYN-03 | P4 / P12 | Not implemented |
| BRF-17 | [Brief] Rule 11 | Prerequisites are NetworkX edges with cycle detection and missing-data detection; edges are never guessed | F | SYN-21 | P8 / P9 | Not implemented |
| BRF-18 | [Brief] Rule 12 | Model missing → degrade gracefully, show a clear error, provide an offline-install path | NF | SYN-12, Q-08 | P6 / P14 | Not implemented |
| BRF-19 | [Brief] Honesty | Dashboard numbers come from DB queries; no dead buttons; errors are surfaced | NF | — | P11 / P13 | Not implemented |
| BRF-20 | [Brief] Workflow | Pytest tests for empty data, invalid input, invalid files and role authorization; STATUS.md kept current | NF | — | all | Not implemented |
| BRF-21 | [Brief] Folder structure | Layout as specified in CLAUDE.md | C | — | P1 | Not implemented |
| BRF-22 | [Brief] Roles | **Admin** functions: user management, configuration, imports, audit log (I: the exact admin scope is not specified) | F | BRF-04 | P2 / P11 | Not implemented |
