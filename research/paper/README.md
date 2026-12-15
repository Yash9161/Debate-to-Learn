# Paper results

`run_benchmarks.py` recomputes every number in Section VII of the IEEE paper
("DeepLearnEdu: Explainable, Faculty-in-the-Loop Multimodal Recommendation of MOOC Courses for Topic-Level
Competency Gaps"). It only reads the database.

```
pip install -r requirements.txt -r requirements-research.txt
python database/demo/build_demo_db.py build          # builds database/demo/deeplearnedu-demo.db
python research/paper/run_benchmarks.py              # writes research/paper/results.json
```

`results.json` in this folder is the output used in the paper (demo database built on 2026-12-15 from the
catalogue snapshot in `database/demo/data/`, all-MiniLM-L6-v2, 4-core CPU, fixed bootstrap seed 42).

What is real and what is synthetic: the NPTEL / MIT OpenCourseWare catalogue and the VTU courses are real;
people, marks, decisions and the alignment labels in the demo database are generated (see `docs/DEMO_GUIDE.md`).
Benchmarks A and B use only the real catalogue. Section C (factor influence) and the band check use synthetic data
and describe system behaviour, not real-world accuracy.
