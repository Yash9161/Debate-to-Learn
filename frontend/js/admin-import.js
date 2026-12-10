DLE.initShell("admin").then(() => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");

  const HELP = {
    courses: "Departments must exist first. course_type: core, elective, lab or other.",
    faculty: "Departments (if given) must exist first. Accounts are created for each row.",
    students: "Department, program and grade scale (by exact name) must exist first. Username defaults to the roll number.",
    enrolments: "Students, courses and periods must exist first. grade: blank = in progress; withdrawn: yes/no.",
    nptel_courses: "Matched by nptel_course_id: new IDs are created, existing ones are updated (never duplicated). " +
      "Optional run_period with start/end/exam dates adds or updates that run. verified: yes needs last_verified_date. " +
      "Only enter values copied from the official NPTEL listing.",
    nptel_modules: "The NPTEL course must exist first (import nptel_courses before modules). " +
      "Matched by course + week_no + module_title; module_topics are updated when they change.",
    topic_evidence: "Topic-level assessment scores for approved syllabi. Give topic_id (see the topic reference sheet on the " +
      "faculty Competency page) or co_code to apply a score to every topic linked to that outcome. Students must be enrolled.",
  };

  const kind = el("select", { class: "form-select", id: "imp-kind" },
    [["courses", "Courses"], ["faculty", "Faculty"], ["students", "Students"], ["enrolments", "Enrolments & grades"],
     ["nptel_courses", "NPTEL courses (+ runs)"], ["nptel_modules", "NPTEL modules"], ["topic_evidence", "Topic evidence (scores)"]].map(([k, l]) => el("option", { value: k }, l)));
  const file = el("input", { class: "form-control", type: "file", id: "imp-file",
    accept: ".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
  const templates = el("div", { class: "small mt-1" });
  const gen = el("input", { class: "form-check-input", type: "checkbox", id: "imp-gen" });
  const genWrap = el("div", { class: "form-check" }, gen, el("label", { class: "form-check-label", for: "imp-gen" },
    "Generate a temporary password for each new account (shown once after import)"));
  const columns = el("div", { class: "small text-secondary" });
  const preview = el("button", { class: "btn btn-outline-primary", type: "button" }, "Preview");
  const commit = el("button", { class: "btn btn-primary", type: "button", disabled: true }, "Import");
  const status = el("div", { class: "mt-3" });
  const errors = el("div");

  page.append(el("section", { class: "card shadow-sm" }, el("div", { class: "card-body" },
    el("div", { class: "row g-3" },
      el("div", { class: "col-md-3" }, el("label", { class: "form-label", for: "imp-kind" }, "What to import"), kind),
      el("div", { class: "col-md-9" }, el("label", { class: "form-label", for: "imp-file" }, "CSV (UTF-8) or Excel .xlsx – first row = column names, first sheet only"), file, templates)),
    el("div", { class: "mt-2" }, columns), el("div", { class: "mt-2" }, genWrap),
    el("div", { class: "mt-3 d-flex gap-2" }, preview, commit), status, errors)));

  async function showColumns() {
    const res = await DLE.api(`/api/admin/import/${kind.value}/columns`);
    columns.replaceChildren();
    if (res.ok) {
      columns.append(el("div", {}, el("strong", {}, "Required: "), res.data.required.join(", ")),
        el("div", {}, el("strong", {}, "Optional: "), res.data.optional.join(", ") || "none"),
        el("div", {}, HELP[kind.value]));
    }
    templates.replaceChildren("Empty template: ",
      el("a", { href: `/api/admin/import/${kind.value}/template?format=csv` }, "CSV"), " · ",
      el("a", { href: `/api/admin/import/${kind.value}/template?format=xlsx` }, "Excel"));
    genWrap.hidden = !["faculty", "students"].includes(kind.value);
    reset();
  }

  function reset() {
    commit.disabled = true;
    setAlert(status, null, "");
    errors.replaceChildren();
  }

  function renderErrors(list, truncated) {
    errors.replaceChildren();
    if (!list || !list.length) return;
    errors.append(el("div", { class: "table-responsive" }, el("table", { class: "table table-sm table-striped" },
      el("thead", {}, el("tr", {}, el("th", {}, "Line"), el("th", {}, "Column"), el("th", {}, "Problem"))),
      el("tbody", {}, list.map((e) => el("tr", {}, el("td", {}, String(e.row)), el("td", {}, e.column || "—"), el("td", {}, e.message)))))));
    if (truncated) errors.append(el("p", { class: "small text-secondary" }, "Only the first 200 problems are shown."));
  }

  async function send(mode) {
    if (!file.files.length) { setAlert(status, "warning", "Choose a CSV file first."); return null; }
    const form = new FormData();
    form.append("file", file.files[0]);
    if (gen.checked) form.append("generate_passwords", "1");
    const me = await DLE.me();
    let res;
    try {
      res = await fetch(`/api/admin/import/${kind.value}?mode=${mode}`, {
        method: "POST", body: form, credentials: "same-origin", headers: { "X-CSRF-Token": me.csrf_token, Accept: "application/json" } });
    } catch (e) {
      setAlert(status, "danger", "Cannot reach the server."); return null;
    }
    const data = await res.json().catch(() => ({ error: "Unexpected response (HTTP " + res.status + ")." }));
    return { ok: res.ok, data };
  }

  preview.addEventListener("click", async () => {
    reset();
    const res = await send("preview");
    if (!res) return;
    if (!res.ok) { setAlert(status, "danger", res.data.error); return; }
    const d = res.data;
    if (d.error_count) {
      setAlert(status, "danger", `${DLE.plural(d.total_rows, "row")} checked: ${DLE.plural(d.error_count, "problem")}. Nothing can be imported until every row is valid.`);
      renderErrors(d.errors, d.errors_truncated);
    } else {
      const c = d.counts || {};
      const detail = (c.updated || c.unchanged) ? ` (${c.created} new, ${c.updated} to update, ${c.unchanged} unchanged)` : "";
      setAlert(status, "success", `${d.total_rows === 1 ? "The row is" : "All " + d.total_rows + " rows are"} valid${detail}. Nothing has been written yet. Click Import to save them.`);
      commit.disabled = false;
    }
  });

  commit.addEventListener("click", async () => {
    commit.disabled = true;
    const res = await send("commit");
    if (!res) return;
    if (!res.ok) {
      setAlert(status, "danger", res.data.error);
      renderErrors(res.data.errors, res.data.errors_truncated);
      return;
    }
    const r = res.data;
    setAlert(status, "success", (r.updated || r.unchanged)
      ? `Imported: ${r.created} created, ${r.updated} updated, ${r.unchanged} unchanged.` : `Imported ${DLE.plural(r.created, "row")}.`);
    file.value = "";
    if (res.data.temporary_passwords && res.data.temporary_passwords.length) {
      DLE.showSecrets(res.data.temporary_passwords, `Imported ${DLE.plural(res.data.created, "account")}.`);
    }
  });

  kind.addEventListener("change", showColumns);
  file.addEventListener("change", reset);
  showColumns();
});
