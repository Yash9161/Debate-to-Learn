DLE.initShell("admin").then(() => {
  const { el, setAlert, sampleBadge, fmt } = DLE;
  const page = document.getElementById("page");

  const FRESH = { verified: "text-bg-success", collected: "text-bg-info", stale: "text-bg-warning", unverified: "text-bg-secondary", sample: "badge-sample" };
  const AVAIL = { running: "text-bg-success", upcoming: "text-bg-info", ended: "text-bg-secondary", unknown: "text-bg-light border", self_paced: "text-bg-success" };
  const badge = (cls, text) => el("span", { class: `badge badge-status ${cls}` }, text);

  // ---------------------------------------------------------------- filters
  const search = el("input", { class: "form-control form-control-sm", type: "search", placeholder: "Search title, ID, institute…", "aria-label": "Search" });
  const status = el("select", { class: "form-select form-select-sm", "aria-label": "Filter" },
    [["", "All courses"], ["unverified", "Not verified"], ["collected", "Collected automatically"], ["stale", "Stale"],
     ["verified", "Verified"], ["sample", "Sample"], ["running", "Running now"], ["upcoming", "Upcoming run"],
     ["self_paced", "Self-paced"], ["unknown", "No run dates"], ["hidden", "Hidden"]]
      .map(([v, l]) => el("option", { value: v }, l)));
  const provider = el("select", { class: "form-select form-select-sm", "aria-label": "Provider" },
    [["", "All providers"], ["NPTEL", "NPTEL"], ["MIT OpenCourseWare", "MIT OpenCourseWare"]].map(([v, l]) => el("option", { value: v }, l)));
  const filterBar = el("div", { class: "d-flex flex-wrap gap-2 mb-3" },
    el("div", { class: "flex-grow-1" }, search), el("div", {}, provider), el("div", {}, status));
  page.append(filterBar);

  function listUrl() {
    const p = new URLSearchParams();
    if (search.value.trim()) p.set("q", search.value.trim());
    if (status.value) p.set("status", status.value);
    if (provider.value) p.set("provider", provider.value);
    p.set("limit", window.matchMedia("(max-width: 575.98px)").matches ? "20" : "50");   // stacked rows are tall on phones
    return "/api/nptel/courses?" + p;
  }

  const table = DLE.crud({
    mount: page, title: "Courses", singular: "NPTEL course",
    get listUrl() { return listUrl(); },
    createUrl: "/api/nptel/courses", itemUrl: (r) => `/api/nptel/courses/${r.id}`, canDelete: true,
    emptyText: "No NPTEL courses match. Add one, or import a CSV/Excel file on the Import page.",
    columns: [
      { label: "Title", render: (r) => el("div", {}, el("div", { class: "fw-medium" }, r.title,
          r.hidden ? el("span", { class: "badge text-bg-dark ms-1", title: "Excluded from matching and recommendations" }, "hidden") : null),
        el("div", { class: "small text-secondary" }, [r.provider, r.external_id, r.institute].filter(Boolean).join(" · ") || "—")) },
      { key: "duration_weeks", label: "Weeks" },
      { key: "module_count", label: "Modules" },
      { label: "Availability", render: (r) => badge(AVAIL[r.availability.status], r.availability.label) },
      { label: "Verification", render: (r) => badge(FRESH[r.freshness.status], r.freshness.label) },
    ],
    fields: [
      { name: "title", label: "Title", required: true, maxlength: 300 },
      { name: "external_id", label: "NPTEL course ID", maxlength: 60, help: "As shown by NPTEL, e.g. noc25-cs01. Used to match re-imports." },
      { name: "discipline", label: "Discipline", maxlength: 100 },
      { name: "institute", label: "Institute", maxlength: 200 },
      { name: "instructor", label: "Instructor(s)", maxlength: 300 },
      { name: "duration_weeks", label: "Duration (weeks)", type: "number", min: 1, max: 52 },
      { name: "level", label: "Level", maxlength: 60 },
      { name: "url", label: "Official URL", type: "url", maxlength: 500, help: "Copy from the NPTEL site. Leave empty if unknown." },
      { name: "prerequisites_text", label: "Prerequisites (as stated by NPTEL)", type: "textarea", maxlength: 2000,
        help: "Stored as text only. Prerequisite links are added separately and never guessed." },
    ],
    actions: [{ label: "Runs & modules", onClick: (row, reload) => openDetail(row.id, reload) },
      { label: "Hide / unhide", onClick: async (row, reload) => {
        const r = await DLE.api(`/api/catalog/courses/${row.id}/hidden`, { method: "POST", body: { hidden: !row.hidden } });
        if (!r.ok) { DLE.toast(r.data.error); return; }
        DLE.toast(r.data.hidden ? "Hidden: left out of the next matching run." : "Shown again from the next matching run.");
        reload();
      } }],
  });

  let timer;
  search.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(table.reload, 250); });
  status.addEventListener("change", table.reload);
  provider.addEventListener("change", table.reload);

  // ---------------------------------------------------------------- detail modal
  async function openDetail(id, reloadList) {
    const m = DLE.modal("NPTEL course", { size: "modal-xl" });
    const body = el("div");
    m.body.append(body);
    m.footer.append(el("button", { class: "btn btn-outline-secondary", type: "button", "data-bs-dismiss": "modal" }, "Close"));
    m.node.addEventListener("hidden.bs.modal", () => { m.node.remove(); reloadList(); });

    async function load() {
      const res = await DLE.api(`/api/nptel/courses/${id}`);
      if (!res.ok) { setAlert(body, "danger", res.data.error); return; }
      render(res.data.item);
    }

    function render(c) {
      const msg = el("div");
      const fail = (r) => { setAlert(msg, "danger", r.data.error); };

      // verification
      const vDate = el("input", { class: "form-control form-control-sm", type: "date", id: "nv-date", max: new Date().toISOString().slice(0, 10) });
      const verify = el("button", { class: "btn btn-sm btn-success", type: "button" }, "Mark verified");
      const unverify = el("button", { class: "btn btn-sm btn-outline-secondary", type: "button" }, "Clear verification");
      verify.addEventListener("click", async () => {
        const r = await DLE.api(`/api/nptel/courses/${id}/verification`, { method: "POST", body: { verified: true, last_verified_date: vDate.value } });
        if (!r.ok) return fail(r);
        DLE.toast("Marked as verified."); render(r.data.item);
      });
      unverify.addEventListener("click", async () => {
        const r = await DLE.api(`/api/nptel/courses/${id}/verification`, { method: "POST", body: { verified: false } });
        if (!r.ok) return fail(r);
        DLE.toast("Verification cleared."); render(r.data.item);
      });
      const verifyBox = c.is_sample
        ? el("div", { class: "alert alert-warning small mb-0" }, "This is fictional sample data and can never be marked verified.")
        : el("div", { class: "d-flex flex-wrap align-items-end gap-2" },
          el("div", {}, el("label", { class: "form-label small mb-1", for: "nv-date" }, "Checked on (default today)"), vDate),
          verify, c.is_verified ? unverify : null);

      // runs
      const runRows = c.runs.length ? c.runs.map((r) => el("tr", {},
        el("td", {}, r.run_period), el("td", {}, fmt(r.start_date)), el("td", {}, fmt(r.end_date)), el("td", {}, fmt(r.exam_date)),
        el("td", { class: "text-end" }, el("button", { class: "btn btn-sm btn-outline-danger", type: "button", onclick: async () => {
          if (!(await DLE.confirmDialog({ title: `Delete run ${r.run_period}?`, danger: true, confirmLabel: "Delete", message: "The run and its dates are removed; availability is recalculated without it." }))) return;
          const res = await DLE.api(`/api/nptel/runs/${r.id}`, { method: "DELETE" });
          if (!res.ok) return fail(res);
          load();
        } }, "Delete"))))
        : [el("tr", { class: "table-empty" }, el("td", { colspan: 5 }, "No runs recorded, so availability is unknown."))];
      const rp = el("input", { class: "form-control form-control-sm", placeholder: "e.g. Jan-2027", maxlength: 40, "aria-label": "Run name" });
      const rs = el("input", { class: "form-control form-control-sm", type: "date", "aria-label": "Start date" });
      const re = el("input", { class: "form-control form-control-sm", type: "date", "aria-label": "End date" });
      const rx = el("input", { class: "form-control form-control-sm", type: "date", "aria-label": "Exam date" });
      const addRun = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Add run");
      addRun.addEventListener("click", async () => {
        const res = await DLE.api(`/api/nptel/courses/${id}/runs`, { method: "POST", body: { run_period: rp.value, start_date: rs.value, end_date: re.value, exam_date: rx.value } });
        if (!res.ok) return fail(res);
        DLE.toast("Run added."); render(res.data.item);
      });

      // modules
      const modRows = c.modules.length ? c.modules.map((mo) => el("tr", {},
        el("td", {}, fmt(mo.week_no)), el("td", {}, mo.title, mo.is_sample ? sampleBadge() : null),
        el("td", { class: "small" }, fmt(mo.topics_text)),
        el("td", { class: "text-end" }, el("button", { class: "btn btn-sm btn-outline-danger", type: "button", onclick: async () => {
          if (!(await DLE.confirmDialog({ title: `Delete module "${mo.title}"?`, danger: true, confirmLabel: "Delete", message: "Matches to this module disappear from the next matching run." }))) return;
          const res = await DLE.api(`/api/nptel/modules/${mo.id}`, { method: "DELETE" });
          if (!res.ok) return fail(res);
          load();
        } }, "Delete"))))
        : [el("tr", { class: "table-empty" }, el("td", { colspan: 4 }, "No modules yet. Modules are what syllabus topics will be matched against."))];
      const mw = el("input", { class: "form-control form-control-sm", type: "number", min: 1, max: 52, "aria-label": "Week" });
      const mt = el("input", { class: "form-control form-control-sm", maxlength: 300, "aria-label": "Module title" });
      const mx = el("input", { class: "form-control form-control-sm", maxlength: 2000, "aria-label": "Module topics" });
      const addMod = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Add module");
      addMod.addEventListener("click", async () => {
        const res = await DLE.api(`/api/nptel/courses/${id}/modules`, { method: "POST", body: { week_no: mw.value, title: mt.value, topics_text: mx.value } });
        if (!res.ok) return fail(res);
        DLE.toast("Module added."); render(res.data.item);
      });

      m.title.textContent = c.title;
      body.replaceChildren(
        el("div", { class: "d-flex flex-wrap align-items-center gap-2 mb-2" },
          c.is_sample ? sampleBadge() : null, badge(FRESH[c.freshness.status], c.freshness.label),
          badge(AVAIL[c.availability.status], c.availability.label),
          c.url ? el("a", { href: c.url, target: "_blank", rel: "noopener noreferrer", class: "small ms-auto" }, "Official page ↗") : null),
        el("p", { class: "small text-secondary" }, [c.external_id && `ID ${c.external_id}`, c.institute, c.instructor,
          c.duration_weeks && `${c.duration_weeks} weeks`, `source: ${c.source}`, `updated ${DLE.when(c.updated_at, { time: false })}`].filter(Boolean).join(" · ")),
        c.prerequisites_text ? el("p", { class: "small" }, el("strong", {}, "Stated prerequisites: "), c.prerequisites_text) : null,
        msg,
        el("h3", { class: "h6 mt-3" }, "Verification"), verifyBox,
        el("h3", { class: "h6 mt-4" }, "Runs (availability)"),
        el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle" },
          el("thead", {}, el("tr", {}, ["Run", "Start", "End", "Exam", ""].map((h) => el("th", {}, h)))), el("tbody", {}, runRows))),
        el("div", { class: "row g-2 align-items-end" },
          el("div", { class: "col-md-3" }, rp), el("div", { class: "col-md-2" }, rs), el("div", { class: "col-md-2" }, re),
          el("div", { class: "col-md-2" }, rx), el("div", { class: "col-md-3" }, addRun)),
        el("div", { class: "form-text" }, "Run, start, end, exam date."),
        el("h3", { class: "h6 mt-4" }, `Modules (${c.modules.length})`),
        el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle" },
          el("thead", {}, el("tr", {}, ["Week", "Title", "Topics", ""].map((h) => el("th", {}, h)))), el("tbody", {}, modRows))),
        el("div", { class: "row g-2 align-items-end" },
          el("div", { class: "col-md-1" }, mw), el("div", { class: "col-md-4" }, mt), el("div", { class: "col-md-5" }, mx),
          el("div", { class: "col-md-2" }, addMod)),
        el("div", { class: "form-text" }, "Week, module title, module topics (comma-separated, as listed by NPTEL)."));
    }

    await load();
    m.show();
  }
});
