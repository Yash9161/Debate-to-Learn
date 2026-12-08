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
10. **Inter-rater agreement** between two faculty labellers, to state the reliability of the ground truth.
