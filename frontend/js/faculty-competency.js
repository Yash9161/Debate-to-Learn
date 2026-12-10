// Faculty: per course, the class summary by topic, recording or importing topic-level scores, and one student's detail.
// Sections are tabs; the chosen course is kept in ?course=<id>.
DLE.initShell("faculty").then(async () => {
  const { el, icon, plural } = DLE;
  const page = document.getElementById("page");
  const pct = (x) => (x === null ? "—" : Math.round(x * 100) + "%");

  page.replaceChildren(DLE.skeleton(3));
  const me = await DLE.api("/api/faculty/me");
  if (!me.ok) { page.replaceChildren(DLE.errorState(me.data.error, () => location.reload())); return; }
  const courses = [...new Map(me.data.item.courses.map((c) => [c.course_id, `${c.course_code} – ${c.course_title}`])).entries()];
  if (!courses.length) {
    page.replaceChildren(DLE.emptyState("You are not assigned to any course yet", "An administrator assigns courses on the Faculty page."));
    return;
  }

  const courseSel = el("select", { class: "form-select" }, courses.map(([id, l]) => el("option", { value: id }, l)));
  const wanted = new URLSearchParams(location.search).get("course");
  if (wanted && courses.some(([id]) => String(id) === wanted)) courseSel.value = wanted;
  const head = el("div", { class: "row g-2 mb-3 align-items-end" },
    el("div", { class: "col-md-6" }, DLE.field({ label: "Course", input: courseSel, cls: "mb-0" })));
  const tabsBox = el("div");
  page.replaceChildren(head, tabsBox);

  let current = null;     // class summary payload
  let versionId = null;
  let tabsApi = null, currentTab = "summary";
  let selectedStudent = null;

  async function loadCourse() {
    tabsBox.replaceChildren(DLE.skeleton(5));
    const qs = versionId ? `?version_id=${versionId}` : "";
    const res = await DLE.api(`/api/competency/courses/${courseSel.value}${qs}`);
    if (!res.ok) { tabsBox.replaceChildren(DLE.errorState(res.data.error, loadCourse)); return; }
    current = res.data;
    if (!current.version) {
      tabsBox.replaceChildren(DLE.emptyState("No approved syllabus for this course", `${current.message} Approve a syllabus on the Syllabi page first.`,
        el("a", { class: "btn btn-sm btn-outline-secondary", href: "/faculty/syllabi.html" }, "Go to Syllabi")));
      return;
    }
    tabsApi = DLE.tabs([
      { id: "summary", label: "Class summary", render: renderSummary },
      { id: "record", label: "Record scores", render: renderEntry },
      { id: "student", label: "Student detail", render: renderStudent },
    ], { label: "Competency sections", initial: currentTab, onChange: (id) => { currentTab = id; } });
    tabsBox.replaceChildren(tabsApi.node);
  }

  // ---------------------------------------------------------------- class summary
  function renderSummary(panel) {
    const vSel = el("select", { class: "form-select form-select-sm" },
      current.versions.map((v) => el("option", { value: v.id }, `${v.version_label}${v.is_sample ? " (sample)" : ""} · ${plural(v.evidence_count, "assessment record")}`)));
    vSel.value = String(current.version.id);
    vSel.addEventListener("change", () => { versionId = vSel.value; loadCourse(); });
    const t = el("table", { class: "table table-sm align-middle table-stack" },
      el("thead", {}, el("tr", {}, ["Unit", "Topic", "Met", "Gap", "Insufficient evidence", "Mean mastery"].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, current.topics.map((tp) => el("tr", {},
        el("td", { class: "text-secondary" }, tp.unit_no ? `Unit ${tp.unit_no}` : "—"), el("td", {}, tp.text),
        el("td", {}, String(tp.met)), el("td", { class: tp.gap ? "text-danger fw-semibold" : "" }, String(tp.gap)),
        el("td", { class: "text-secondary" }, String(tp.insufficient)), el("td", {}, pct(tp.mean_mastery))))));
    DLE.labelCells(t);
    panel.append(
      el("h2", { class: "visually-hidden" }, "Class summary"),
      el("div", { class: "row g-2 align-items-end mb-2" },
        el("div", { class: "col-sm-6 col-lg-4" }, DLE.field({ label: "Syllabus version", input: vSel, cls: "mb-0" })),
        el("div", { class: "col-sm-6 col-lg-8 small text-secondary" },
          `${plural(current.students.length, "enrolled student")} · a gap is mastery below ${pct(current.settings.mastery_threshold)}`)),
      current.topics.length ? DLE.scrollRegion(t, "Class summary by topic") : DLE.emptyState("This syllabus version has no topics"));
  }

  // ---------------------------------------------------------------- record one score + import many
  function renderEntry(panel) {
    panel.append(el("h2", { class: "visually-hidden" }, "Record scores"));
    if (!current.students.length) { panel.append(DLE.emptyState("No students are enrolled in this course")); return; }
    const msg = el("div", { "aria-live": "assertive" });
    const student = el("select", { class: "form-select", name: "student_id", required: true },
      current.students.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}${s.is_sample ? " (sample)" : ""}`)));
    const target = el("select", { class: "form-select", name: "target", required: true }, el("option", { value: "" }, "Loading topics…"));
    const name = el("input", { class: "form-control", name: "assessment_name", maxlength: 120, required: true, placeholder: "e.g. Quiz 2" });
    const score = el("input", { class: "form-control", name: "score", type: "number", min: 0, step: "0.5", required: true });
    const max = el("input", { class: "form-control", name: "max_score", type: "number", min: 0.5, step: "0.5", required: true });
    const date = el("input", { class: "form-control", name: "assessed_on", type: "date" });
    const save = el("button", { class: "btn btn-primary", type: "submit" }, "Save score");
    const form = el("form", { novalidate: true },
      el("div", { class: "row g-3" },
        el("div", { class: "col-md-6" }, DLE.field({ label: "Student", input: student, cls: "mb-0" })),
        el("div", { class: "col-md-6" }, DLE.field({ label: "Topic or course outcome", input: target, cls: "mb-0",
          hint: "A course-outcome score is applied to every topic linked to that outcome." })),
        el("div", { class: "col-md-6" }, DLE.field({ label: "Assessment", input: name, cls: "mb-0" })),
        el("div", { class: "col-4 col-md-2" }, DLE.field({ label: "Score", input: score, cls: "mb-0" })),
        el("div", { class: "col-4 col-md-2" }, DLE.field({ label: "Out of", input: max, cls: "mb-0" })),
        el("div", { class: "col-4 col-md-2" }, DLE.field({ label: "Date", input: date, optional: true, cls: "mb-0" })),
        el("div", { class: "col-12" }, msg, save)));
    DLE.api(`/api/syllabus/${current.version.id}`).then((r) => {
      if (!r.ok) { target.replaceChildren(el("option", { value: "" }, "Could not load topics")); return; }
      target.replaceChildren(el("option", { value: "" }, "Choose…"),
        el("optgroup", { label: "Topics" }, r.data.item.topics.map((t) => el("option", { value: `t:${t.id}` }, `${t.unit_no ? "U" + t.unit_no + ": " : ""}${t.text}`))),
        r.data.item.outcomes.length ? el("optgroup", { label: "Course outcomes" }, r.data.item.outcomes.map((o) => el("option", { value: `co:${o.code}` },
          `${o.code}: ${o.description.slice(0, 60)}`))) : "");
    });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      msg.replaceChildren();
      if (!DLE.validateForm(form)) return;
      if (Number(score.value) > Number(max.value)) { DLE.setFieldError(score, "Score cannot be more than the maximum."); score.focus(); return; }
      const [kind, ref] = target.value.split(":");
      const body = { student_id: student.value, assessment_name: name.value, score: score.value, max_score: max.value,
        assessed_on: date.value, version_id: current.version.id };
      if (kind === "t") body.topic_id = ref; else body.outcome_code = ref;
      const res = await DLE.busy(save, () => DLE.api("/api/evidence", { method: "POST", body }));
      if (!res.ok) { DLE.showApiError(form, res, msg); return; }
      DLE.toast(`Saved ${plural(res.data.records, "assessment record")}.`);
      score.value = "";
      selectedStudent = student.value;
      refreshSummaryData();
    });

    // import many
    const file = el("input", { class: "form-control", type: "file", accept: ".csv,.xlsx", required: true });
    const preview = el("button", { class: "btn btn-outline-secondary", type: "button" }, "Check file");
    const commit = el("button", { class: "btn btn-primary", type: "button", disabled: true }, "Import");
    const impMsg = el("div", { class: "mt-2", "aria-live": "polite" });
    async function send(mode) {
      if (!file.files.length) { DLE.setFieldError(file, "Choose a CSV or Excel file first."); file.focus(); return null; }
      DLE.setFieldError(file, null);
      const fd = new FormData();
      fd.append("file", file.files[0]);
      const tok = (await DLE.me()).csrf_token;
      const res = await fetch(`/api/evidence/import?mode=${mode}`, { method: "POST", body: fd, credentials: "same-origin",
        headers: { "X-CSRF-Token": tok, Accept: "application/json" } });
      return { ok: res.ok, data: await res.json() };
    }
    function showErrors(d) {
      const list = (d.errors || []).slice(0, 50).map((x) => el("li", {}, `Line ${x.row}${x.column ? " (" + x.column + ")" : ""}: ${x.message}`));
      impMsg.append(el("ul", { class: "small text-danger mb-0" }, list));
    }
    preview.addEventListener("click", async () => {
      commit.disabled = true;
      const r = await DLE.busy(preview, () => send("preview"));
      if (!r) return;
      if (!r.ok) { DLE.setAlert(impMsg, "danger", r.data.error); return; }
      if (r.data.error_count) { DLE.setAlert(impMsg, "danger", `${plural(r.data.error_count, "problem")}; nothing can be imported yet.`); showErrors(r.data); return; }
      DLE.setAlert(impMsg, "success", `All ${plural(r.data.total_rows, "row")} are valid. Nothing is saved until you click Import.`);
      commit.disabled = false;
    });
    commit.addEventListener("click", async () => {
      const r = await DLE.busy(commit, () => send("commit"));
      if (!r) return;
      if (!r.ok) { DLE.setAlert(impMsg, "danger", r.data.error); showErrors(r.data); return; }
      DLE.setAlert(impMsg, "success", `Imported ${plural(r.data.created, "row")}.`);
      file.value = ""; commit.disabled = true;
      refreshSummaryData();
    });
    file.addEventListener("change", () => { commit.disabled = true; DLE.setAlert(impMsg, null, ""); DLE.setFieldError(file, null); });

    panel.append(
      el("section", { class: "card mb-3", "aria-labelledby": "rec-one" }, el("div", { class: "card-body" },
        el("h3", { class: "h5", id: "rec-one" }, "Record one score"), form)),
      el("section", { class: "card", "aria-labelledby": "rec-many" }, el("div", { class: "card-body" },
        el("h3", { class: "h5", id: "rec-many" }, "Import many scores"),
        el("p", { class: "small text-secondary" }, "CSV or Excel with columns roll_no, course_code, version_label, assessment_name, score, max_score, and topic_id or co_code (assessed_on optional)."),
        el("div", { class: "toolbar small mb-3" },
          el("a", { href: "/api/evidence/template?format=csv" }, "CSV template"),
          el("a", { href: "/api/evidence/template?format=xlsx" }, "Excel template"),
          el("a", { href: `/api/evidence/topics?version_id=${current.version.id}&format=csv` }, "Topic IDs for this syllabus")),
        DLE.field({ label: "File", input: file, cls: "mb-2" }),
        el("div", { class: "toolbar" }, preview, commit), impMsg)));
  }

  async function refreshSummaryData() {
    const qs = versionId ? `?version_id=${versionId}` : "";
    const res = await DLE.api(`/api/competency/courses/${courseSel.value}${qs}`);
    if (res.ok) current = res.data;
    // summary and student panels re-render on next visit
    const keep = currentTab;
    tabsApi = DLE.tabs([
      { id: "summary", label: "Class summary", render: renderSummary },
      { id: "record", label: "Record scores", render: renderEntry },
      { id: "student", label: "Student detail", render: renderStudent },
    ], { label: "Competency sections", initial: keep, onChange: (id) => { currentTab = id; } });
    tabsBox.replaceChildren(tabsApi.node);
  }

  // ---------------------------------------------------------------- one student
  function renderStudent(panel) {
    panel.append(el("h2", { class: "visually-hidden" }, "Student detail"));
    if (!current.students.length) { panel.append(DLE.emptyState("No students are enrolled in this course")); return; }
    const sel = el("select", { class: "form-select" }, current.students.map((s) => el("option", { value: s.id }, `${s.roll_no} – ${s.full_name}`)));
    if (selectedStudent && current.students.some((s) => String(s.id) === String(selectedStudent))) sel.value = String(selectedStudent);
    const view = el("div", { "aria-live": "polite" });
    async function show() {
      selectedStudent = sel.value;
      view.replaceChildren(DLE.skeleton(4));
      const res = await DLE.api(`/api/students/${sel.value}/competency`);
      if (!res.ok) { view.replaceChildren(DLE.errorState(res.data.error, show)); return; }
      DLE.renderCompetency(view, res.data, {
        onDeleteEvidence: async (e) => {
          // confirmed in the view's dialog (DLE.confirmDialog)
          const r = await DLE.api(`/api/evidence/${e.id}`, { method: "DELETE" });
          if (!r.ok) { DLE.toast(r.data.error, "danger"); return; }
          DLE.toast("Assessment record deleted.");
          refreshSummaryData();
        },
      });
    }
    sel.addEventListener("change", show);
    panel.append(el("div", { class: "row mb-3" }, el("div", { class: "col-md-6" }, DLE.field({ label: "Student", input: sel, cls: "mb-0" }))), view);
    show();
  }

  courseSel.addEventListener("change", () => { versionId = null; history.replaceState(null, "", `?course=${courseSel.value}`); loadCourse(); });
  loadCourse();
});
