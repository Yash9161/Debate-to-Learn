DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge } = DLE;
  const page = document.getElementById("page");

  // option sources
  const [courses, topics, nptel] = await Promise.all([
    DLE.api("/api/courses"), DLE.api("/api/topics/approved"), DLE.api("/api/nptel/courses")]);
  const OPTIONS = {
    course: (courses.ok ? courses.data.items : []).map((c) => [c.id, `${c.code} – ${c.title}`]),
    topic: (topics.ok ? topics.data.items : []).map((t) => [t.id, `${t.course_code} ${t.version_label}: ${t.text}`]),
    nptel_course: (nptel.ok ? nptel.data.items : []).map((n) => [n.id, `${n.title}${n.external_id ? " [" + n.external_id + "]" : ""}`]),
  };
  const TYPE_LABEL = { course: "Institutional course", topic: "Syllabus topic (approved)", nptel_course: "NPTEL course" };

  function picker(prefix, defType) {
    const type = el("select", { class: "form-select form-select-sm", id: `${prefix}-type`, "aria-label": `${prefix} type` },
      Object.entries(TYPE_LABEL).map(([v, l]) => el("option", { value: v }, l)));
    const item = el("select", { class: "form-select form-select-sm", id: `${prefix}-item`, "aria-label": `${prefix} item` });
    const fill = () => item.replaceChildren(...OPTIONS[type.value].map(([v, l]) => el("option", { value: v }, l)));
    type.value = defType; fill();
    type.addEventListener("change", fill);
    return { type, item };
  }

  const msg = el("div");
  const src = picker("src", "course");
  const dst = picker("dst", "nptel_course");
  const note = el("input", { class: "form-control form-control-sm", maxlength: 500, placeholder: "Source, e.g. NPTEL course page", "aria-label": "Note" });
  const add = el("button", { class: "btn btn-sm btn-primary", type: "button" }, "Add prerequisite");
  page.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" },
    el("h2", { class: "h5" }, "Add a prerequisite"),
    el("p", { class: "small text-secondary" }, "Read as: the first item is required before the second."),
    msg,
    el("div", { class: "row g-2 align-items-end" },
      el("div", { class: "col-md-5" }, el("div", { class: "small fw-semibold mb-1" }, "Prerequisite"), src.type, el("div", { class: "mt-1" }, src.item)),
      el("div", { class: "col-md-5" }, el("div", { class: "small fw-semibold mb-1" }, "Is required before"), dst.type, el("div", { class: "mt-1" }, dst.item)),
      el("div", { class: "col-md-2" }, add)),
    el("div", { class: "mt-2" }, note))));

  const reportBox = el("div");
  const tbody = el("tbody");
  page.append(el("section", { class: "card mb-3" }, el("div", { class: "card-body" }, el("h2", { class: "h5" }, "Graph check"), reportBox)),
    el("section", { class: "card" }, el("div", { class: "card-body" }, el("h2", { class: "h5" }, "All prerequisites"),
      el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle mb-0" },
        el("thead", {}, el("tr", {}, ["Prerequisite", "Required before", "Status", "Added by", ""].map((h) => el("th", {}, h)))), tbody)))));

  async function load() {
    const r = await DLE.api("/api/prerequisites");
    if (!r.ok) { setAlert(reportBox, "danger", r.data.error); return; }
    const rep = r.data.report;
    reportBox.replaceChildren(
      el("p", { class: "small mb-2" }, `${rep.edges} link(s) · ${rep.unverified_edges} unverified (from seed/import).`),
      rep.cycles.length ? el("div", { class: "alert alert-danger small" }, el("strong", {}, "Cycles found (fix these): "),
        el("ul", { class: "mb-0" }, rep.cycles.map((c) => el("li", {}, c.join(" → ") + " → " + c[0]))))
        : el("div", { class: "alert alert-success small py-2" }, "No cycles."),
      el("details", {}, el("summary", { class: "small" }, `NPTEL courses without prerequisite data (${rep.nptel_without_prerequisite_data.length})`),
        el("ul", { class: "small mt-2" }, rep.nptel_without_prerequisite_data.map((n) => el("li", {}, n.title,
          n.is_sample ? sampleBadge() : null, n.stated_prerequisites ? el("span", { class: "text-secondary" }, ` — NPTEL states: "${n.stated_prerequisites}"`) : null)))),
      el("p", { class: "small text-secondary mt-2 mb-0" }, rep.note));
    tbody.replaceChildren(...(r.data.items.length ? r.data.items.map((e) => {
      const del = el("button", { class: "btn btn-sm btn-outline-danger", type: "button" }, "Remove");
      del.addEventListener("click", async () => {
        if (!(await DLE.confirmDialog({ title: "Remove this prerequisite?", danger: true, confirmLabel: "Remove", message: "Learning paths built after this no longer use the link." }))) return;
        const d = await DLE.api(`/api/prerequisites/${e.id}`, { method: "DELETE" });
        if (!d.ok) { DLE.toast(d.data.error, "danger"); return; }
        DLE.toast("Removed."); load();
      });
      return el("tr", {}, el("td", {}, e.src_label, e.is_sample ? sampleBadge() : null), el("td", {}, e.dst_label),
        el("td", {}, e.verified ? "verified" : el("span", { class: "text-warning-emphasis" }, "unverified")),
        el("td", { class: "small" }, e.created_by_name || e.source), el("td", { class: "text-end" }, del));
    }) : [el("tr", { class: "table-empty" }, el("td", { colspan: 5 }, "No prerequisites recorded."))]));
  }

  add.addEventListener("click", async () => {
    const r = await DLE.api("/api/prerequisites", { method: "POST", body: {
      src_type: src.type.value, src_id: src.item.value, dst_type: dst.type.value, dst_id: dst.item.value, note: note.value } });
    if (!r.ok) { setAlert(msg, "danger", r.data.error); return; }
    setAlert(msg, null, ""); note.value = "";
    DLE.toast("Prerequisite added."); load();
  });
  load();
});
