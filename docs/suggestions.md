# Suggestions (optional, NOT requirements)

These are ideas outside the synopsis. None will be built unless you approve it.

1. **Graph visualization**: vendor vis-network or Cytoscape.js for an interactive KG view. This needs your approval under the stack rule.
2. **Threshold calibration helper**: sweep thresholds over the faculty-labelled set and suggest the one with the best F1. Faculty still confirm it.
3. **Embedding pre-compute command**: a CLI that embeds all approved topics and NPTEL modules once, for faster demos.
4. **Demo reset button** (admin only): reload sample seeds into a separate demo DB file.
5. **Export**: CSV/PDF export of a student's recommendations and explanation for advising meetings.
6. **Data-quality dashboard**: counts of stale NPTEL records, topics without evidence, courses without prerequisite information.
7. **OCR for scanned syllabi** (Tesseract): a large external dependency. Not recommended unless your PDFs are scanned.
8. **Bilingual UI labels**, if your institution needs them.
9. **Ablation report**: recommendation quality with each factor's weight set to 0. Useful for the final project report.
10. **Inter-rater agreement** between two faculty labellers, to state the reliability of the ground truth. *(Done in P13: Cohen's kappa for labels and feedback in the evaluation report.)*
11. **Limit faculty to their own students** (security review, open item 1): today any faculty user can view any student's record, competency and recommendations (A-51); only evidence editing is limited to their own courses. Restricting views to students enrolled in courses the faculty member teaches would follow least privilege, but it is an institutional policy decision.
12. **Production server**: serve with a WSGI server such as waitress behind HTTPS (and set `SESSION_COOKIE_SECURE=1`) if the app is used over a network rather than on one machine.
13. **Dependency audit** with `pip-audit` before any deployment.
14. **Compress responses** (UI redesign, Phase 4): the server sends CSS and JavaScript uncompressed (Bootstrap CSS alone is 227 KB). gzip (for example the `flask-compress` package, or a reverse proxy) would cut the first download by roughly two thirds and recover the 3-9 point Lighthouse performance drop on simple pages caused by the redesign's extra ~75 KB. Not done: it adds a backend dependency.
15. **Refuse to start when the port is taken (Windows)** (found while testing the install guide): a second copy of the app started on an occupied port prints "Running on http://127.0.0.1:5000" and no error, because Windows lets the bind succeed, so the browser keeps reaching the first program. Binding with `SO_EXCLUSIVEADDRUSE` (or checking the port before `app.run`) would make the app stop with a clear message. Not done: it changes server startup.
