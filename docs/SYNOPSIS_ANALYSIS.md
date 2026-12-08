# Synopsis Analysis — DeepLearnEdu

Phase 0 deliverable. Source: `docs/synopsis.pdf` (1 page). That is the only source of requirements. `CLAUDE.md` (the "brief") adds constraints on how the system is built; it is cited separately.

## Citation keys

The synopsis has no numbered sections, so this document uses these keys:

| Key | Synopsis location |
|---|---|
| `[Title]` | Title: "DeepLearnEdu: A Multimodal Framework for Personalized Educational Recommendation" |
| `[Abs]` | Abstract paragraph |
| `[Obj-1]` … `[Obj-6]` | Objectives bullets 1–6, in order |
| `[TL-1]` … `[TL-6]` | Project Timeline (6 Months) table rows 1–6 |
| `[Brief]` | `CLAUDE.md` (constraints and domain rules, not synopsis requirements) |

Markers used below:
- **(S)**: stated directly in the synopsis.
- **(I)**: *inferred*. Not stated in the synopsis. It is my reading and needs your confirmation; see `OPEN_QUESTIONS.md`.

---

## 1. Problem statement (S)

[Abs]: Choosing suitable NPTEL courses requires matching "faculty teaching needs, syllabi, student competencies, prerequisites and changing course availability, which are usually stored separately". It also says "Keyword search cannot reliably match syllabus topics to NPTEL courses, and existing recommenders rarely explain their decisions."

So the system must do three things:
1. Combine data that is currently kept separately (S).
2. Match by meaning, not keywords (S).
3. Explain its recommendations (S).

## 2. Objectives (S, verbatim intent)

| # | Objective (synopsis wording, condensed) | Cite |
|---|---|---|
| O1 | Build a **dynamic academic data pipeline** that combines faculty profiles, courses, syllabi, student records and NPTEL data into an **Academic Knowledge Graph** | [Obj-1], [Abs], [TL-1] |
| O2 | Provide a **student dashboard** and **recommend B.E. Honours eligibility from CGPA and academic performance** | [Obj-2], [Abs], [TL-2] |
| O3 | **Semantically align** course topics and competencies with NPTEL modules, and **track changes across academic periods** | [Obj-3], [Abs], [TL-3] |
| O4 | Recommend **NPTEL courses and learning paths** that close **competency gaps**, considering prerequisites, coverage and availability | [Obj-4], [Abs], [TL-4] |
| O5 | Give each recommendation a **confidence score** and a **plain-language explanation** of why it was or was not recommended | [Obj-5], [Abs], [TL-5] |
| O6 | Let faculty **accept, reject or correct** recommendations and **use this feedback to improve the system** | [Obj-6], [Abs], [TL-6] |

## 3. Scope

### 3.1 In scope (S)
- **Data entities:** faculty profiles, courses, syllabi, learning outcomes, student records, NPTEL courses and NPTEL modules. [Abs], [Obj-1]
- **Academic Knowledge Graph** that connects these entities. [Abs], [Obj-1]
- **Sentence embeddings** to align institutional topics with NPTEL courses and modules. [Abs]
- **Temporal comparison** of alignments across academic periods, to detect changes. [Abs], [Obj-3]
- **Competency-gap identification** per student. [Abs], [Obj-4]
- **Ranking** of NPTEL courses by coverage, prerequisites, *redundancy* and availability. [Abs]. Note that "redundancy" appears only in the abstract, not in Obj-4.
- **Learning paths**: "adaptive path selection". [Obj-4], [TL-4]
- **Confidence score + explanation**, including for courses that were *not* recommended. [Obj-5]
- **Uncertainty-aware decisions**. [TL-5]
- **Student dashboard** showing records, recommendations and B.E. Honours eligibility. [Abs], [Obj-2]
- **Faculty validation**: accept / reject / correct. [Abs], [Obj-6]
- **Evaluation** (see §5). [Abs], [TL-6]

### 3.2 Added by the brief, not the synopsis
- **Admin role.** The synopsis names only students and faculty. [Brief]
- **Fixed technology stack, SQLite, Windows portability, no paid APIs.** [Brief]
- **PDF syllabus upload and extraction.** (I + Brief) The synopsis says "syllabi" but not "PDF"; the brief specifies PyMuPDF and PDF validation.
- **NPTEL data by manual entry or CSV/Excel import only.** [Brief]
- **Security controls:** CSRF, rate limiting, logging and so on. [Brief]

### 3.3 Out of scope or not stated
- Live scraping or an API connection to NPTEL. The brief allows manual entry or import only.
- Training or fine-tuning models. The brief says no LLM training; the synopsis never mentions training.
- Enrolling in NPTEL, payments, certificates, LMS features.
- Mobile apps.

## 4. Expected functionality, by objective

### O1: Data pipeline and Knowledge Graph
- (S) Bring in faculty profiles, courses, syllabi, learning outcomes, student records and NPTEL data.
- (I) "Dynamic" means data can be re-imported or updated over time without rebuilding the system. The graph is rebuilt from the database whenever it is needed.
- (I) The graph holds these node types: Course, Syllabus version, Topic, Learning Outcome, Faculty, Student, NPTEL Course and NPTEL Module. Edges include teaches, contains, prerequisite-of, aligned-to and has-gap. See `ARCHITECTURE.md`.
- (S) "faculty teaching needs" [Abs]. (I) Faculty can record which topics or courses they want NPTEL support for. **Open question Q-12.**

