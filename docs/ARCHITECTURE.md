# Architecture

Status: **proposed** (Phase 0). Nothing here is implemented yet.

## 1. Layers

```
frontend/   static HTML + Bootstrap 5 + vanilla JS + Chart.js  (served by Flask)
   │  fetch() JSON, cookie session, X-CSRF-Token header
backend/routes/      Flask blueprints: HTTP only (parse, validate, authorize, respond)
backend/services/    use-case logic, transactions, orchestration
backend/ai/          embeddings, alignment, competency, ranking, explanation, kg, evaluation
                     (pure Python + numpy/sklearn/networkx; no Flask imports)
backend/models/      data-access (repository) functions, parameterized SQL only
backend/database/    connection factory (FK ON, WAL, busy_timeout), transaction helper
database/            schema.sql, migrations/NNN_*.sql, init_db.py, create_admin.py
SQLite file          data/deeplearnedu.db (path from .env, relative)
```

Boundary rules:
- Routes never run SQL.
- `ai/` never touches Flask or the request. It receives plain data from services and returns plain results.
- Only `models/` runs SQL.
- The frontend has no business logic, only rendering. Role checks happen on the server. The UI hides controls only as a convenience.

## 2. Module map

| Package | Modules (planned) |
|---|---|
| `backend/routes` | `auth.py`, `admin.py`, `faculty.py`, `student.py`, `syllabus.py`, `nptel.py`, `alignment.py`, `recommendations.py`, `feedback.py`, `kg.py`, `config_api.py`, `evaluation.py` |
| `backend/services` | `auth_service`, `user_service`, `academic_service`, `syllabus_service`, `pdf_service`, `nptel_import_service`, `alignment_service`, `competency_service`, `recommendation_service`, `path_service`, `minor_degree_service`, `feedback_service`, `curriculum_compare_service`, `evaluation_service`, `audit_service`, `config_service` |
| `backend/ai` | `embedder.py` (model load, offline fallback, cache), `similarity.py`, `competency.py`, `ranking.py`, `confidence.py`, `explainer.py`, `kg_builder.py`, `paths.py`, `feedback_learning.py`, `metrics.py` |
| `backend/utils` | `security.py` (decorators, CSRF, rate limit), `validation.py`, `files.py` (magic bytes, safe names), `errors.py`, `logging_setup.py` |

## 3. Data flow

```mermaid
flowchart LR
  subgraph Inputs
    A1[Admin: CSV/Excel NPTEL import]
    A2[Admin: students/courses/grades CSV]
    F1[Faculty: syllabus PDF / manual]
    F2[Faculty: topic evidence CSV]
    F3[Faculty: prerequisite edges]
  end
  F1 --> X[PyMuPDF extract → DRAFT topics]
  X --> R{Faculty review}
  R -- approve --> T[(Approved topics, immutable version)]
  R -- reject/fail --> M[Manual entry]
  M --> T
  A1 --> N[(NPTEL courses/modules + freshness)]
  A2 --> S[(Students, enrolments, grades)]
  F2 --> E[(Topic evidence)]
  F3 --> P[(Prerequisite edges)]
  T --> EMB[Embedder all-MiniLM-L6-v2 + cache]
  N --> EMB
  EMB --> AL[(Alignments: cosine, band)]
  T --> C[Competency calc]
  E --> C
  C --> G[(Gaps / Insufficient evidence)]
  P --> KG[NetworkX DiGraph]
  AL --> KG
  T --> KG
  G --> RK[Ranking: weights from config]
  AL --> RK
  KG --> RK
  N --> RK
  RK --> RR[(Recommendation run + factor values)]
  RR --> EXP[Explainer + confidence]
  RR --> PATH[Path builder topo-sort]
  KG --> PATH
  S --> H[Minor Degree rules engine]
  EXP --> UI[Dashboards]
  PATH --> UI
  H --> UI
  UI --> FB[(Faculty feedback)]
  FB --> FL[Feedback learning gated by min N]
  FL --> RK
  FB --> MET[Metrics]
  AL --> MET
```

## 4. API list (REST, JSON, prefix `/api`)

