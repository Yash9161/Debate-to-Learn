# Demo data files

Used by `database/demo/build_demo_db.py` to build the demo database. See `docs/DEMO_GUIDE.md`.

| File | What it is | Real or synthetic |
|---|---|---|
| `catalogue_snapshot.json` | NPTEL (Computer Science and Engineering) and MIT OpenCourseWare (6-, EECS) courses with weekly outlines and run dates, read by the app's own collector (`build_catalogue_snapshot.py`). Each record keeps its source URL and the time it was read; none is verified by a person. | Real (public, CC BY-NC-SA) |
| `vtu_cse_2022_semesters_3_to_6.csv` | VTU 2022-scheme B.E. CSE courses of semesters 3 to 6 with credits (the courses every student takes; electives and non-credit courses left out). Source: the VTU 2022 CSE scheme of teaching, as published by MITE: https://mite.ac.in/wp-content/uploads/2025/01/VTU_22_cse_Scheme.pdf | Real |
| `import_past_courses.csv` | The file above in the app's course-import format. Written by each build; you can import it by hand on Admin > CSV and Excel import. | Real |
| `import_past_grades.csv` | One row per student and course (and a second attempt where a failed course was cleared later). Written by each build. | Synthetic, from a fixed random seed |
| `syllabi/*.pdf` | A syllabus PDF per subject, laid out as "Module N: title" with bulleted topics, made from the subject's NPTEL weekly outline, plus one PDF with no text layer. Use them to demonstrate Upload syllabus. | Made from real outlines |
