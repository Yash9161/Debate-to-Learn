DLE.initShell("faculty").then(async () => {
  const { el, sampleBadge, fmt } = DLE;
  const page = document.getElementById("page");
  const STATUS = {
    draft: ["text-bg-info", "Draft – needs review"],
    extraction_failed: ["text-bg-danger", "Extraction failed"],
    approved: ["text-bg-success", "Approved"],
    rejected: ["text-bg-secondary", "Rejected"],
  };

  page.replaceChildren(DLE.skeleton(3));
  const me = await DLE.api("/api/faculty/me");
  if (!me.ok) { page.replaceChildren(DLE.errorState(me.data.error, () => location.reload())); return; }
  page.replaceChildren();
  const myCourses = [...new Map(me.data.item.courses.map((c) => [c.course_id, `${c.course_code} – ${c.course_title}`])).entries()];

  // ---------------------------------------------------------------- create (form below the list)
  const msg = el("div", { "aria-live": "assertive" });
  const course = el("select", { class: "form-select", name: "course_id", required: true }, myCourses.map(([id, l]) => el("option", { value: id }, l)));
  const label = el("input", { class: "form-control", name: "version_label", maxlength: 60, required: true, placeholder: "e.g. R2025 v1" });
  const regulation = el("input", { class: "form-control", name: "regulation", maxlength: 60 });
  const period = el("select", { class: "form-select", name: "effective_period_id" }, el("option", { value: "" }, "—"));
  DLE.api("/api/periods").then((r) => { for (const p of r.ok ? r.data.items : []) period.append(el("option", { value: p.id }, `${p.code} – ${p.label}`)); });
  const file = el("input", { class: "form-control", type: "file", name: "file", accept: "application/pdf,.pdf" });
  const uploadBtn = el("button", { class: "btn btn-primary", type: "button" }, DLE.icon("file-earmark-pdf"), "Upload PDF and extract");
  const manualBtn = el("button", { class: "btn btn-outline-secondary", type: "button" }, "Create empty draft");
  const form = el("form", { novalidate: true },
    el("div", { class: "row g-3" },
      el("div", { class: "col-md-6" }, DLE.field({ label: "Course", input: course, cls: "mb-0" })),
      el("div", { class: "col-md-6" }, DLE.field({ label: "Version label", input: label, cls: "mb-0" })),
      el("div", { class: "col-md-6" }, DLE.field({ label: "Regulation / scheme", input: regulation, optional: true, cls: "mb-0" })),
      el("div", { class: "col-md-6" }, DLE.field({ label: "Effective from period", input: period, optional: true, cls: "mb-0" })),
      el("div", { class: "col-12" }, DLE.field({ label: "Syllabus PDF", input: file, cls: "mb-0",
        hint: "Text-based PDF (not scanned). It is stored privately and turned into draft topics for you to review. Not needed for an empty draft." }))),
    el("div", { class: "mt-3" }, msg, el("div", { class: "toolbar" }, uploadBtn, manualBtn)));
  const createSection = el("section", { class: "card mt-4", "aria-labelledby": "add-version" }, el("div", { class: "card-body" },
    el("h2", { class: "h5", id: "add-version" }, "Add a syllabus version"),
    myCourses.length ? form : DLE.emptyState("You are not assigned to any course yet", "An administrator assigns courses on the Faculty page.")));

  function details() {
    return { course_id: course.value, version_label: label.value, regulation: regulation.value, effective_period_id: period.value };
  }

  uploadBtn.addEventListener("click", async () => {
    msg.replaceChildren();
    const ok = DLE.validateForm(form);
    if (!file.files.length) { DLE.setFieldError(file, "Choose the syllabus PDF to upload."); if (ok) file.focus(); return; }
    if (!ok) return;
    const fd = new FormData();
    for (const [k, v] of Object.entries(details())) fd.append(k, v);
    fd.append("file", file.files[0]);
    await DLE.busy(uploadBtn, async () => {
      const tok = (await DLE.me()).csrf_token;
      let res, data;
      try {
        res = await fetch("/api/syllabus/upload", { method: "POST", body: fd, credentials: "same-origin",
          headers: { "X-CSRF-Token": tok, Accept: "application/json" } });
        data = await res.json();
      } catch (e) { msg.replaceChildren(DLE.errorState("Upload failed: the server did not respond.")); return; }
      if (!res.ok) { DLE.showApiError(form, { data }, msg); return; }
      window.location.href = `/faculty/syllabus.html?id=${data.id}`;
    }, "Uploading and extracting…");
  });
  manualBtn.addEventListener("click", async () => {
    msg.replaceChildren();
    DLE.setFieldError(file, null);
    if (!DLE.validateForm(form)) return;
    const res = await DLE.busy(manualBtn, () => DLE.api("/api/syllabus/manual", { method: "POST", body: details() }), "Creating…");
    if (!res.ok) { DLE.showApiError(form, res, msg); return; }
    window.location.href = `/faculty/syllabus.html?id=${res.data.id}`;
  });
  file.addEventListener("change", () => DLE.setFieldError(file, null));

  // ---------------------------------------------------------------- list
  const listBody = el("tbody");
  const listTable = el("table", { class: "table table-hover align-middle mb-0 table-stack" },
    el("thead", {}, el("tr", {}, ["Course", "Version", "Status", "Source", "Topics", "Created"].map((h) => el("th", { scope: "col" }, h)),
      el("th", { scope: "col" }, DLE.visuallyHidden("Actions")))),
    listBody);
  page.append(el("section", { class: "card" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Versions for my courses"), DLE.scrollRegion(listTable, "Syllabus versions"))), createSection);

  async function loadList() {
    DLE.skeletonRows(listBody, 7, 3);
    const res = await DLE.api("/api/syllabus?mine=1");
    if (!res.ok) { DLE.tableMessage(listBody, 7, DLE.errorState(res.data.error, loadList)); return; }
    if (!res.data.items.length) {
      DLE.tableMessage(listBody, 7, DLE.emptyState("No syllabus versions yet", "Upload a syllabus PDF or enter one by hand above."));
      return;
    }
    listBody.replaceChildren();
    for (const v of res.data.items) {
      const [cls, text] = STATUS[v.status] || ["text-bg-secondary", v.status];
      listBody.append(el("tr", {},
        el("td", {}, `${v.course_code} – ${v.course_title}`),
        el("td", {}, v.version_label, v.is_sample ? sampleBadge() : null),
        el("td", {}, el("span", { class: `badge badge-status ${cls}` }, text)),
        el("td", {}, v.source === "pdf" ? `PDF (${fmt(v.original_filename)})` : "Entered by hand"),
        el("td", {}, String(v.topic_count)),
        el("td", { class: "small" }, `${DLE.when(v.created_at, { time: false })} · ${fmt(v.created_by_name)}`),
        el("td", { class: "text-end", "data-label": "" }, el("a", { class: "btn btn-sm btn-outline-secondary", href: `/faculty/syllabus.html?id=${v.id}`,
          "aria-label": `${v.can_edit ? "Review" : "View"} ${v.course_code} ${v.version_label}` }, v.can_edit ? "Review" : "View"))));
    }
    DLE.labelCells(listTable);
  }
  loadList();
});