### O2: Student dashboard and Honours
- (S) The dashboard shows the student's records, recommendations and Honours eligibility.
- (S) Honours eligibility is judged "from CGPA and academic performance".
- (I, Brief) The criteria are configurable rules stored in the database. The official thresholds are unknown, so the system uses a placeholder marked "Awaiting institutional confirmation". **Q-01.**
- (S) The synopsis says the system "recommend[s]" eligibility. (I) That means advisory output, not an official determination.

### O3: Semantic alignment and temporal analysis
- (S) Align course topics **and competencies** with NPTEL **modules**, and also with NPTEL courses [Abs].
- (S) Use sentence embeddings. (Brief) Model: all-MiniLM-L6-v2, scored with cosine similarity.
- (S) Compare alignments across academic periods to detect changes.
- (I) An "academic period" is a curriculum or syllabus version, such as a regulation year or semester offering. NPTEL offerings also change by run (Jan/Jul). **Q-10.**
- (Brief) Similarity counts as evidence only. Strong, partial and weak thresholds are configurable. Faculty review and approve extracted topics.

### O4: Competency gaps and learning paths
- (S) Identify each student's competency gaps.
- (I) A gap is a required topic or competency (from the curriculum) where the student has low or no demonstrated mastery. (Brief) CGPA or marks alone do not show mastery. Without topic-level evidence the system shows "Insufficient evidence". **Q-02.**
- (S) Rank NPTEL courses by coverage, prerequisites, redundancy and availability [Abs]; [Obj-4] lists prerequisites, coverage and availability.
- (I) **Redundancy** means overlap with what the student has already covered or demonstrated, or with other recommended courses. It lowers a course's score.
- (S) Recommend learning paths. (I) A path is an ordered set of NPTEL courses or modules that respects the prerequisite graph (topological order) and availability. "Adaptive" means the path is recomputed when gaps, feedback or availability change.

### O5: Explainability and uncertainty
- (S) Each recommendation gets a "confidence score" and a plain-language explanation, also for courses that were *not* recommended.
- (S) Decisions are "uncertainty-aware" [TL-5].
- (Brief) Scores are heuristic and use configurable weights. They must **never be labelled as probabilities**. Explanations are built from the factors actually computed. **Conflict to resolve:** the synopsis says "confidence score". My proposed default is to show it as "Confidence (heuristic, 0–100)", with a tooltip saying it is not a probability. **Q-11.**

### O6: Faculty validation and feedback
- (S) Faculty accept, reject or correct recommendations.
- (S) The feedback is used "to improve the system".
- (Brief) Learning from feedback may be claimed only if it is implemented and tested, with a minimum sample size. (I) Proposed approach: re-weight or re-rank from validated feedback once N records exist. Until then, the feedback is stored for evaluation only. **Q-13.**
- (I) "Correct" means faculty can replace a recommended course, or fix a topic↔NPTEL mapping.

## 5. Evaluation metrics (S) [Abs], [TL-6]

| Metric | Synopsis term | Operational definition (I) | Ground truth needed |
|---|---|---|---|
| Alignment precision / recall / F1 | "alignment precision, recall and F1" | Predicted topic↔NPTEL-module pairs at or above the threshold, compared with faculty-labelled pairs | Faculty-labelled alignment set |
| Precision@K | "Precision@K" | Share of the top-K recommended courses that faculty mark relevant | Faculty relevance labels per student or profile |
| NDCG@K | "NDCG@K" | Graded relevance (for example 0–2 from faculty) on the ranked list | Graded faculty labels |
| Path feasibility | "path feasibility" | Share of generated paths where every prerequisite is met (by the student or earlier in the path) and every course is available in the stated period | Prerequisite graph + availability data |
| Explanation quality | "explanation quality" | Faculty or student rating (for example a 1–5 Likert scale) of clarity and correctness, plus an automatic check that every stated factor matches a computed value | Rating forms |
| Agreement with faculty | "agreement with faculty" | Acceptance rate of recommendations; Cohen's κ between system decisions and faculty decisions | Accept/reject feedback records |

(I) K defaults to 5 and is configurable. All metrics are computed by a script or admin page from database records, never entered by hand.

## 6. Timeline observations (S)

The 6-month Gantt chart: O1 runs M1–M2, O2 runs M2–M3, O3 runs M2–M4, O4 runs M4–M5, O5 runs M5–M6 and O6 runs M6.

The table header has **7 columns but labels only M1–M6**; one column between M2 and M3 is unlabelled. This does not affect the build. It is noted only so the document can be corrected.

## 7. Terms needing confirmation

| Term | Issue |
|---|---|
| "Multimodal" [Title] | The synopsis never says which modalities. (I) Likely structured records, syllabus text or PDF, and graph structure. No image, audio or video processing is planned. **Q-14.** |
| "DeepLearn" [Title] | The only deep-learning component is the pretrained sentence-transformer (inference only). No model is trained. |
| "Competencies" | Could be topics, course outcomes (COs) or program outcomes (POs). **Q-02 / Q-09.** |
| "Confidence score" | Conflicts with the brief's "not a probability" rule. **Q-11.** |
| "Improve the system" | Must be backed by a tested mechanism. **Q-13.** |
