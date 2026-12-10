// Faculty: prerequisite links between institutional courses, approved topics and NPTEL courses, with the graph check.
// NPTEL courses are chosen with a search box (the catalogue has thousands of courses); nothing is downloaded up front.
DLE.initShell("faculty").then(async () => {
  const { el, sampleBadge, plural } = DLE;
  const page = document.getElementById("page");
  page.replaceChildren(DLE.skeleton(3));
  const [courses, topics] = await Promise.all([DLE.api("/api/courses"), DLE.api("/api/topics/approved")]);
  page.replaceChildren();
  const OPTIONS = {
    course: (courses.ok ? courses.data.items : []).map((c) => [c.id, `${c.code} – ${c.title}`]),
    topic: (topics.ok ? topics.data.items : []).map((t) => [t.id, `${t.course_code} ${t.version_label}: ${t.text}`]),
  };
  const TYPE_LABEL = { course: "Institutional course", topic: "Syllabus topic (approved)", nptel_course: "NPTEL course" };

  // one end of a link: a type select plus either a select (courses, topics) or the course search (NPTEL)
  function endPicker(title, defType) {
    const type = el("select", { class: "form-select" }, Object.entries(TYPE_LABEL).map(([v, l]) => el("option", { value: v }, l)));
    const item = el("select", { class: "form-select", required: true });
    const search = DLE.coursePicker({ label: "NPTEL course", hint: "Type at least 2 letters to search." });
    const itemBox = el("div");
    function fill() {
      if (type.value === "nptel_course") { itemBox.replaceChildren(search.node); return; }
      item.replaceChildren(...OPTIONS[type.value].map(([v, l]) => el("option", { value: v }, l)));
      itemBox.replaceChildren(DLE.field({ label: type.value === "course" ? "Course" : "Topic", input: item, cls: "mb-0" }));
    }
    type.value = defType; fill();
    type.addEventListener("change", fill);
    const node = el("fieldset", { class: "col-md-6" }, el("legend", { class: "h6 mb-2" }, title),
      DLE.field({ label: "Type", input: type, cls: "mb-2" }), itemBox);
    return {
      node,
      value() {
        if (type.value !== "nptel_course") return item.value ? { type: type.value, id: item.value } : null;
        const c = search.value();
        if (!c) { DLE.setFieldError(search.input, "Choose a course from the search results."); search.input.focus(); return null; }
        return { type: "nptel_course", id: c.id };
      },
    };
  }

  // ---------------------------------------------------------------- list and graph check
  const reportBox = el("div");
  const tbody = el("tbody");
  const table = el("table", { class: "table table-sm align-middle mb-0 table-stack" },
    el("thead", {}, el("tr", {}, ["Prerequisite", "Required before", "Status", "Added by"].map((h) => el("th", { scope: "col" }, h)),
      el("th", { scope: "col" }, DLE.visuallyHidden("Actions")))), tbody);
  page.append(
    el("section", { class: "card mb-3", "aria-labelledby": "pq-all" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "pq-all" }, "All prerequisites"), DLE.scrollRegion(table, "All prerequisites"))),
    el("section", { class: "card mb-3", "aria-labelledby": "pq-check" }, el("div", { class: "card-body" },
      el("h2", { class: "h5", id: "pq-check" }, "Graph check"), reportBox)));

  async function load() {
    DLE.skeletonRows(tbody, 5, 3);
    reportBox.replaceChildren(DLE.skeleton(2));
    const r = await DLE.api("/api/prerequisites");
    if (!r.ok) { DLE.tableMessage(tbody, 5, DLE.errorState(r.data.error, load)); reportBox.replaceChildren(); return; }
    const rep = r.data.report;
    const missing = rep.nptel_without_prerequisite_data;
    const SHOW = 50;
    reportBox.replaceChildren(
      el("p", { class: "small mb-2" }, `${plural(rep.edges, "link")} · ${rep.unverified_edges} unverified (from seed or import).`),
      rep.cycles.length ? el("div", { class: "alert alert-danger small" }, el("strong", {}, "Cycles found (fix these): "),
        el("ul", { class: "mb-0" }, rep.cycles.map((c) => el("li", {}, c.join(" → ") + " → " + c[0]))))
        : el("div", { class: "alert alert-success small py-2" }, "No cycles."),
      el("details", {}, el("summary", { class: "small" }, `NPTEL courses without prerequisite data (${missing.length})`),
        el("ul", { class: "small mt-2" }, missing.slice(0, SHOW).map((n) => el("li", {}, n.title,
          n.is_sample ? sampleBadge() : null, n.stated_prerequisites ? el("span", { class: "text-secondary" }, ` — NPTEL states: "${n.stated_prerequisites}"`) : null))),
        missing.length > SHOW ? el("p", { class: "small text-secondary" }, `Showing the first ${SHOW} of ${missing.length}.`) : null),
      el("p", { class: "small text-secondary mt-2 mb-0" }, rep.note));
    if (!r.data.items.length) { DLE.tableMessage(tbody, 5, DLE.emptyState("No prerequisites recorded", "Add the first link below.")); return; }
    tbody.replaceChildren(...r.data.items.map((e) => {
      const del = el("button", { class: "btn btn-sm btn-outline-danger", type: "button", "aria-label": `Remove ${e.src_label} before ${e.dst_label}` }, "Remove");
      del.addEventListener("click", async () => {
        if (!(await DLE.confirmDialog({ title: "Remove this prerequisite?", danger: true, confirmLabel: "Remove", message: "Learning paths built after this no longer use the link." }))) return;
        const d = await DLE.api(`/api/prerequisites/${e.id}`, { method: "DELETE" });
        if (!d.ok) { DLE.toast(d.data.error, "danger"); return; }
        DLE.toast("Prerequisite removed."); load();
      });
      return el("tr", {}, el("td", {}, e.src_label, e.is_sample ? sampleBadge() : null), el("td", {}, e.dst_label),
        el("td", {}, e.verified ? el("span", { class: "badge badge-status text-bg-success" }, "verified") : el("span", { class: "badge badge-status text-bg-warning" }, "unverified")),
        el("td", { class: "small" }, e.created_by_name || e.source), el("td", { class: "text-end", "data-label": "" }, del));
    }));
    DLE.labelCells(table);
  }

  // ---------------------------------------------------------------- add a link
  const src = endPicker("Prerequisite", "course");
  const dst = endPicker("Is required before", "nptel_course");
  const note = el("input", { class: "form-control", maxlength: 500, placeholder: "e.g. NPTEL course page" });
  const msg = el("div", { "aria-live": "assertive" });
  const add = el("button", { class: "btn btn-primary", type: "submit" }, DLE.icon("plus-lg"), "Add prerequisite");
  const form = el("form", { novalidate: true },
    el("p", { class: "small text-secondary" }, "Read as: the first item is required before the second. Links that would create a cycle are refused."),
    el("div", { class: "row g-3" }, src.node, dst.node,
      el("div", { class: "col-12" }, DLE.field({ label: "Source of this information", input: note, optional: true, cls: "mb-0" })),
      el("div", { class: "col-12" }, msg, add)));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    msg.replaceChildren();
    const a = src.value(), b = dst.value();
    if (!a || !b) return;
    const r = await DLE.busy(add, () => DLE.api("/api/prerequisites", { method: "POST", body: {
      src_type: a.type, src_id: a.id, dst_type: b.type, dst_id: b.id, note: note.value } }));
    if (!r.ok) { msg.replaceChildren(DLE.errorState(r.data.error)); return; }
    note.value = "";
    DLE.toast("Prerequisite added."); load();
  });
  page.append(el("section", { class: "card", "aria-labelledby": "pq-add" }, el("div", { class: "card-body" },
    el("h2", { class: "h5", id: "pq-add" }, "Add a prerequisite"), form)));
  load();
});
