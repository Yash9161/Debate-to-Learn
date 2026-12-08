DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge, fmt } = DLE;
  const page = document.getElementById("page");
  const STATUS = {
    draft: ["text-bg-info", "Draft – needs review"],
    extraction_failed: ["text-bg-danger", "Extraction failed"],
    approved: ["text-bg-success", "Approved"],
    rejected: ["text-bg-secondary", "Rejected"],
  };

  const me = await DLE.api("/api/faculty/me");
  if (!me.ok) { setAlert(page, "warning", me.data.error); return; }
  const myCourses = [...new Map(me.data.item.courses.map((c) => [c.course_id, `${c.course_code} – ${c.course_title}`])).entries()];

  // ---------------------------------------------------------------- create
  const msg = el("div");
  const course = el("select", { class: "form-select", id: "sy-course" });
  for (const [id, label] of myCourses) course.append(el("option", { value: id }, label));
  const label = el("input", { class: "form-control", id: "sy-label", maxlength: 60, placeholder: "e.g. R2025 v1" });
  const regulation = el("input", { class: "form-control", id: "sy-reg", maxlength: 60, placeholder: "optional" });
  const period = el("select", { class: "form-select", id: "sy-period" }, el("option", { value: "" }, "—"));
  const periods = await DLE.api("/api/periods");
  for (const p of periods.ok ? periods.data.items : []) period.append(el("option", { value: p.id }, `${p.code} – ${p.label}`));
  const file = el("input", { class: "form-control", type: "file", id: "sy-file", accept: "application/pdf,.pdf" });
  const uploadBtn = el("button", { class: "btn btn-primary", type: "button" }, "Upload PDF and extract");
  const manualBtn = el("button", { class: "btn btn-outline-primary", type: "button" }, "Create empty draft (enter by hand)");

  page.append(el("section", { class: "card mb-4" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Add a syllabus version"),
    myCourses.length ? null : el("div", { class: "alert alert-info" }, "You are not assigned to any course yet. An admin assigns courses on the Faculty page."),
    msg,
    el("div", { class: "row g-3" },
      el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "sy-course" }, "Course *"), course),
      el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "sy-label" }, "Version label *"), label),
      el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "sy-reg" }, "Regulation / scheme"), regulation),
      el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "sy-period" }, "Effective from period"), period),
      el("div", { class: "col-12" }, el("label", { class: "form-label", for: "sy-file" }, "Syllabus PDF (text-based, not scanned)"), file,
        el("div", { class: "form-text" }, "The PDF is checked, stored privately, and its text is turned into draft topics for you to review."))),
    el("div", { class: "d-flex flex-wrap gap-2 mt-3" }, uploadBtn, manualBtn))));

  function details() {
    return { course_id: course.value, version_label: label.value, regulation: regulation.value, effective_period_id: period.value };
  }

  async function busy(btn, text, fn) {
    const old = btn.textContent;
    btn.disabled = true; btn.textContent = text;
    try { await fn(); } finally { btn.disabled = false; btn.textContent = old; }
  }

  uploadBtn.addEventListener("click", () => busy(uploadBtn, "Uploading…", async () => {
    setAlert(msg, null, "");
    if (!file.files.length) { setAlert(msg, "warning", "Choose a PDF file."); return; }
    const form = new FormData();
    for (const [k, v] of Object.entries(details())) form.append(k, v);
    form.append("file", file.files[0]);
    const tok = (await DLE.me()).csrf_token;
    let res, data;
    try {
      res = await fetch("/api/syllabus/upload", { method: "POST", body: form, credentials: "same-origin",
        headers: { "X-CSRF-Token": tok, Accept: "application/json" } });
      data = await res.json();
    } catch (e) { setAlert(msg, "danger", "Upload failed: the server did not respond."); return; }
    if (!res.ok) { setAlert(msg, "danger", data.error || "Upload failed."); return; }
    window.location.href = `/faculty/syllabus.html?id=${data.id}`;
  }));

  manualBtn.addEventListener("click", () => busy(manualBtn, "Creating…", async () => {
    const res = await DLE.api("/api/syllabus/manual", { method: "POST", body: details() });
    if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
    window.location.href = `/faculty/syllabus.html?id=${res.data.id}`;
  }));

  // ---------------------------------------------------------------- list
  const listBody = el("tbody");
  page.append(el("section", { class: "card" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Versions for my courses"),
    el("div", { class: "table-responsive" }, el("table", { class: "table table-hover align-middle mb-0" },
      el("thead", {}, el("tr", {}, ["Course", "Version", "Status", "Source", "Topics", "Created", ""].map((h) => el("th", {}, h)))),
      listBody)))));

  const res = await DLE.api("/api/syllabus?mine=1");
  if (!res.ok) { listBody.append(el("tr", {}, el("td", { colspan: 7 }, res.data.error))); return; }
  if (!res.data.items.length) listBody.append(el("tr", { class: "table-empty" }, el("td", { colspan: 7 }, "No syllabus versions yet.")));
  for (const v of res.data.items) {
    const [cls, text] = STATUS[v.status] || ["text-bg-secondary", v.status];
    listBody.append(el("tr", {},
      el("td", {}, `${v.course_code} – ${v.course_title}`),
      el("td", {}, v.version_label, v.is_sample ? sampleBadge() : null),
      el("td", {}, el("span", { class: `badge badge-status ${cls}` }, text)),
      el("td", {}, v.source === "pdf" ? `PDF (${fmt(v.original_filename)})` : "Entered by hand"),
      el("td", {}, String(v.topic_count)),
      el("td", { class: "small" }, `${(v.created_at || "").slice(0, 10)} · ${fmt(v.created_by_name)}`),
      el("td", { class: "text-end" }, el("a", { class: "btn btn-sm btn-outline-secondary", href: `/faculty/syllabus.html?id=${v.id}` },
        v.can_edit ? "Review" : "View"))));
  }
});
