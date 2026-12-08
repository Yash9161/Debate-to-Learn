// Faculty: class summary per course, per-student competency, record and import topic evidence.
DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");
  const pct = (x) => (x === null ? "—" : Math.round(x * 100) + "%");

  const me = await DLE.api("/api/faculty/me");
  if (!me.ok) { setAlert(page, "warning", me.data.error); return; }
  const courses = [...new Map(me.data.item.courses.map((c) => [c.course_id, `${c.course_code} – ${c.course_title}`])).entries()];
  if (!courses.length) { setAlert(page, "info", "You are not assigned to any course yet."); return; }

  const courseSel = el("select", { class: "form-select", id: "cp-course" }, courses.map(([id, l]) => el("option", { value: id }, l)));
  page.append(el("div", { class: "row g-2 mb-3" }, el("div", { class: "col-md-6" },
    el("label", { class: "form-label", for: "cp-course" }, "Course"), courseSel)));

  const summary = el("section", { class: "card mb-3" });
  const entry = el("section", { class: "card mb-3" });
  const detail = el("section", { class: "card mb-3" });
  page.append(summary, entry, detail);

  let current = null;   // course summary payload

  // ---------------------------------------------------------------- class summary
  let versionId = null;
  async function loadSummary() {
    const qs = versionId ? `?version_id=${versionId}` : "";
    const res = await DLE.api(`/api/competency/courses/${courseSel.value}${qs}`);
    if (!res.ok) { summary.replaceChildren(el("div", { class: "card-body" }, DLE.alertBox("danger", res.data.error))); return; }
    current = res.data;
    const body = el("div", { class: "card-body" }, el("h2", { class: "h5" }, "Class summary"));
    if (!current.version) {
      body.append(el("div", { class: "alert alert-info mb-0" }, current.message + " Approve a syllabus first."));
    } else {
      const vSel = el("select", { class: "form-select form-select-sm w-auto d-inline-block", "aria-label": "Syllabus version" },
        current.versions.map((v) => el("option", { value: v.id }, `${v.version_label}${v.is_sample ? " (sample)" : ""} · ${v.evidence_count} evidence record(s)`)));
      vSel.value = String(current.version.id);
      vSel.addEventListener("change", () => { versionId = vSel.value; loadSummary(); });
      body.append(el("div", { class: "small text-secondary mb-2 d-flex flex-wrap align-items-center gap-2" },
        "Syllabus version", vSel,
        `· ${current.students.length} enrolled student(s) · gap = mastery below ${pct(current.settings.mastery_threshold)}`),
        el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
          el("thead", {}, el("tr", {}, ["Unit", "Topic", "Met", "Gap", "Insufficient evidence", "Mean mastery"].map((h) => el("th", {}, h)))),
          el("tbody", {}, current.topics.map((t) => el("tr", {},
            el("td", { class: "small text-secondary" }, t.unit_no ? `U${t.unit_no}` : "—"), el("td", {}, t.text),
            el("td", {}, String(t.met)), el("td", { class: t.gap ? "text-danger fw-semibold" : "" }, String(t.gap)),
            el("td", { class: "text-secondary" }, String(t.insufficient)), el("td", {}, pct(t.mean_mastery))))))));
    }
    summary.replaceChildren(body);
    renderEntry();
    renderStudentPicker();
  }

  // ---------------------------------------------------------------- evidence entry + import
  function renderEntry() {
    const body = el("div", { class: "card-body" }, el("h2", { class: "h5" }, "Record evidence"));
    entry.replaceChildren(body);
    if (!current.version) { body.append(el("p", { class: "text-secondary small mb-0" }, "Available once the course has an approved syllabus.")); return; }
    if (!current.students.length) { body.append(el("p", { class: "text-secondary small mb-0" }, "No students are enrolled in this course.")); return; }
    const msg = el("div");
    const student = el("select", { class: "form-select form-select-sm", id: "ev-student" },
      current.students.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}${s.is_sample ? " (sample)" : ""}`)));
    const target = el("select", { class: "form-select form-select-sm", id: "ev-target" });
    const name = el("input", { class: "form-control form-control-sm", id: "ev-name", maxlength: 120, placeholder: "e.g. Quiz 2" });
    const score = el("input", { class: "form-control form-control-sm", id: "ev-score", type: "number", min: 0, step: "0.5" });
    const max = el("input", { class: "form-control form-control-sm", id: "ev-max", type: "number", min: 0.5, step: "0.5" });
    const date = el("input", { class: "form-control form-control-sm", id: "ev-date", type: "date" });
    const save = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Save");
    body.append(msg, el("div", { class: "row g-2 align-items-end" },
      el("div", { class: "col-md-3" }, el("label", { class: "form-label small", for: "ev-student" }, "Student"), student),
      el("div", { class: "col-md-3" }, el("label", { class: "form-label small", for: "ev-target" }, "Topic or course outcome"), target),
      el("div", { class: "col-md-2" }, el("label", { class: "form-label small", for: "ev-name" }, "Assessment"), name),
      el("div", { class: "col-4 col-md-1" }, el("label", { class: "form-label small", for: "ev-score" }, "Score"), score),
      el("div", { class: "col-4 col-md-1" }, el("label", { class: "form-label small", for: "ev-max" }, "Out of"), max),
      el("div", { class: "col-4 col-md-1" }, el("label", { class: "form-label small", for: "ev-date" }, "Date"), date),
      el("div", { class: "col-md-1" }, save)),
      el("div", { class: "form-text" }, "A course-outcome score is applied to every topic linked to that outcome and shown as \"via COn\"."));

    DLE.api(`/api/syllabus/${current.version.id}`).then((r) => {
      if (!r.ok) return;
      const topicsGroup = el("optgroup", { label: "Topics" }, r.data.item.topics.map((t) => el("option", { value: `t:${t.id}` },
        `${t.unit_no ? "U" + t.unit_no + ": " : ""}${t.text}`)));
      const coGroup = el("optgroup", { label: "Course outcomes" }, r.data.item.outcomes.map((o) => el("option", { value: `co:${o.code}` },
        `${o.code}: ${o.description.slice(0, 60)}`)));
      target.append(topicsGroup);
      if (r.data.item.outcomes.length) target.append(coGroup);
    });

    save.addEventListener("click", async () => {
      const [kind, ref] = target.value.split(":");
      const bodyData = { student_id: student.value, assessment_name: name.value, score: score.value, max_score: max.value,
        assessed_on: date.value, version_id: current.version.id };
      if (kind === "t") bodyData.topic_id = ref; else bodyData.outcome_code = ref;
      const res = await DLE.api("/api/evidence", { method: "POST", body: bodyData });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
      setAlert(msg, null, "");
      DLE.toast(`Saved ${res.data.records} evidence record(s).`);
      score.value = "";
      await loadSummary();
      showStudent(student.value);
    });

    // import
    const file = el("input", { class: "form-control form-control-sm", type: "file", id: "ev-file", accept: ".csv,.xlsx" });
    const preview = el("button", { class: "btn btn-sm btn-outline-primary", type: "button" }, "Preview");
    const commit = el("button", { class: "btn btn-sm btn-primary", type: "button", disabled: true }, "Import");
    const impMsg = el("div", { class: "mt-2" });
    body.append(el("hr"), el("h3", { class: "h6" }, "Import many scores (CSV or Excel)"),
      el("p", { class: "small text-secondary mb-2" },
        "Columns: roll_no, course_code, version_label, assessment_name, score, max_score, and either topic_id or co_code; assessed_on is optional. ",
        el("a", { href: "/api/evidence/template?format=csv" }, "Empty template"), " · ",
        el("a", { href: "/api/evidence/template?format=xlsx" }, "Excel template"), " · ",
        el("a", { href: `/api/evidence/topics?version_id=${current.version.id}&format=csv` }, "Topic IDs for this syllabus")),
      el("div", { class: "d-flex flex-wrap gap-2 align-items-center" }, el("div", { class: "flex-grow-1" }, file), preview, commit), impMsg);

    async function send(mode) {
      if (!file.files.length) { setAlert(impMsg, "warning", "Choose a file first."); return null; }
      const form = new FormData();
      form.append("file", file.files[0]);
      const tok = (await DLE.me()).csrf_token;
      const res = await fetch(`/api/evidence/import?mode=${mode}`, { method: "POST", body: form, credentials: "same-origin",
        headers: { "X-CSRF-Token": tok, Accept: "application/json" } });
      return { ok: res.ok, data: await res.json() };
    }
    function showErrors(d) {
      const list = (d.errors || []).slice(0, 50).map((e) => el("li", {}, `Line ${e.row}${e.column ? " (" + e.column + ")" : ""}: ${e.message}`));
      impMsg.append(el("ul", { class: "small text-danger" }, list));
    }
    preview.addEventListener("click", async () => {
      commit.disabled = true;
      const r = await send("preview");
      if (!r) return;
      if (!r.ok) { setAlert(impMsg, "danger", r.data.error); return; }
      if (r.data.error_count) { setAlert(impMsg, "danger", `${r.data.error_count} problem(s); nothing can be imported yet.`); showErrors(r.data); return; }
      setAlert(impMsg, "success", `All ${r.data.total_rows} row(s) are valid. Nothing written yet; click Import.`);
      commit.disabled = false;
    });
    commit.addEventListener("click", async () => {
      commit.disabled = true;
      const r = await send("commit");
      if (!r) return;
      if (!r.ok) { setAlert(impMsg, "danger", r.data.error); showErrors(r.data); return; }
      setAlert(impMsg, "success", `Imported ${r.data.created} row(s).`);
      file.value = "";
      loadSummary();
    });
    file.addEventListener("change", () => { commit.disabled = true; setAlert(impMsg, null, ""); });
  }

  // ---------------------------------------------------------------- student detail
  function renderStudentPicker() {
    const body = el("div", { class: "card-body" }, el("h2", { class: "h5" }, "Student competency"));
    detail.replaceChildren(body);
    if (!current.students.length) { body.append(el("p", { class: "small text-secondary mb-0" }, "No students enrolled.")); return; }
    const sel = el("select", { class: "form-select form-select-sm mb-3", "aria-label": "Student" },
      current.students.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}`)));
    const view = el("div", { id: "student-view" });
    sel.addEventListener("change", () => showStudent(sel.value));
    body.append(sel, view);
    showStudent(sel.value);
  }

  async function showStudent(id) {
    const view = document.getElementById("student-view");
    if (!view) return;
    const sel = view.previousSibling;
    if (sel && sel.value !== String(id)) sel.value = String(id);
    const res = await DLE.api(`/api/students/${id}/competency`);
    if (!res.ok) { setAlert(view, "danger", res.data.error); return; }
    DLE.renderCompetency(view, res.data, {
      onDeleteEvidence: async (e) => {
        if (!window.confirm(`Delete "${e.assessment_name}" (${e.score}/${e.max_score})?`)) return;
        const r = await DLE.api(`/api/evidence/${e.id}`, { method: "DELETE" });
        if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
        DLE.toast("Evidence deleted.");
        await loadSummary();
        showStudent(id);
      },
    });
  }

  courseSel.addEventListener("change", () => { versionId = null; loadSummary(); });
  loadSummary();
});
