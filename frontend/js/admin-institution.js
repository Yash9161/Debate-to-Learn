DLE.initShell("admin").then(() => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");
  const code = { name: "code", label: "Code", required: true, maxlength: 40, help: "Letters, digits, dot, underscore, hyphen." };

  DLE.crud({
    mount: page, title: "Departments", singular: "department",
    listUrl: "/api/departments", createUrl: "/api/departments", itemUrl: (r) => `/api/departments/${r.id}`, canDelete: true,
    columns: [{ key: "code", label: "Code" }, { key: "name", label: "Name" },
              { key: "program_count", label: "Programs" }, { key: "course_count", label: "Courses" }],
    fields: [code, { name: "name", label: "Name", required: true, maxlength: 200 }],
  });

  DLE.crud({
    mount: page, title: "Programs", singular: "program",
    listUrl: "/api/programs", createUrl: "/api/programs", itemUrl: (r) => `/api/programs/${r.id}`, canDelete: true,
    columns: [{ key: "department_code", label: "Department" }, { key: "code", label: "Code" }, { key: "name", label: "Name" },
              { key: "degree", label: "Degree" }, { key: "duration_semesters", label: "Semesters" }, { key: "student_count", label: "Students" }],
    fields: [{ name: "department_id", label: "Department", type: "select", required: true, options: DLE.options.departments },
             code, { name: "name", label: "Name", required: true, maxlength: 200 },
             { name: "degree", label: "Degree", maxlength: 20, default: "B.E." },
             { name: "duration_semesters", label: "Duration (semesters)", type: "number", min: 1, max: 12, default: 8 }],
  });

  DLE.crud({
    mount: page, title: "Academic periods", singular: "period",
    intro: "An offering window such as an academic-year half. Used for enrolments and teaching assignments.",
    listUrl: "/api/periods", createUrl: "/api/periods", itemUrl: (r) => `/api/periods/${r.id}`, canDelete: true,
    columns: [{ key: "code", label: "Code" }, { key: "label", label: "Label" }, { key: "start_date", label: "Start" }, { key: "end_date", label: "End" }],
    fields: [code, { name: "label", label: "Label", required: true, maxlength: 200 },
             { name: "start_date", label: "Start date", type: "date" }, { name: "end_date", label: "End date", type: "date" }],
  });

  // ---------------------------------------------------------------- grade scales
  const status = el("div");
  const list = el("div");
  const addBtn = el("button", { class: "btn btn-primary btn-sm", type: "button" }, "Add grade scale");
  page.append(el("section", { class: "card shadow-sm mb-4" }, el("div", { class: "card-body" },
    el("div", { class: "d-flex align-items-center mb-2" }, el("h2", { class: "h5 me-auto mb-0" }, "Grade scales"), addBtn),
    el("p", { class: "text-secondary small" },
      "Grade letters and their points. CGPA uses the student's scale. A scale stays 'awaiting confirmation' until you name the official document that defines it; confirmed scales are locked."),
    status, list)));

  function pointsToText(points) {
    return points.map((p) => `${p.grade}, ${p.points}, ${p.counts_as_pass ? "pass" : "fail"}`).join("\n");
  }

  function textToPoints(text) {
    return text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean).map((line) => {
      const [grade, points, pass] = line.split(",").map((s) => (s || "").trim());
      return { grade, points, counts_as_pass: /^(pass|1|yes|true)$/i.test(pass || "") };
    });
  }

  function scaleForm(scale) {
    const m = DLE.modal(scale ? "Edit grades: " + scale.name : "Add grade scale", { size: "modal-lg" });
    const msg = el("div", { "aria-live": "assertive" });
    const name = el("input", { class: "form-control", id: "gs-name", maxlength: 200, required: !scale, value: scale ? scale.name : "" });
    const source = el("input", { class: "form-control", id: "gs-source", maxlength: 300 });
    const points = el("textarea", { class: "form-control font-monospace", id: "gs-points", rows: 9, required: true,
      placeholder: "one per line, e.g.  A, 9, pass" });
    points.value = scale ? pointsToText(scale.points) : "";
    const save = el("button", { class: "btn btn-primary", type: "submit" }, "Save");
    const form = el("form", { novalidate: true }, msg,
      scale ? null : DLE.field({ label: "Name", input: name }),
      scale ? null : DLE.field({ label: "Source document", input: source, optional: true }),
      DLE.field({ label: "Grades", input: points,
        hint: "One per line as  grade, points, pass|fail. Enter your institution's official grades; nothing is pre-filled." }));
    m.body.append(form);
    m.footer.append(el("button", { class: "btn btn-secondary", type: "button", "data-bs-dismiss": "modal" }, "Cancel"), save);
    save.setAttribute("form", form.id || (form.id = DLE.nextId("gs-form")));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      msg.replaceChildren();
      if (!DLE.validateForm(form)) return;
      const res = await DLE.busy(save, () => scale
        ? DLE.api(`/api/grade-scales/${scale.id}/points`, { method: "PUT", body: { points: textToPoints(points.value) } })
        : DLE.api("/api/grade-scales", { method: "POST", body: { name: name.value, source_document: source.value, points: textToPoints(points.value) } }));
      if (!res.ok) { DLE.showApiError(form, res, msg); return; }
      DLE.toast(scale ? "Grades saved." : "Grade scale added.");
      m.hide();
      load();
    });
    m.node.addEventListener("hidden.bs.modal", () => m.node.remove());
    m.show();
  }

  async function confirmScale(scale) {
    const source = window.prompt("Name the official document that defines this scale (e.g. regulation and clause):",
      scale.source_document || "");
    if (source === null) return;
    const res = await DLE.api(`/api/grade-scales/${scale.id}`, { method: "PATCH", body: { status: "confirmed", source_document: source } });
    if (!res.ok) { setAlert(status, "danger", res.data.error); return; }
    load();
  }

  async function load() {
    const res = await DLE.api("/api/grade-scales");
    if (!res.ok) { setAlert(status, "danger", res.data.error); return; }
    setAlert(status, null, "");
    list.replaceChildren();
    if (!res.data.items.length) list.append(DLE.emptyState("No grade scales yet", "Add the institution's official grade scale and its source document."));
    for (const s of res.data.items) {
      const badge = s.status === "confirmed" ? "text-bg-success" : s.status === "retired" ? "text-bg-secondary" : "text-bg-info";
      const actions = el("div", { class: "d-flex flex-wrap gap-1" });
      if (s.status !== "confirmed") {
        actions.append(el("button", { class: "btn btn-sm btn-outline-secondary", type: "button", "aria-label": `Edit grades of ${s.name}`, onclick: () => scaleForm(s) }, "Edit grades"),
          el("button", { class: "btn btn-sm btn-outline-success", type: "button", "aria-label": `Confirm ${s.name}`, onclick: () => confirmScale(s) }, "Confirm"));
      }
      list.append(el("div", { class: "border rounded p-3 mb-2" },
        el("div", { class: "d-flex flex-wrap align-items-center gap-2" },
          el("strong", {}, s.name), s.is_sample ? sampleBadge() : null,
          el("span", { class: `badge badge-status ${badge}` }, s.status.replace(/_/g, " ")),
          el("span", { class: "small text-secondary" }, DLE.plural(s.student_count, "student")), el("div", { class: "ms-sm-auto" }, actions)),
        s.source_document ? el("div", { class: "small text-secondary" }, "Source: " + s.source_document) : null,
        el("div", { class: "small mt-1" }, s.points.map((p) => `${p.grade}=${p.points}${p.counts_as_pass ? "" : " (fail)"}`).join(" · "))));
    }
  }

  addBtn.addEventListener("click", () => scaleForm(null));
  load();
});