**Roles:** S = student, F = faculty, A = admin. Every route that changes state needs a CSRF header.

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/auth/login` | public (rate-limited) | Session login |
| POST | `/auth/logout` | any | Logout |
| GET | `/auth/me` | any | Current user, role, CSRF token |
| POST | `/auth/change-password` | any | Change own password |
| GET/POST/PATCH | `/admin/users[/<id>]` | A | User management |
| GET/POST/PATCH | `/admin/departments`, `/admin/programs`, `/admin/periods` | A | Institutional structure |
| GET/POST/PATCH | `/courses[/<id>]` | A (write), F/S (read) | Courses |
| POST | `/admin/import/students` · `/admin/import/grades` | A | CSV import with preview and errors |
| GET/PATCH | `/faculty/profile` | F | Own profile, teaching needs |
| POST | `/syllabus/upload` | F | PDF upload → draft version |
| GET | `/syllabus/<version_id>` | F/A | Draft or approved topics |
| PATCH | `/syllabus/<version_id>/topics` | F | Edit draft topics (approved versions are read-only) |
| POST | `/syllabus/<version_id>/approve` | F | Freeze version |
| POST | `/syllabus/manual` | F | Manual syllabus entry |
| GET/POST/PATCH | `/nptel/courses[/<id>]` · `/nptel/modules` | A (write), all (read) | NPTEL data |
| POST | `/nptel/import` (preview/commit) | A | CSV/Excel import |
| POST | `/alignment/run` | F/A | Compute alignments for an approved version |
| GET | `/alignment?version_id=` | F/A | List with band |
| POST | `/alignment/<id>/label` | F | Ground-truth label |
| POST | `/evidence/import` | F | Topic evidence CSV |
| GET | `/students/<id>/competency` | S (self), F, A | Competency + gaps |
| POST | `/recommendations/run` | F/A (S for self: I) | New recommendation run |
| GET | `/students/<id>/recommendations` | S (self), F, A | Ranked list + confidence |
| GET | `/recommendations/<id>/explanation` | S (self), F, A | Factor breakdown |
| GET | `/students/<id>/why-not/<nptel_id>` | S (self), F, A | "Not recommended" explanation |
| GET | `/students/<id>/path` | S (self), F, A | Learning path |
| GET | `/students/<id>/minor-degree` | S (self), F, A | Rule-by-rule eligibility |
| POST | `/recommendations/<id>/feedback` | F | Accept / reject / correct |
| GET/POST | `/prerequisites` · DELETE `/prerequisites/<id>` | F/A | Edges + validation report |
| GET | `/kg/graph?scope=` | F/A | Nodes and edges for visualization |
| GET | `/kg/issues` | F/A | Cycles, missing prerequisites |
| GET | `/curriculum/compare?from=&to=` | F/A | Version diff |
| GET/PUT | `/config/{thresholds,weights,minor-degree-rules,feedback}` | A (write), F (read) | Configuration |
| GET | `/evaluation/report` | F/A | Metrics with sample sizes |
| GET | `/admin/audit-log` | A | Activity log |
| GET | `/system/model-status` | A | Embedding model state |

## 5. Auth flow

1. `POST /api/auth/login` with username and password. The server checks the login rate limit (per IP and username, counted in the `login_attempts` table), then verifies the password with `werkzeug.security.check_password_hash`.
2. On success: `session.clear()`, then set `user_id`, `role` and a random `csrf_token`. The session cookie is signed with `SECRET_KEY` from `.env` and set with `HttpOnly`, `SameSite=Lax`, and `Secure` when `SESSION_COOKIE_SECURE=1`. The session lifetime is configurable.
3. The frontend calls `GET /api/auth/me` and stores the CSRF token in memory. It sends `X-CSRF-Token` on POST, PUT, PATCH and DELETE. *(As implemented in P2: `/me` also issues a token to anonymous visitors, so `/login` requires one too. The session additionally holds a per-user `session_nonce`. It is checked on every request and rotated on logout or password change, which revokes old cookies. A role change or deactivation also invalidates the session.)*
4. A `before_request` hook rejects any request that changes state without a valid token (403).
5. Decorators: `@login_required` and `@role_required('faculty','admin')`. A `@self_or_roles` check lets a student read only their own data.
6. Every login, failed login, import, approval, config change and feedback is written to `activity_log`.
7. Errors: a central handler returns `{error, code}` and logs the stack trace on the server only.

## 6. Knowledge graph storage

**Principle:** the domain tables are the source of truth, and no data is duplicated in a separate graph store. The only edges stored separately are the ones with their own meaning, such as prerequisites and labels.

| Node type | SQLite table | Node key |
|---|---|---|
| Department | `departments` | `dept:<id>` |
| Course | `courses` | `course:<id>` |
| CurriculumVersion | `syllabus_versions` (immutable after approval) | `ver:<id>` |
| Topic (competency) | `topics` (FK version) | `topic:<id>` |
| LearningOutcome (CO) | `learning_outcomes` | `co:<id>` |
| Faculty | `faculty` | `fac:<id>` |
| Student | `students` | `stu:<id>` |
| NPTELCourse | `nptel_courses` | `nc:<id>` |
| NPTELModule | `nptel_modules` | `nm:<id>` |

| Edge type | Stored in | Attributes |
|---|---|---|
| `HAS_VERSION` Course→Version | `syllabus_versions.course_id` | period |
| `HAS_TOPIC` Version→Topic | `topics.version_id` | unit_no, order |
| `MAPS_OUTCOME` Topic↔CO | `topic_outcomes` | — |
| `TEACHES` Faculty→Course | `faculty_courses` | period |
| `NEEDS_SUPPORT` Faculty→Topic | `faculty_needs` | priority |
| `ENROLLED` Student→Course | `enrolments` | period, grade |
| `HAS_EVIDENCE` Student→Topic | `topic_evidence` (aggregated) | mastery, n_assessments |
| `HAS_MODULE` NPTELCourse→Module | `nptel_modules.course_id` | week_no |
| `ALIGNS_TO` Topic→Module/NPTELCourse | `alignments` | cosine, band, model, run_id, label |
| `PREREQ_OF` X→Y (course, topic or NPTEL course) | `prerequisite_edges(src_type, src_id, dst_type, dst_id, source, verified, created_by)` | source = manual/import, verified flag |

`kg_builder.build_graph(scope)` reads these tables with parameterized SELECTs and returns an `nx.DiGraph` with typed nodes (`type`, `label`) and typed edges.

- **Prerequisite analysis** uses the subgraph of `PREREQ_OF` edges: `nx.simple_cycles` and `nx.is_directed_acyclic_graph`. Nodes with no prerequisite information are reported as "missing prerequisite data".
- **Paths** use a topological sort of the subgraph induced by the recommended courses plus their unmet ancestors.
- The graph is built per request. If profiling shows a need, it is cached in memory, keyed on a `kg_version` counter that is bumped by triggers or services on writes.

## 7. Configuration storage

| Table | Content |
|---|---|
| `config_settings(key, value_json, value_type, description, updated_by, updated_at)` | Scalars: K, min evidence count, feedback min sample, freshness max age, model path |
| `similarity_thresholds(id, strong, partial, weak, active, created_by, created_at, eval_f1)` | Versioned. One active row. The evaluation result is stored with it |
| `weight_sets(id, name, coverage, prereq_fit, redundancy_penalty, availability, freshness, faculty_priority, source ['manual'|'feedback'], parent_id, active, created_at)` | Versioned. Feedback learning creates a new row and never edits an old one |
| `minor_degree_rule_sets(id, name, status ['awaiting_confirmation'|'confirmed'], source_document, effective_from)` + `minor_degree_rules(id, rule_set_id, criterion, operator, value, description)` | The placeholder set has status `awaiting_confirmation` and no invented values |
| `grade_points(scale_id, grade, points)` | Q-03 |

Every config change writes `activity_log` with the old and new values. Recommendation runs store the `weight_set_id` and `threshold_id` they used, so results can be reproduced and explained.

## 8. Embedding model handling

`embedder.get_model()`:
1. Load from `MODEL_DIR` (default `models/all-MiniLM-L6-v2`).
2. If it is missing and `ALLOW_MODEL_DOWNLOAD=1`, download once into `MODEL_DIR`.
3. On failure, set the status to `unavailable` with a reason. Alignment endpoints then return a 503 with `{error: "Embedding model unavailable", how_to_fix: "see docs/OFFLINE_MODEL.md"}`. Features that don't need the model keep working.

Embeddings are cached in `embeddings(text_hash, model_name, dim, vector BLOB)`.
