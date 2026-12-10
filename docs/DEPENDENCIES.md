# Feature Dependencies

A feature cannot be marked done before every feature it depends on is done.

## Dependency graph

```mermaid
graph TD
  DB[SQLite schema + init] --> AUTH[Auth + roles + CSRF]
  AUTH --> ACAD[Academic data: depts, courses, faculty, students, grades]
  ACAD --> SYL[Syllabus versions + topics + COs]
  SYL --> PDF[PDF upload + draft extraction]
  PDF --> APPROVE[Faculty approval of topics]
  SYL --> APPROVE
  DB --> NPTEL[NPTEL courses/modules import]
  MODEL[Sentence-transformer model available] --> EMB[Embedding service + cache]
  APPROVE --> EMB
  NPTEL --> EMB
  EMB --> ALIGN[Semantic alignment + bands]
  ALIGN --> LABELS[Faculty alignment labels]
  LABELS --> THR[Threshold evaluation P/R/F1]
  ACAD --> EVID[Topic-level evidence]
  APPROVE --> EVID
  EVID --> COMP[Competency + gaps / Insufficient evidence]
  PREREQ[Prerequisite edges, verified] --> PG[NetworkX prereq graph + cycle/missing checks]
  COMP --> REC[Recommendation ranking]
  ALIGN --> REC
  PG --> REC
  NPTEL --> REC
  CFG[Config: weights, thresholds] --> REC
  REC --> PATH[Learning paths]
  PG --> PATH
  REC --> EXPL[Explanations + confidence + uncertainty]
  PATH --> EXPL
  ACAD --> HON[Honours eligibility]
  HRULES[Honours rules in DB] --> HON
  REC --> FB[Faculty accept/reject/correct]
  FB --> LEARN[Feedback re-weighting, gated by min sample]
  FB --> METRICS[P@K, NDCG@K, agreement]
  PATH --> METRICS
  SYL --> CMP[Curriculum version comparison]
  ALIGN --> CMP
  ACAD --> KG[Full Academic KG]
  ALIGN --> KG
  PG --> KG
  EXPL --> DASH[Dashboards]
  HON --> DASH
  COMP --> DASH
```

## Key dependency statements

| Feature | Needs | Why |
|---|---|---|
| Semantic alignment | **Approved** syllabus topics, NPTEL modules, a loaded model | Rule 3: draft topics never feed AI. NPTEL modules are the alignment targets |
| Threshold calibration | Alignments + faculty-labelled pairs | Rule 4: thresholds are evaluated against labels |
| Competency / gaps | Approved topics + topic-level evidence for each student | Rule 5: CGPA alone is not evidence |
| Recommendations | Gaps + alignments + prerequisite graph + NPTEL availability + weights | Coverage needs gaps × alignment; prerequisite fit needs the graph; availability comes from NPTEL data |
| Learning paths | Recommendations + prerequisite graph (acyclic) | Topological order is impossible if the graph has a cycle, so cycles must be reported first |
| Explanations | The stored factor values from the recommendation run | Rule 7: explanations come only from computed factors |
| Confidence / uncertainty | Data completeness flags (evidence coverage, freshness, missing prerequisites) | Rule 5 and [TL-5] |
| Honours eligibility | CGPA/grade data + rules in the DB | Rule 8. Shows "Awaiting institutional confirmation" until Q-01 is answered |
| Feedback learning | A stored set of validated feedback ≥ the minimum sample size + tests | Rule 9 |
| Curriculum comparison | ≥ 2 immutable syllabus versions of the same course (+ alignments for each) | Rule 10, SYN-13 |
| Evaluation metrics | Faculty labels (alignment), feedback (P@K, NDCG, agreement), paths | No ground truth means no metric. The report shows "no labelled data" |
| Dashboards | Every upstream service | Rule: no hardcoded numbers |

## External or information blockers

| Blocker | Blocks | Default if not answered |
|---|---|---|
| Q-01 Honours criteria | Final Honours logic | Placeholder rule "Awaiting institutional confirmation" |
| Q-02 Source of topic evidence | Competency, gaps, recommendations | CSV of per-topic assessment scores (proposed format in OPEN_QUESTIONS) |
| Q-04 Syllabus PDF samples | Reliable extraction | Generic heading/bullet extractor plus manual entry |
| Q-05 NPTEL dataset | Real recommendations | Collected from the official NPTEL and MIT OCW sites, or entered / imported by an admin |
| Q-08 Internet for model | Semantic features on the target PC | Offline copy in `models/` |
