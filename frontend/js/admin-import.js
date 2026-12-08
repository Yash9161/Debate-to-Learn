DLE.initShell("admin").then(() => {
  const { el, setAlert } = DLE;
  const page = document.getElementById("page");

  const HELP = {
    courses: "Departments must exist first. course_type: core, elective, lab or other.",
    faculty: "Departments (if given) must exist first. Accounts are created for each row.",
    students: "Department, program and grade scale (by exact name) must exist first. Username defaults to the roll number.",
    enrolments: "Students, courses and periods must exist first. grade: blank = in progress; withdrawn: yes/no.",
  };

  const kind = el("select", { class: "form-select", id: "imp-kind" },
    ["courses", "faculty", "students", "enrolments"].map((k) => el("option", { value: k }, k)));
  const file = el("input", { class: "form-control", type: "file", id: "imp-file", accept: ".csv,text/csv" });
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
      el("div", { class: "col-md-9" }, el("label", { class: "form-label", for: "imp-file" }, "CSV file (UTF-8, first row = column names)"), file)),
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
      setAlert(status, "danger", `${d.total_rows} row(s) checked: ${d.error_count} problem(s). Nothing can be imported until every row is valid.`);
      renderErrors(d.errors, d.errors_truncated);
    } else {
      setAlert(status, "success", `All ${d.total_rows} row(s) are valid. Nothing has been written yet. Click Import to save them.`);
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
    setAlert(status, "success", `Imported ${res.data.created} row(s).`);
    file.value = "";
    if (res.data.temporary_passwords && res.data.temporary_passwords.length) {
      DLE.showSecrets(res.data.temporary_passwords, `Imported ${res.data.created} account(s).`);
    }
  });

  kind.addEventListener("change", showColumns);
  file.addEventListener("change", reset);
  showColumns();
});
