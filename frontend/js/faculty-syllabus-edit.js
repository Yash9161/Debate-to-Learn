// Syllabus review/edit page: /faculty/syllabus.html?id=<version id>
DLE.initShell("faculty").then(async () => {
  const { el, setAlert, sampleBadge, fmt } = DLE;
  const page = document.getElementById("page");
  const id = new URLSearchParams(window.location.search).get("id");
  if (!/^\d+$/.test(id || "")) { setAlert(page, "warning", "No syllabus version selected."); return; }

  let v = null;
  let dirty = false;
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  async function load() {
    const res = await DLE.api(`/api/syllabus/${id}`);
    if (!res.ok) { setAlert(page, "danger", res.data.error); return; }
    v = res.data.item;
    dirty = false;
    render();
  }

  // ---------------------------------------------------------------- header
  function header() {
    const statusBadge = {
      draft: ["text-bg-info", "Draft – needs review"], extraction_failed: ["text-bg-danger", "Extraction failed"],
      approved: ["text-bg-success", "Approved"], rejected: ["text-bg-secondary", "Rejected"],
    }[v.status] || ["text-bg-secondary", v.status];
    const meta = [
      v.source === "pdf" ? `From PDF: ${fmt(v.original_filename)} (${v.page_count == null ? "page count unknown" : DLE.plural(v.page_count, "page")})` : "Entered by hand",
      `Created ${DLE.when(v.created_at, { time: false })} by ${fmt(v.created_by_name)}`,
      v.approved_at ? `Approved ${DLE.when(v.approved_at, { time: false })} by ${fmt(v.approved_by_name)}` : null,
      v.regulation ? `Regulation ${v.regulation}` : null,
      v.period_code ? `Effective ${v.period_code}` : null,
    ].filter(Boolean).join(" · ");
    const download = v.has_file ? el("a", { class: "btn btn-sm btn-outline-secondary", href: `/api/syllabus/${v.id}/file` }, "Download original PDF") : null;
    return el("div", { class: "card mb-3" }, el("div", { class: "card-body" },
      el("div", { class: "d-flex flex-wrap align-items-center gap-2" },
        el("h2", { class: "h5 mb-0" }, `${v.course_code} – ${v.course_title}`),
        el("span", { class: "text-secondary" }, v.version_label), v.is_sample ? sampleBadge() : null,
        el("span", { class: `badge badge-status ${statusBadge[0]}` }, statusBadge[1]),
        el("span", { class: "ms-auto" }, download)),
      el("div", { class: "small text-secondary mt-1" }, meta)));
  }

  function notices() {
    const box = el("div");
    if (v.extraction_error) box.append(el("div", { class: "alert alert-danger" }, el("strong", {}, "Extraction problem: "), v.extraction_error));
    if (v.warnings.length) {
      box.append(el("div", { class: "alert alert-warning" }, el("strong", {}, "Check these: "),
        el("ul", { class: "mb-0 mt-1" }, v.warnings.map((w) => el("li", {}, w)))));
    }
    if (v.can_edit) {
      box.append(el("div", { class: "alert alert-info small" },
        v.source === "pdf"
          ? "These topics were extracted automatically and may be incomplete or split wrongly. Check every row against the PDF. Nothing here is used for matching or recommendations until you approve it."
          : "Enter the units, topics and course outcomes. Nothing here is used for matching or recommendations until you approve it."));
    }
    return box;
  }

  // ---------------------------------------------------------------- read-only view
  function readOnly() {
    const byUnit = new Map();
    for (const t of v.topics) {
      const key = t.unit_no ?? "—";
      if (!byUnit.has(key)) byUnit.set(key, { title: t.unit_title, topics: [] });
      byUnit.get(key).topics.push(t);
    }
    const body = el("div", { class: "card-body" }, el("h2", { class: "h5" }, `Topics (${v.topics.length})`));
    for (const [unit, info] of byUnit) {
      body.append(el("h3", { class: "h6 mt-3" }, `Unit ${unit}${info.title ? " – " + info.title : ""}`),
        el("ul", {}, info.topics.map((t) => el("li", {}, t.text,
          t.outcome_codes.length ? el("span", { class: "badge text-bg-light border ms-2" }, t.outcome_codes.join(", ")) : null))));
    }
    body.append(el("h2", { class: "h5 mt-4" }, `Course outcomes (${v.outcomes.length})`),
      v.outcomes.length ? el("ul", {}, v.outcomes.map((o) => el("li", {}, el("strong", {}, o.code + ": "), o.description)))
        : el("p", { class: "text-secondary" }, "None recorded."));
    const card = el("div", { class: "card mb-3" }, body);
    if (v.status === "approved") {
      body.append(el("div", { class: "border-top pt-3 mt-3" },
        el("a", { class: "btn btn-outline-primary", href: `/faculty/matching.html?version=${v.id}` }, "Match with NPTEL")));
    }
    if (v.can_revise) {
      const revise = el("button", { class: "btn btn-primary", type: "button" }, "Create new version from this");
      revise.addEventListener("click", async () => {
        const label = window.prompt("Label for the new draft version (e.g. R2027 v1):", "");
        if (!label) return;
        const res = await DLE.api(`/api/syllabus/${v.id}/revise`, { method: "POST", body: { version_label: label } });
        if (!res.ok) { DLE.toast(res.data.error, "danger"); return; }
        window.location.href = `/faculty/syllabus.html?id=${res.data.id}`;
      });
      body.append(el("div", { class: "border-top pt-3 mt-3 d-flex align-items-center gap-3" }, revise,
        el("span", { class: "small text-secondary" }, "This version stays unchanged; the copy starts as a draft.")));
    }
    return card;
  }

  // ---------------------------------------------------------------- editor
  function input(attrs, value) {
    const node = el("input", { class: "form-control form-control-sm", ...attrs });
    node.value = value ?? "";
    node.addEventListener("input", () => { dirty = true; });
    return node;
  }

  function editor() {
    const outcomesBody = el("tbody");
    const topicsBody = el("tbody");

    function outcomeRow(o = { code: "", description: "" }) {
      const tr = el("tr", {},
        el("td", { class: "w-auto" }, input({ "aria-label": "Outcome code", maxlength: 6, placeholder: "CO1", "data-k": "code" }, o.code)),
        el("td", {}, input({ "aria-label": "Outcome description", maxlength: 1000, "data-k": "description" }, o.description)),
        el("td", { class: "text-end" }, el("button", { class: "btn btn-sm btn-outline-danger", type: "button", "aria-label": "Remove outcome",
          onclick: () => { tr.remove(); dirty = true; } }, "Remove")));
      outcomesBody.append(tr);
    }

    function topicRow(t = { unit_no: "", unit_title: "", text: "", outcome_codes: [] }, after = null) {
      const tr = el("tr", {},
        el("td", {}, input({ type: "number", min: 1, max: 50, "aria-label": "Unit number", "data-k": "unit_no", class: "form-control form-control-sm unit-no" }, t.unit_no)),
        el("td", {}, input({ "aria-label": "Unit title", maxlength: 200, "data-k": "unit_title" }, t.unit_title)),
        el("td", {}, input({ "aria-label": "Topic", maxlength: 500, "data-k": "text" }, t.text)),
        el("td", {}, input({ "aria-label": "Outcome codes", placeholder: "e.g. CO1", "data-k": "outcome_codes" }, (t.outcome_codes || []).join(", "))),
        el("td", { class: "text-end text-nowrap" },
          el("button", { class: "btn btn-sm btn-outline-secondary me-1", type: "button", title: "Insert a topic below", "aria-label": "Insert topic below",
            onclick: () => { const cur = readRow(tr); topicRow({ unit_no: cur.unit_no, unit_title: cur.unit_title, text: "", outcome_codes: [] }, tr); dirty = true; } }, DLE.icon("plus-lg")),
          el("button", { class: "btn btn-sm btn-outline-danger", type: "button", "aria-label": "Remove topic",
            onclick: () => { tr.remove(); dirty = true; } }, "Remove")));
      if (after) after.after(tr); else topicsBody.append(tr);
      return tr;
    }

    function readRow(tr) {
      const get = (k) => tr.querySelector(`[data-k="${k}"]`).value.trim();
      return { unit_no: get("unit_no"), unit_title: get("unit_title"), text: get("text"),
        outcome_codes: get("outcome_codes").split(/[,\s]+/).filter(Boolean) };
    }

    v.outcomes.forEach((o) => outcomeRow(o));
    v.topics.forEach((t) => topicRow(t));

    const msg = el("div");
    const save = el("button", { class: "btn btn-primary", type: "button" }, "Save draft");
    const approve = el("button", { class: "btn btn-success", type: "button" }, "Approve");
    const del = el("button", { class: "btn btn-outline-danger ms-auto", type: "button" }, "Delete draft");

    function collect() {
      return {
        outcomes: [...outcomesBody.querySelectorAll("tr")].map((tr) => ({
          code: tr.querySelector('[data-k="code"]').value.trim(), description: tr.querySelector('[data-k="description"]').value.trim() }))
          .filter((o) => o.code || o.description),
        topics: [...topicsBody.querySelectorAll("tr")].map(readRow).filter((t) => t.text || t.unit_title),
      };
    }

    async function doSave() {
      const res = await DLE.api(`/api/syllabus/${v.id}/content`, { method: "PUT", body: collect() });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return false; }
      setAlert(msg, null, "");
      v = res.data.item; dirty = false;
      return true;
    }

    save.addEventListener("click", async () => { if (await doSave()) { DLE.toast("Draft saved."); render(); } });
    approve.addEventListener("click", async () => {
      if (!(await DLE.confirmDialog({ title: "Approve this version?", confirmLabel: "Approve", message: "It will be frozen: topics and outcomes can no longer be changed, and it becomes available for matching." }))) return;
      if (!(await doSave())) return;
      const res = await DLE.api(`/api/syllabus/${v.id}/approve`, { method: "POST" });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); render(); return; }
      DLE.toast("Syllabus approved.");
      v = res.data.item; render();
    });
    del.addEventListener("click", async () => {
      if (!(await DLE.confirmDialog({ title: "Delete this draft?", danger: true, confirmLabel: "Delete draft", message: "The draft and its uploaded file are removed. This cannot be undone." }))) return;
      const res = await DLE.api(`/api/syllabus/${v.id}`, { method: "DELETE" });
      if (!res.ok) { setAlert(msg, "danger", res.data.error); return; }
      dirty = false;
      window.location.href = "/faculty/syllabi.html";
    });

    const addTopic = el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => {
      const rows = topicsBody.querySelectorAll("tr");
      const last = rows.length ? readRow(rows[rows.length - 1]) : { unit_no: 1, unit_title: "" };
      topicRow({ unit_no: last.unit_no, unit_title: last.unit_title, text: "", outcome_codes: [] }).querySelector('[data-k="text"]').focus();
      dirty = true;
    } }, DLE.icon("plus-lg"), "Add topic");
    const addOutcome = el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => {
      outcomeRow({ code: `CO${outcomesBody.children.length + 1}`, description: "" }); dirty = true; } }, DLE.icon("plus-lg"), "Add outcome");

    const editorCard = el("div", { class: "card mb-3" }, el("div", { class: "card-body" },
      el("div", { class: "d-flex align-items-center mb-2" }, el("h2", { class: "h5 me-auto mb-0" }, "Topics"), addTopic),
      el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle syllabus-table" },
        el("thead", {}, el("tr", {}, ["Unit", "Unit title", "Topic", "Outcomes", "Actions"].map((h) => el("th", { scope: "col", class: h === "Actions" ? "text-end" : "" }, h === "Actions" ? DLE.visuallyHidden(h) : h)))), topicsBody)),
      el("div", { class: "d-flex align-items-center mb-2 mt-4" }, el("h2", { class: "h5 me-auto mb-0" }, "Course outcomes"), addOutcome),
      el("div", { class: "table-responsive" }, el("table", { class: "table table-sm align-middle" },
        el("thead", {}, el("tr", {}, ["Code", "Description", "Actions"].map((h) => el("th", { scope: "col" }, h === "Actions" ? DLE.visuallyHidden(h) : h)))), outcomesBody)),
      msg,
      el("div", { class: "d-flex flex-wrap gap-2 border-top pt-3" }, save, approve, del)));

    const editDetails = el("details", { class: "small mb-3" }, el("summary", {}, "Edit version details"));
    const lbl = input({ maxlength: 60, id: "ed-label" }, v.version_label);
    const reg = input({ maxlength: 60, id: "ed-reg" }, v.regulation);
    const saveDetails = el("button", { class: "btn btn-sm btn-outline-primary mt-2", type: "button" }, "Save details");
    saveDetails.addEventListener("click", async () => {
      const res = await DLE.api(`/api/syllabus/${v.id}`, { method: "PATCH", body: { version_label: lbl.value, regulation: reg.value } });
      if (!res.ok) { DLE.toast(res.data.error, "danger"); return; }
      v = { ...res.data.item, topics: v.topics, outcomes: v.outcomes };
      DLE.toast("Details saved.");
    });
    editDetails.append(el("div", { class: "row g-2 mt-1" },
      el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "ed-label" }, "Version label"), lbl),
      el("div", { class: "col-md-6" }, el("label", { class: "form-label", for: "ed-reg" }, "Regulation"), reg)), saveDetails);

    if (!v.topics.length && !v.outcomes.length) topicRow({ unit_no: 1, unit_title: "", text: "", outcome_codes: [] });
    return el("div", {}, editDetails, editorCard);
  }

  function extractedTextPanel() {
    if (!v.extracted_text) return null;
    return el("div", { class: "card mb-3" }, el("div", { class: "card-body" },
      el("h2", { class: "h6 text-uppercase text-secondary" }, "Text read from the PDF"),
      el("p", { class: "small text-secondary" }, "For reference while you check or type topics. Copy what you need."),
      el("pre", { class: "extracted-text small mb-0" }, v.extracted_text)));
  }

  function render() {
    const main = v.can_edit ? editor() : readOnly();
    const side = extractedTextPanel();
    page.replaceChildren(header(), notices(),
      side ? el("div", { class: "row g-3" }, el("div", { class: "col-xl-8" }, main), el("div", { class: "col-xl-4" }, side)) : main);
  }

  load();
});
